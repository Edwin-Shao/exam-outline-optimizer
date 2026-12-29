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
from pathlib import Path
from typing import Any, Dict, List


def load_graded_files(run_dir: Path) -> List[Dict[str, Any]]:
    files = sorted(run_dir.glob("graded_*.json"))
    if not files:
        raise FileNotFoundError(f"No graded_*.json files found in {run_dir}")
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def evaluate_run(
    run_dir: Path,
    run_label: str,
    outline_style: str,
    jitter_min: float,
    jitter_max: float,
    seed: int,
) -> Dict[str, Any]:
    graded_papers = load_graded_files(run_dir)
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
    total_possible_all = 0.0

    for paper in graded_papers:
        paper_id = str(paper.get("paper_id", "unknown"))
        total_possible = float(paper.get("total_possible", 100.0))
        total_possible_all += total_possible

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

            lost = max(0.0, max_pts - (audited + guess_earned))
            if lost > 0:
                bucket = reason if reason in loss_totals else "misapplied"
                loss_totals[bucket] += lost
                if topic not in topic_losses:
                    topic_losses[topic] = {"lost_points": 0.0, "occurrences": 0, "reasons": {}}
                topic_losses[topic]["lost_points"] += lost
                topic_losses[topic]["occurrences"] += 1
                topic_losses[topic]["reasons"][bucket] = topic_losses[topic]["reasons"].get(bucket, 0) + 1

        total_prior_leak += paper_prior_leak
        pre_jitter = min(total_possible, raw_audited + guess_bonus_rolled)
        # Normalize to 100-point scale if paper total differs from 100
        scale = 100.0 / max(total_possible, 1e-6)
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
                "prior_leak_deducted": round(paper_prior_leak, 2),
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
    prior_leak_rate = total_prior_leak / max(total_possible_all, 1e-6)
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
    parser.add_argument("--run-dir", required=True, help="Directory containing graded_XX.json and memory_simulation.json")
    parser.add_argument("--leaderboard", required=True, help="Path to course leaderboard.json")
    parser.add_argument("--run-label", required=True, help="Human-readable label for this outline run")
    parser.add_argument("--outline-style", default="unspecified", help="Format/style tag (e.g., table+bullets, prose, mnemonic)")
    parser.add_argument("--jitter-min", type=float, default=0.80, help="Minimum exam-day random multiplier (default: 0.80)")
    parser.add_argument("--jitter-max", type=float, default=0.90, help="Maximum exam-day random multiplier (default: 0.90)")
    parser.add_argument("--seed", type=int, default=2026, help="Random seed for reproducible blind-guess & jitter draws")
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    summary = evaluate_run(
        run_dir=run_dir,
        run_label=args.run_label,
        outline_style=args.outline_style,
        jitter_min=args.jitter_min,
        jitter_max=args.jitter_max,
        seed=args.seed,
    )
    (run_dir / "evaluation_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lb = update_leaderboard(Path(args.leaderboard), summary)
    md_table = format_leaderboard_markdown(lb)
    (run_dir / "leaderboard_snapshot.md").write_text(md_table + "\n", encoding="utf-8")

    h = summary["headline"]
    print(
        f"[OK] {args.run_label} => Headline Final Score: {h['mean_final_score']} / 100 "
        f"(Min: {h['min_final_score']}, Max: {h['max_final_score']}, Pass: {h['pass_rate']*100:.0f}%, "
        f"Ceiling: {h['mean_ceiling_score']}, PriorLeak: {h['prior_leak_rate']*100:.2f}%)"
    )
    print("\n" + md_table)


if __name__ == "__main__":
    main()
