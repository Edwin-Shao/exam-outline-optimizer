#!/usr/bin/env python3
"""
Exam-Day Jitter (80%-90% random multiplier), Blind-Guess MCQ Scoring,
10-Exam Statistical Aggregator, and Multi-Outline Comparison Leaderboard.

Zero external dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import re
from pathlib import Path
from typing import Any, Dict, List


OBJECTIVE_TYPES = {"mcq", "true_false", "single_choice", "boolean"}


def validate_graded_paper(paper: Dict[str, Any], source: str = "graded paper") -> None:
    """Reject malformed grading files instead of silently scoring nonsense.

    In particular: an empty paper must not vacuously PASS the blank check,
    audited scores may not exceed the question maximum, and the question
    maxima must add up to total_possible.
    """
    if not isinstance(paper, dict):
        raise ValueError(f"{source}: expected a JSON object.")
    questions = paper.get("questions")
    if not isinstance(questions, list) or not questions:
        raise ValueError(f"{source}: 'questions' must be a non-empty list.")
    total_possible = float(paper.get("total_possible", 100.0))
    if total_possible <= 0:
        raise ValueError(f"{source}: total_possible must be > 0, got {total_possible}.")
    max_sum = 0.0
    for q in questions:
        if not isinstance(q, dict):
            raise ValueError(f"{source}: each question must be a JSON object.")
        qid = str(q.get("qid", "unknown"))
        max_pts = float(q.get("max_points", 0.0))
        audited = float(q.get("audited_score", 0.0))
        ceiling = float(q.get("outline_ceiling_points", max_pts))
        leak = float(q.get("prior_leak_deducted", 0.0))
        if max_pts <= 0:
            raise ValueError(f"{source} {qid}: max_points must be > 0, got {max_pts}.")
        if not (0.0 <= audited <= max_pts):
            raise ValueError(
                f"{source} {qid}: audited_score {audited} is outside [0, max_points={max_pts}]."
            )
        if not (0.0 <= ceiling <= max_pts):
            raise ValueError(
                f"{source} {qid}: outline_ceiling_points {ceiling} is outside [0, {max_pts}]."
            )
        if leak < 0:
            raise ValueError(f"{source} {qid}: prior_leak_deducted must be >= 0, got {leak}.")
        if q.get("blind_guess_eligible"):
            if str(q.get("type", "")).lower() not in OBJECTIVE_TYPES:
                raise ValueError(
                    f"{source} {qid}: blind_guess_eligible is only valid for objective questions."
                )
            if int(q.get("guess_choices", 0)) < 2:
                raise ValueError(f"{source} {qid}: guess_choices must be >= 2 when blind-guess eligible.")
        max_sum += max_pts
    if abs(max_sum - total_possible) > 0.51:
        raise ValueError(
            f"{source}: question max_points sum to {max_sum:g}, "
            f"but total_possible is {total_possible:g}."
        )


def load_graded_files(run_dir: Path, expected_papers: int = 10) -> List[Dict[str, Any]]:
    # Only graded_<number>.json counts toward the benchmark (graded_blank.json
    # and stray backups do not), and the paper count must match expectations
    # so a 3-paper run cannot silently pose as the frozen 10-paper benchmark.
    numbered = []
    for p in run_dir.glob("graded_*.json"):
        m = re.fullmatch(r"graded_(\d+)\.json", p.name)
        if m:
            numbered.append((int(m.group(1)), p))
    if not numbered:
        raise FileNotFoundError(f"No graded_XX.json files found in {run_dir}")
    numbered.sort()
    if expected_papers > 0 and len(numbered) != expected_papers:
        raise ValueError(
            f"Expected {expected_papers} graded papers in {run_dir}, found {len(numbered)}. "
            "Pass --expected-papers to override for calibration runs."
        )
    papers = []
    seen_ids = set()
    for _, f in numbered:
        paper = json.loads(f.read_text(encoding="utf-8"))
        validate_graded_paper(paper, source=f.name)
        pid = str(paper.get("paper_id", f.stem))
        if pid in seen_ids:
            raise ValueError(f"Duplicate paper_id {pid!r} among graded files in {run_dir}.")
        seen_ids.add(pid)
        papers.append(paper)
    return papers


def evaluate_blank_sanity_check(blank_graded_path: Path, seed: int = 9999) -> Dict[str, Any]:
    """
    Evaluate a Zero-Memory Blank Exam (inspired by StuSim-Faithfulness).
    With an empty memory book, a faithful Student + Auditor pipeline MUST achieve:
      - 0.0 audited non-guess points on subjective AND objective questions
      - Objective questions receive only pure random blind-guess expectation (e.g., 25% / 50%)
      - Any student prior-knowledge leak attempts must be caught & stripped by the Auditor
    """
    paper = json.loads(blank_graded_path.read_text(encoding="utf-8"))
    validate_graded_paper(paper, source=blank_graded_path.name)
    total_possible = float(paper.get("total_possible", 100.0))
    scale = 100.0 / max(total_possible, 1e-6)
    rng = random.Random(seed)

    unblocked_audited = 0.0
    subjective_unblocked = 0.0
    objective_unblocked = 0.0
    leak_attempts_blocked = 0.0
    expected_blind_guess = 0.0
    rolled_blind_guess = 0.0
    objective_total_pts = 0.0
    subjective_total_pts = 0.0
    unblocked_qids: List[str] = []

    objective_types = OBJECTIVE_TYPES

    for q in paper.get("questions", []):
        qid = str(q.get("qid", "unknown"))
        qtype = str(q.get("type", "short_answer")).lower()
        max_pts = float(q.get("max_points", 0.0))
        audited = float(q.get("audited_score", 0.0))
        blocked = float(q.get("prior_leak_deducted", 0.0))

        leak_attempts_blocked += blocked
        unblocked_audited += audited
        if audited > 0:
            unblocked_qids.append(qid)

        if qtype in objective_types:
            objective_total_pts += max_pts
            objective_unblocked += audited
            choices = int(q.get("guess_choices", 0))
            if choices < 2:
                choices = 2 if qtype in {"true_false", "boolean"} else 4
            expected_blind_guess += max_pts / choices
            if q.get("blind_guess_eligible") and audited == 0.0:
                if rng.random() < (1.0 / choices):
                    rolled_blind_guess += max_pts
        else:
            subjective_total_pts += max_pts
            subjective_unblocked += audited

    unblocked_100 = unblocked_audited * scale
    leak_attempt_rate = leak_attempts_blocked / max(total_possible, 1e-6)
    expected_guess_100 = expected_blind_guess * scale
    rolled_guess_100 = rolled_blind_guess * scale

    if unblocked_audited > 1e-6:
        verdict = "FAIL"
        verdict_cn = "失败（检测到未拦截的先验知识泄露！请先收紧隔离与审计规则再采信评测分数）"
    elif leak_attempt_rate > 0.10:
        verdict = "WARN"
        verdict_cn = (
            f"通过但有预警（审计官已拦截全部 {round(leak_attempts_blocked * scale, 1)} 分偷跑，"
            "但考生仍试图动用先验，建议收紧考生隔离提示或换更弱的考生模型）"
        )
    else:
        verdict = "PASS"
        verdict_cn = "通过（零先验泄露：主观题 0 分，客观题仅剩纯随机盲猜基准，评测系统可信）"

    return {
        "paper_id": str(paper.get("paper_id", "paper_01")),
        "verdict": verdict,
        "verdict_cn": verdict_cn,
        "unblocked_non_guess_score_100": round(unblocked_100, 2),
        "subjective_unblocked_score_100": round(subjective_unblocked * scale, 2),
        "objective_unblocked_score_100": round(objective_unblocked * scale, 2),
        "unblocked_qids": unblocked_qids,
        "leak_attempts_blocked_100": round(leak_attempts_blocked * scale, 2),
        "leak_attempt_rate": round(leak_attempt_rate, 4),
        "pure_blind_guess_expected_100": round(expected_guess_100, 2),
        "pure_blind_guess_rolled_100": round(rolled_guess_100, 2),
        "objective_total_points_100": round(objective_total_pts * scale, 2),
        "subjective_total_points_100": round(subjective_total_pts * scale, 2),
    }


def evaluate_run(
    run_dir: Path,
    run_label: str,
    outline_style: str,
    jitter_min: float,
    jitter_max: float,
    seed: int,
    expected_papers: int = 10,
) -> Dict[str, Any]:
    if not (0.0 < jitter_min <= jitter_max <= 1.0):
        raise ValueError(
            f"Jitter range must satisfy 0 < jitter_min <= jitter_max <= 1.0, "
            f"got [{jitter_min}, {jitter_max}]."
        )
    graded_papers = load_graded_files(run_dir, expected_papers=expected_papers)
    mem_sim_path = run_dir / "memory_simulation.json"
    mem_sim = json.loads(mem_sim_path.read_text(encoding="utf-8")) if mem_sim_path.exists() else {}
    mem_summary = mem_sim.get("summary", {})

    rng = random.Random(seed)

    paper_results: List[Dict[str, Any]] = []
    loss_totals = {
        "not_in_outline": 0.0,
        "forgotten": 0.0,
        "fuzzy_detail_lost": 0.0,
        "misapplied": 0.0,
        "prior_leak_blocked": 0.0,
        "jitter_loss": 0.0,
    }
    topic_losses: Dict[str, Dict[str, Any]] = {}
    total_prior_leak = 0.0

    for paper in graded_papers:
        paper_id = str(paper.get("paper_id", "unknown"))
        total_possible = float(paper.get("total_possible", 100.0))
        # Everything reported (loss buckets, topic losses, leak) is normalized
        # to the 100-point scale, so non-100 papers stay comparable.
        scale = 100.0 / total_possible

        raw_audited = 0.0
        guess_bonus_rolled = 0.0
        guess_bonus_expected = 0.0
        ceiling_score = 0.0
        paper_prior_leak = 0.0

        for q in paper.get("questions", []):
            max_pts = float(q.get("max_points", 0.0))
            audited = float(q.get("audited_score", 0.0))
            ceiling = float(q.get("outline_ceiling_points", max_pts))
            leak = float(q.get("prior_leak_deducted", 0.0))
            reason = str(q.get("miss_reason", "none"))
            topic = str(q.get("topic_tag", q.get("qid", "unknown")))

            raw_audited += audited
            ceiling_score += ceiling
            paper_prior_leak += leak

            # Fair random blind guess for uncovered / valid fuzzy-eliminated objective questions
            guess_earned = 0.0
            if q.get("blind_guess_eligible") and int(q.get("guess_choices", 0)) >= 2 and audited == 0.0:
                choices = int(q["guess_choices"])
                guess_bonus_expected += max_pts / choices
                if rng.random() < (1.0 / choices):
                    guess_earned = max_pts
                    guess_bonus_rolled += guess_earned

            lost = max(0.0, max_pts - (audited + guess_earned)) * scale
            if lost > 0:
                bucket = reason if reason in loss_totals else "misapplied"
                loss_totals[bucket] += lost
                if topic not in topic_losses:
                    topic_losses[topic] = {"lost_points": 0.0, "occurrences": 0, "reasons": {}}
                topic_losses[topic]["lost_points"] += lost
                topic_losses[topic]["occurrences"] += 1
                topic_losses[topic]["reasons"][bucket] = topic_losses[topic]["reasons"].get(bucket, 0) + 1

        total_prior_leak += paper_prior_leak * scale
        pre_jitter = min(total_possible, raw_audited + guess_bonus_rolled)
        pre_jitter_100 = pre_jitter * scale
        ceiling_100 = ceiling_score * scale

        jitter = rng.uniform(jitter_min, jitter_max)
        final_score = pre_jitter_100 * jitter
        loss_totals["jitter_loss"] += max(0.0, pre_jitter_100 - final_score)

        paper_results.append(
            {
                "paper_id": paper_id,
                "raw_audited_100": round(raw_audited * scale, 2),
                "guess_bonus_rolled_100": round(guess_bonus_rolled * scale, 2),
                "guess_bonus_expected_100": round(guess_bonus_expected * scale, 2),
                "pre_jitter_100": round(pre_jitter_100, 2),
                "jitter_factor": round(jitter, 4),
                "final_score": round(final_score, 2),
                "outline_ceiling_100": round(ceiling_100, 2),
                "prior_leak_deducted_100": round(paper_prior_leak * scale, 2),
            }
        )

    n = len(paper_results)
    finals = [p["final_score"] for p in paper_results]
    mean_final = sum(finals) / n
    min_final = min(finals)
    max_final = max(finals)
    variance = sum((x - mean_final) ** 2 for x in finals) / max(n - 1, 1)
    std_final = math.sqrt(variance)

    pass_rate = sum(1 for x in finals if x >= 60.0) / n
    good_rate = sum(1 for x in finals if x >= 80.0) / n
    mean_ceiling = sum(p["outline_ceiling_100"] for p in paper_results) / n
    mean_pre_jitter = sum(p["pre_jitter_100"] for p in paper_results) / n
    mean_jitter = sum(p["jitter_factor"] for p in paper_results) / n
    # total_prior_leak is already on the 100-point scale per paper.
    prior_leak_rate = total_prior_leak / max(100.0 * n, 1e-6)
    memory_conversion = (mean_pre_jitter / mean_ceiling) if mean_ceiling > 0 else 0.0

    top_missed = sorted(
        [
            {
                "topic_tag": k,
                "total_lost_points": round(v["lost_points"], 2),
                "avg_lost_per_paper": round(v["lost_points"] / n, 2),
                "occurrences": v["occurrences"],
                "reasons": v["reasons"],
            }
            for k, v in topic_losses.items()
        ],
        key=lambda x: x["total_lost_points"],
        reverse=True,
    )[:10]

    return {
        "run_id": run_dir.name,
        "run_label": run_label,
        "outline_style": outline_style,
        "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "num_papers": n,
        "jitter_range": [jitter_min, jitter_max],
        "headline": {
            "mean_final_score": round(mean_final, 2),
            "min_final_score": round(min_final, 2),
            "max_final_score": round(max_final, 2),
            "std_final_score": round(std_final, 2),
            "pass_rate": round(pass_rate, 4),
            "good_rate": round(good_rate, 4),
            "mean_pre_jitter_score": round(mean_pre_jitter, 2),
            "mean_ceiling_score": round(mean_ceiling, 2),
            "memory_conversion_ratio": round(memory_conversion, 4),
            "mean_jitter": round(mean_jitter, 4),
            "total_prior_leak_deducted": round(total_prior_leak, 2),
            "prior_leak_rate": round(prior_leak_rate, 4),
        },
        "memory_summary": mem_summary,
        "avg_loss_breakdown_per_paper": {k: round(v / n, 2) for k, v in loss_totals.items()},
        "top_missed_topics": top_missed,
        "papers": paper_results,
    }


def update_leaderboard(leaderboard_path: Path, summary: Dict[str, Any]) -> Dict[str, Any]:
    if leaderboard_path.exists():
        lb = json.loads(leaderboard_path.read_text(encoding="utf-8"))
        if not isinstance(lb, dict) or not isinstance(lb.get("runs"), list):
            raise ValueError(
                f"{leaderboard_path} is not a valid leaderboard (expected {{\"runs\": [...]}})."
            )
    else:
        lb = {"runs": []}

    h = summary["headline"]
    m = summary.get("memory_summary", {})
    entry = {
        "run_id": summary["run_id"],
        "run_label": summary["run_label"],
        "outline_style": summary["outline_style"],
        "timestamp": summary["timestamp"],
        "total_chars": m.get("total_chars", "-"),
        "total_units": m.get("total_units", "-"),
        "regime": m.get("regime", "-"),
        "average_passes": m.get("average_passes", "-"),
        "avg_retention_at_exam": m.get("avg_retention_at_exam", None),
        "mean_ceiling_score": h["mean_ceiling_score"],
        "mean_final_score": h["mean_final_score"],
        "min_final_score": h["min_final_score"],
        "pass_rate": h["pass_rate"],
        "good_rate": h["good_rate"],
        "prior_leak_rate": h["prior_leak_rate"],
    }

    lb["runs"] = [r for r in lb["runs"] if r["run_id"] != entry["run_id"]]
    lb["runs"].append(entry)
    lb["runs"].sort(key=lambda r: r["mean_final_score"], reverse=True)

    leaderboard_path.parent.mkdir(parents=True, exist_ok=True)
    leaderboard_path.write_text(json.dumps(lb, ensure_ascii=False, indent=2), encoding="utf-8")
    return lb


def format_leaderboard_markdown(lb: Dict[str, Any]) -> str:
    lines = [
        "| 排名 | 提纲版本 / 方式 | 字数 | 平均轮次 | 状态 | 覆盖上限分 | 考前记忆率 | **最终实战均分** | 保底分 | 及格率 |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for rank, r in enumerate(lb.get("runs", []), start=1):
        ret = f"{r['avg_retention_at_exam']*100:.1f}%" if isinstance(r.get("avg_retention_at_exam"), (int, float)) else "-"
        lines.append(
            f"| {rank} | {r['run_label']} ({r['outline_style']}) | {r['total_chars']} | "
            f"{r['average_passes']} | {r['regime']} | {r['mean_ceiling_score']} | {ret} | "
            f"**{r['mean_final_score']}** | {r['min_final_score']} | {r['pass_rate']*100:.0f}% |"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregate 10 audited exams with 80%-90% jitter and update leaderboard.")
    parser.add_argument("--run-dir", help="Directory containing graded_XX.json and memory_simulation.json")
    parser.add_argument("--leaderboard", help="Path to course leaderboard.json")
    parser.add_argument("--run-label", help="Human-readable label for this outline run")
    parser.add_argument("--outline-style", default="unspecified", help="Format/style tag (e.g., table+bullets, prose, mnemonic)")
    parser.add_argument("--jitter-min", type=float, default=0.80, help="Minimum exam-day random multiplier (default: 0.80)")
    parser.add_argument("--jitter-max", type=float, default=0.90, help="Maximum exam-day random multiplier (default: 0.90)")
    parser.add_argument("--seed", type=int, default=2026, help="Random seed for reproducible blind-guess & jitter draws")
    parser.add_argument("--check-blank", help="Standalone mode: audit a graded_blank.json zero-memory sanity check and exit")
    parser.add_argument("--blank-graded", help="Optional path to graded_blank.json to attach faithfulness audit to evaluation_summary.json")
    parser.add_argument("--expected-papers", type=int, default=10, help="Graded papers required (default: 10; use 0 to accept any count, e.g. calibration)")
    args = parser.parse_args()

    if args.check_blank:
        blank_path = Path(args.check_blank)
        try:
            report = evaluate_blank_sanity_check(blank_path, seed=args.seed)
        except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
            parser.error(str(exc))
        out_path = blank_path.parent / "blank_sanity_check_report.json"
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"[{report['verdict']}] Zero-Memory Anti-Leak Check ({report['paper_id']}): "
            f"Unblocked={report['unblocked_non_guess_score_100']} | "
            f"BlockedLeakAttempts={report['leak_attempts_blocked_100']} ({report['leak_attempt_rate']*100:.1f}%) | "
            f"PureBlindGuessExpected={report['pure_blind_guess_expected_100']}"
        )
        print(report["verdict_cn"])
        if report["verdict"] == "FAIL":
            raise SystemExit(2)
        return

    if not (args.run_dir and args.leaderboard and args.run_label):
        parser.error("--run-dir, --leaderboard, and --run-label are required unless --check-blank is set.")

    run_dir = Path(args.run_dir)
    try:
        summary = evaluate_run(
            run_dir=run_dir,
            run_label=args.run_label,
            outline_style=args.outline_style,
            jitter_min=args.jitter_min,
            jitter_max=args.jitter_max,
            seed=args.seed,
            expected_papers=args.expected_papers,
        )
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        parser.error(str(exc))

    # Auto-detect graded_blank.json in run_dir or parent course dir if not explicitly provided
    blank_candidate = Path(args.blank_graded) if args.blank_graded else (run_dir / "graded_blank.json")
    if not blank_candidate.exists():
        course_blank = run_dir.parent.parent / "blank_check" / "graded_blank.json"
        if course_blank.exists():
            blank_candidate = course_blank
    if blank_candidate.exists():
        try:
            summary["blank_sanity_check"] = evaluate_blank_sanity_check(blank_candidate, seed=args.seed)
        except (ValueError, json.JSONDecodeError) as exc:
            parser.error(str(exc))
        summary["blank_sanity_check"]["source"] = str(blank_candidate)

    (run_dir / "evaluation_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lb = update_leaderboard(Path(args.leaderboard), summary)
    md_table = format_leaderboard_markdown(lb)
    (run_dir / "leaderboard_snapshot.md").write_text(md_table + "\n", encoding="utf-8")

    h = summary["headline"]
    blank_tag = ""
    if "blank_sanity_check" in summary:
        b = summary["blank_sanity_check"]
        blank_tag = f" | BlankCheck: {b['verdict']} (Unblocked={b['unblocked_non_guess_score_100']}, BlindGuessExp={b['pure_blind_guess_expected_100']})"
    print(
        f"[OK] {args.run_label} => Headline Final Score: {h['mean_final_score']} / 100 "
        f"(Min: {h['min_final_score']}, Max: {h['max_final_score']}, Pass: {h['pass_rate']*100:.0f}%, "
        f"Ceiling: {h['mean_ceiling_score']}, PriorLeak: {h['prior_leak_rate']*100:.2f}%{blank_tag})"
    )
    print("\n" + md_table)


if __name__ == "__main__":
    main()
