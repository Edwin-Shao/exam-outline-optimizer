#!/usr/bin/env python3
"""Regression tests for the deterministic engines (stdlib unittest only).

Run: python3 -m unittest discover -s tests -v
"""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import evaluator_stats as ev  # noqa: E402
import memory_model as mm  # noqa: E402

PROFILE = {
    "minutes_per_250_chars": 15.0,
    "next_day_retention_single_pass": 0.42,
    "daily_focus_cap_hours": 3.5,
    "confusion_proneness": 0.20,
    "chapter_familiarity": {"第1章": "heard"},
}
SCHEDULE = {
    "sessions": [
        {"day": 1, "hours": 2.0, "hours_before_exam_at_end": 48.0, "review_method": "reread"},
        {"day": 2, "hours": 2.0, "hours_before_exam_at_end": 24.0, "review_method": "active_recall"},
        {"day": 3, "hours": 2.5, "hours_before_exam_at_end": 2.0, "review_method": "mnemonic_scan"},
    ],
    "overload_behavior": "truncate_tail",
}
FORMATS = ["prose", "bullets", "table", "qa_flashcard", "mnemonic"]
TYPES = ["concept", "formula", "fact_detail", "comparison_framework"]


def make_units(n=40, char_count=120):
    return [
        {
            "id": f"M-{i:03d}",
            "chapter": f"第{(i - 1) // 10 + 1}章",
            "title": f"知识点{i}",
            "content": f"知识点{i}的定义是核心概念{i}，公式为 y = {i}.5x + 3，关键数值是 {i * 7}%（注意适用条件{i}），考试常考推导步骤和例外情况。",
            "char_count": char_count,
            "knowledge_type": TYPES[i % 4],
            "format_style": FORMATS[i % 5],
            "prior_familiarity": "none",
        }
        for i in range(1, n + 1)
    ]


def make_graded(paper_id, scale=1.0, audited_scale=1.0):
    questions = []
    for i in range(10):  # MCQ 10x3
        aud = 3 if i < 7 else 0
        questions.append({
            "qid": f"Q{i+1}", "type": "mcq", "max_points": 3 * scale,
            "audited_score": aud * scale * audited_scale, "outline_ceiling_points": 3 * scale,
            "prior_leak_deducted": 0, "blind_guess_eligible": aud == 0, "guess_choices": 4,
            "miss_reason": "forgotten" if aud == 0 else "none", "topic_tag": f"主题{i % 4}",
        })
    for i in range(6):  # short answer 6x10, plus TF folded into 100 total below
        aud = [10, 8, 6, 4, 0, 0][i]
        questions.append({
            "qid": f"S{i+1}", "type": "short_answer", "max_points": 10 * scale,
            "audited_score": aud * scale * audited_scale,
            "outline_ceiling_points": (10 if i < 5 else 0) * scale,
            "prior_leak_deducted": 0, "blind_guess_eligible": False, "guess_choices": 0,
            "miss_reason": "not_in_outline" if i == 5 else ("forgotten" if aud < 10 else "none"),
            "topic_tag": f"简答主题{i}",
        })
    for i in range(5):  # true/false 5x2 -> total 30+60+10=100
        aud = 2 if i < 3 else 0
        questions.append({
            "qid": f"T{i+1}", "type": "true_false", "max_points": 2 * scale,
            "audited_score": aud * scale * audited_scale, "outline_ceiling_points": 2 * scale,
            "prior_leak_deducted": 0, "blind_guess_eligible": aud == 0, "guess_choices": 2,
            "miss_reason": "fuzzy_detail_lost" if aud == 0 else "none", "topic_tag": "判断主题",
        })
    return {"paper_id": paper_id, "total_possible": 100 * scale, "questions": questions}


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return path


class MemoryModelTests(unittest.TestCase):
    def test_main_flow_and_book_stats(self):
        sim = mm.simulate_memory(PROFILE, SCHEDULE, make_units())
        s = sim["summary"]
        self.assertEqual(s["regime"], "multi_pass")
        self.assertEqual(s["studied_units"], 40)
        books = mm.generate_degraded_memory_books(sim, 10, seed=42)
        self.assertEqual(len(books), 10)
        for book in books:
            st = book["stats"]
            self.assertEqual(st["clear_count"] + st["fuzzy_count"] + st["forgot_count"], 40)
            self.assertEqual(len(book["memory_items"]), st["clear_count"] + st["fuzzy_count"])

    def test_seed_reproducible(self):
        sim = mm.simulate_memory(PROFILE, SCHEDULE, make_units())
        a = mm.generate_degraded_memory_books(sim, 10, seed=42)
        b = mm.generate_degraded_memory_books(sim, 10, seed=42)
        self.assertEqual(a, b)

    def test_more_time_does_not_lower_retention(self):
        # Regression: what-if +2h/+4h used to score *below* the current plan
        # because the per-session review cap wasted the extra time.
        what_if = mm.run_what_if(PROFILE, SCHEDULE, make_units())
        by_delta = {row["delta_hours"]: row for row in what_if["time_sensitivity"]}
        base = by_delta[0.0]["avg_retention_at_exam"]
        self.assertGreaterEqual(by_delta[2.0]["avg_retention_at_exam"], base - 0.005)
        self.assertGreaterEqual(by_delta[4.0]["avg_retention_at_exam"], base - 0.005)

    def test_oversized_unit_does_not_block_queue(self):
        # Regression: 2000-char units used to yield 0 studied units because
        # partial progress was discarded at every session boundary.
        sim = mm.simulate_memory(PROFILE, SCHEDULE, make_units(char_count=2000))
        self.assertEqual(sim["summary"]["regime"], "overloaded")
        self.assertGreaterEqual(sim["summary"]["studied_units"], 1)
        self.assertTrue(any("splitting" in w for w in sim["summary"]["warnings"]))

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            mm.simulate_memory(PROFILE, SCHEDULE, [])
        no_id = make_units(1)
        del no_id[0]["id"]
        with self.assertRaisesRegex(ValueError, "missing a non-empty 'id'"):
            mm.simulate_memory(PROFILE, SCHEDULE, no_id)
        dup = make_units(2)
        dup[1]["id"] = dup[0]["id"]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            mm.simulate_memory(PROFILE, SCHEDULE, dup)
        bad_fmt = make_units(1)
        bad_fmt[0]["format_style"] = "mindmap"
        with self.assertRaisesRegex(ValueError, "format_style"):
            mm.simulate_memory(PROFILE, SCHEDULE, bad_fmt)
        with self.assertRaises(ValueError):
            mm.generate_degraded_memory_books(
                mm.simulate_memory(PROFILE, SCHEDULE, make_units()), 0, seed=1
            )


class MemorizabilityTests(unittest.TestCase):
    def test_absent_and_one_are_identical(self):
        # Backward compatibility: no m field must reproduce the old model.
        plain = mm.simulate_memory(PROFILE, SCHEDULE, make_units())
        units = make_units()
        for u in units:
            u["memorizability"] = 1.0
        explicit = mm.simulate_memory(PROFILE, SCHEDULE, units)
        for key in ("studied_units", "average_passes", "avg_retention_at_exam",
                    "avg_p_clear", "total_pass1_hours_needed"):
            self.assertEqual(plain["summary"][key], explicit["summary"][key], key)
        self.assertEqual(
            [u["pass1_minutes"] for u in plain["units"]],
            [u["pass1_minutes"] for u in explicit["units"]],
        )
        self.assertEqual(plain["summary"]["mean_memorizability"], 1.0)
        self.assertEqual(
            plain["summary"]["effective_total_chars"], plain["summary"]["total_chars"]
        )

    def test_easier_covers_more_harder_covers_less(self):
        # Fixed time, overloaded outline: m>1 must study more units and
        # retain more; m<1 the opposite. This is the whole point of m.
        tight = {"sessions": [
            {"day": 1, "hours": 1.0, "hours_before_exam_at_end": 26.0,
             "review_method": "active_recall"},
            {"day": 2, "hours": 1.0, "hours_before_exam_at_end": 2.0,
             "review_method": "active_recall"},
        ], "overload_behavior": "truncate_tail"}
        results = {}
        for m in (0.7, 1.0, 1.4):
            units = make_units(n=60, char_count=150)
            for u in units:
                u["memorizability"] = m
            results[m] = mm.simulate_memory(PROFILE, tight, units)["summary"]
        self.assertLess(results[0.7]["studied_units"], results[1.0]["studied_units"])
        self.assertLess(results[1.0]["studied_units"], results[1.4]["studied_units"])
        self.assertLess(results[0.7]["avg_retention_at_exam"],
                        results[1.4]["avg_retention_at_exam"])
        self.assertLess(results[1.4]["effective_total_chars"],
                        results[1.0]["effective_total_chars"])

    def test_pass1_minutes_scale_inverse_to_m(self):
        unit = make_units(1)[0]
        base = mm.compute_pass1_minutes(unit, PROFILE)
        unit["memorizability"] = 1.25
        self.assertAlmostEqual(mm.compute_pass1_minutes(unit, PROFILE), base / 1.25)

    def test_validation_bounds(self):
        for bad in (0.5, 1.7, "easy", True):
            units = make_units(1)
            units[0]["memorizability"] = bad
            with self.assertRaisesRegex(ValueError, "memorizability"):
                mm.simulate_memory(PROFILE, SCHEDULE, units)
        for ok in (0.6, 1.6):
            units = make_units(1)
            units[0]["memorizability"] = ok
            mm.simulate_memory(PROFILE, SCHEDULE, units)  # must not raise

    def test_estimator_plain_beats_jargon(self):
        plain = (
            "People buy things for two reasons. Some buy because they love "
            "the thing itself. Some buy for a reward, like cash back. "
            "Paying people can kill the love they had. So pay with care."
        )
        jargon = (
            "The operationalisation of motivational heterogeneity within "
            "incentivisation architectures problematises the "
            "conceptualisation of intrinsic orientation, insofar as "
            "externalities of commodification and responsibilisation "
            "reconfigure subjectivity through performativity."
        )
        self.assertGreater(mm.estimate_memorizability(plain), 1.05)
        self.assertLess(mm.estimate_memorizability(jargon), 0.95)
        self.assertGreater(mm.estimate_memorizability(plain),
                           mm.estimate_memorizability(jargon) + 0.15)

    def test_estimator_bounds_and_explicit_wins(self):
        self.assertEqual(mm.estimate_memorizability("too short"), 1.0)
        dense = " ".join(["operationalisation"] * 60) + "."
        self.assertGreaterEqual(mm.estimate_memorizability(dense), mm.MEMORIZABILITY_MIN)
        units = make_units(2)
        units[0]["memorizability"] = 0.8
        filled = mm.fill_estimated_memorizability(units)
        self.assertEqual(filled[0]["memorizability"], 0.8)
        self.assertEqual(filled[0]["memorizability_source"], "explicit")
        self.assertEqual(filled[1]["memorizability_source"], "estimated")
        self.assertTrue(
            mm.MEMORIZABILITY_MIN <= filled[1]["memorizability"] <= mm.MEMORIZABILITY_MAX
        )


class EvaluatorTests(unittest.TestCase):
    def _run_dir(self, tmp, n=10, scale=1.0):
        run_dir = Path(tmp) / "run_v1"
        for i in range(1, n + 1):
            write_json(run_dir / f"graded_{i:02d}.json", make_graded(f"paper_{i:02d}", scale=scale))
        return run_dir

    def test_evaluate_and_leaderboard_dedupe(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self._run_dir(tmp)
            summary = ev.evaluate_run(run_dir, "v1", "table", 0.80, 0.90, seed=2026)
            self.assertEqual(summary["num_papers"], 10)
            self.assertTrue(0 < summary["headline"]["mean_final_score"] < 100)
            lb_path = Path(tmp) / "leaderboard.json"
            ev.update_leaderboard(lb_path, summary)
            lb = ev.update_leaderboard(lb_path, summary)
            self.assertEqual(len(lb["runs"]), 1)

    def test_expected_papers_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self._run_dir(tmp, n=3)
            with self.assertRaisesRegex(ValueError, "Expected 10 graded papers"):
                ev.evaluate_run(run_dir, "v1", "table", 0.80, 0.90, seed=1)
            summary = ev.evaluate_run(
                run_dir, "calib", "table", 0.80, 0.90, seed=1, expected_papers=3
            )
            self.assertEqual(summary["num_papers"], 3)

    def test_jitter_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self._run_dir(tmp)
            for lo, hi in [(0.9, 0.8), (1.2, 1.3), (0.0, 0.9)]:
                with self.assertRaisesRegex(ValueError, "Jitter"):
                    ev.evaluate_run(run_dir, "v1", "table", lo, hi, seed=1)

    def test_audited_above_max_rejected(self):
        paper = make_graded("paper_01")
        paper["questions"][0]["audited_score"] = 30  # max is 3
        with self.assertRaisesRegex(ValueError, "audited_score"):
            ev.validate_graded_paper(paper)

    def test_loss_breakdown_normalized_for_non_100_papers(self):
        # Regression: with total_possible=200 the loss buckets doubled while
        # jitter_loss stayed on the 100-point scale.
        with tempfile.TemporaryDirectory() as tmp:
            run1 = self._run_dir(tmp, scale=1.0)
            s1 = ev.evaluate_run(run1, "v1", "table", 0.80, 0.90, seed=2026)
            run2 = Path(tmp) / "run_scale2"
            for i in range(1, 11):
                write_json(run2 / f"graded_{i:02d}.json", make_graded(f"paper_{i:02d}", scale=2.0))
            s2 = ev.evaluate_run(run2, "v2", "table", 0.80, 0.90, seed=2026)
            self.assertEqual(s1["headline"]["mean_final_score"], s2["headline"]["mean_final_score"])
            self.assertEqual(s1["avg_loss_breakdown_per_paper"], s2["avg_loss_breakdown_per_paper"])
            self.assertEqual(
                s1["top_missed_topics"][0]["avg_lost_per_paper"],
                s2["top_missed_topics"][0]["avg_lost_per_paper"],
            )

    def test_blank_check_pass_warn_fail_and_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            blank = make_graded("paper_01")
            for q in blank["questions"]:
                q["audited_score"] = 0
            path = write_json(Path(tmp) / "graded_blank.json", blank)
            self.assertEqual(ev.evaluate_blank_sanity_check(path)["verdict"], "PASS")

            warn = copy.deepcopy(blank)
            warn["questions"][-1]["prior_leak_deducted"] = 15
            write_json(path, warn)
            self.assertEqual(ev.evaluate_blank_sanity_check(path)["verdict"], "WARN")

            fail = copy.deepcopy(blank)
            fail["questions"][-1]["audited_score"] = 2
            write_json(path, fail)
            self.assertEqual(ev.evaluate_blank_sanity_check(path)["verdict"], "FAIL")

            # Regression: an empty blank paper used to vacuously PASS.
            write_json(path, {"paper_id": "paper_01", "total_possible": 100, "questions": []})
            with self.assertRaisesRegex(ValueError, "non-empty"):
                ev.evaluate_blank_sanity_check(path)


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, *map(str, args)], capture_output=True, text=True
        )

    def test_examples_run_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run_example"
            proc = self.run_cli(
                ROOT / "scripts/memory_model.py",
                "--profile", ROOT / "examples/profile.json",
                "--schedule", ROOT / "examples/schedule.json",
                "--outline", ROOT / "examples/atomic_outline.json",
                "--out-dir", out, "--num-exams", 10, "--what-if",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((out / "memory_simulation.json").exists())
            self.assertEqual(len(list(out.glob("degraded_memory_*.json"))), 11)  # 10 + blank

    def test_num_exams_zero_is_a_clean_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_cli(
                ROOT / "scripts/memory_model.py",
                "--profile", ROOT / "examples/profile.json",
                "--schedule", ROOT / "examples/schedule.json",
                "--outline", ROOT / "examples/atomic_outline.json",
                "--out-dir", Path(tmp) / "out", "--num-exams", 0,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("--num-exams must be >= 1", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
