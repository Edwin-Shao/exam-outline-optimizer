#!/usr/bin/env python3
"""
Short-Window Forgetting Curve, Multi-Day/Multi-Method Scheduler, and
10-Exam Monte Carlo Memory Degradation Engine for exam-outline-optimizer.

Zero external dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Short-window power-law decay exponent (calibrated to hours-to-days finals prep)
POWER_ALPHA = 0.55

# Review methods available for repeat passes (Pass 2+, Day 2+ review, pre-exam scan)
REVIEW_METHODS: Dict[str, Dict[str, float]] = {
    "reread": {
        "time_factor": 0.50,          # Faster than Pass 1
        "stability_gain": 1.65,       # Moderate retention boost
        "confusion_reduction": 0.05,  # Slight confusion reduction
    },
    "active_recall": {
        "time_factor": 0.70,          # More effortful than rereading
        "stability_gain": 2.70,       # Strongest retrieval-practice consolidation
        "confusion_reduction": 0.15,
    },
    "framework_compare": {
        "time_factor": 0.60,          # Structured comparison / Feynman recap
        "stability_gain": 2.35,       # High stability boost
        "confusion_reduction": 0.35,  # Strongly reduces concept mix-ups
    },
    "mnemonic_scan": {
        "time_factor": 0.28,          # Very fast keyword/mnemonic refresh
        "stability_gain": 1.45,       # Modest stability, great for pre-exam refresh
        "confusion_reduction": 0.08,
    },
}

DEFAULT_TYPE_MULT = {
    "concept": 1.00,
    "formula": 1.25,
    "fact_detail": 1.35,
    "comparison_framework": 0.85,
}

DEFAULT_FORMAT_MULT = {
    "prose": 1.20,
    "bullets": 1.00,
    "table": 0.85,
    "qa_flashcard": 0.92,
    "mnemonic": 0.78,
}

FORMAT_CONFUSION_MOD = {
    "prose": 1.25,
    "bullets": 1.00,
    "table": 0.70,
    "qa_flashcard": 0.85,
    "mnemonic": 0.80,
}

FORMAT_STABILITY_BONUS = {
    "prose": 0.92,
    "bullets": 1.00,
    "table": 1.12,
    "qa_flashcard": 1.18,
    "mnemonic": 1.15,
}

FAMILIARITY_MULT = {
    "none": 1.00,
    "heard": 0.75,
    "solid": 0.45,
}

# Memorizability coefficient m: how easy a unit's wording is to memorize.
# m = 1.0 is typical academic outline text (the pre-existing behaviour);
# m > 1 is plainer/easier, m < 1 is denser/more jargon-heavy. Ten plain
# words are easier to memorize than ten jargon-heavy words, so equal
# char_counts should not cost equal study time.
#   study time:  effective_chars = char_count / m   (easier -> more
#                units covered per hour)
#   retention:   initial stability x sqrt(m)        (easier material is
#                also forgotten slower, but only with diminishing
#                returns so the two effects do not double-count)
MEMORIZABILITY_MIN = 0.6
MEMORIZABILITY_MAX = 1.6

# Small academic-jargon list for the text estimator. Deliberately short:
# it is a density signal, not a dictionary, and long-word density already
# captures most of the effect.
ACADEMIC_JARGON = frozenset(
    """
    heterogeneity operationalisation operationalization conceptualisation
    conceptualization problematisation problematization institutionalisation
    institutionalization commodification responsibilisation performativity
    governmentality intersectionality epistemological ontological
    methodological paradigmatic discursive sociocultural psychographic
    ethnographic netnography disintermediation reintermediation
    hyperpersonalisation hyperpersonalization personalisation personalization
    contextualisation contextualization gamification incentivisation
    incentivization externalities internalisation internalization
    appropriation prosumption affordances materiality relationality
    liminality reflexivity subjectivity intersubjectivity
    """.split()
)


def validate_inputs(
    profile: Dict[str, Any],
    schedule: Dict[str, Any],
    outline_units: List[Dict[str, Any]],
) -> None:
    """Fail fast with actionable messages instead of tracebacks or silent nonsense."""
    if not isinstance(profile, dict) or not isinstance(schedule, dict):
        raise ValueError("profile.json and schedule.json must each contain a JSON object.")
    if not isinstance(outline_units, list) or not outline_units:
        raise ValueError("atomic_outline.json must contain a non-empty list of units (or {\"units\": [...]}).")

    def _num(name: str, value: Any, lo: float, hi: float) -> None:
        try:
            v = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"profile.{name} must be a number, got {value!r}.") from None
        if not (lo < v <= hi):
            raise ValueError(f"profile.{name} must be in ({lo}, {hi}], got {v}.")

    _num("minutes_per_250_chars", profile.get("minutes_per_250_chars", 15.0), 0, 240)
    _num("next_day_retention_single_pass", profile.get("next_day_retention_single_pass", 0.42), 0, 1)
    _num("daily_focus_cap_hours", profile.get("daily_focus_cap_hours", 3.5), 0, 24)
    _num("confusion_proneness", profile.get("confusion_proneness", 0.20), -1e-9, 1)

    overload = str(schedule.get("overload_behavior", "truncate_tail"))
    if overload not in ("truncate_tail", "rush_skim"):
        raise ValueError(
            f"schedule.overload_behavior must be 'truncate_tail' or 'rush_skim', got {overload!r}."
        )
    sessions = schedule.get("sessions") or []
    if sessions:
        if not any(float(s.get("hours", 0) or 0) > 0 for s in sessions if isinstance(s, dict)):
            raise ValueError("schedule.sessions must contain at least one session with hours > 0.")
        for s in sessions:
            if not isinstance(s, dict):
                raise ValueError("Each schedule session must be a JSON object.")
            if float(s.get("hours", 0) or 0) < 0 or float(s.get("hours_before_exam_at_end", 0) or 0) < 0:
                raise ValueError("Session hours and hours_before_exam_at_end must be >= 0.")
            method = str(s.get("review_method", "auto"))
            if method != "auto" and method not in REVIEW_METHODS:
                raise ValueError(
                    f"Unknown review_method {method!r}; expected 'auto' or one of {sorted(REVIEW_METHODS)}."
                )

    seen_ids = set()
    for idx, unit in enumerate(outline_units):
        if not isinstance(unit, dict):
            raise ValueError(f"Outline unit #{idx + 1} must be a JSON object.")
        uid = str(unit.get("id", "")).strip()
        if not uid:
            raise ValueError(f"Outline unit #{idx + 1} is missing a non-empty 'id' (e.g. \"M-001\").")
        if uid in seen_ids:
            raise ValueError(f"Duplicate outline unit id {uid!r}; ids must be unique.")
        seen_ids.add(uid)
        if not str(unit.get("content", "")).strip():
            raise ValueError(f"Outline unit {uid} is missing non-empty 'content'.")
        cc = unit.get("char_count")
        if cc is not None and (not isinstance(cc, (int, float)) or isinstance(cc, bool) or cc <= 0):
            raise ValueError(f"Outline unit {uid}: char_count must be a positive number, got {cc!r}.")
        mem = unit.get("memorizability")
        if mem is not None and (
            not isinstance(mem, (int, float))
            or isinstance(mem, bool)
            or not (MEMORIZABILITY_MIN <= float(mem) <= MEMORIZABILITY_MAX)
        ):
            raise ValueError(
                f"Outline unit {uid}: memorizability must be a number in "
                f"[{MEMORIZABILITY_MIN}, {MEMORIZABILITY_MAX}], got {mem!r}."
            )
        for field, allowed in (
            ("knowledge_type", DEFAULT_TYPE_MULT),
            ("format_style", DEFAULT_FORMAT_MULT),
            ("prior_familiarity", FAMILIARITY_MULT),
        ):
            value = unit.get(field)
            if value is not None and str(value) not in allowed:
                raise ValueError(
                    f"Outline unit {uid}: {field}={value!r} is not one of {sorted(allowed)}."
                )


def effective_study_hours(raw_hours: float, focus_cap: float) -> float:
    """Apply realistic daily cognitive fatigue curve beyond personal focus cap."""
    if raw_hours <= 0:
        return 0.0
    tier1 = min(raw_hours, focus_cap)
    rem = max(0.0, raw_hours - focus_cap)
    tier2 = min(rem, 2.0) * 0.72
    tier3 = max(0.0, rem - 2.0) * 0.45
    return tier1 + tier2 + tier3


def calibrate_base_stability_hours(r24: float) -> float:
    """
    Solve (1 + 24 / S_base)^(-POWER_ALPHA) = r24 for S_base (in hours).
    Guarantees 1-pass retention at 24h matches the student's reported retention.
    """
    r24_clamped = max(0.15, min(0.85, r24))
    denom = (r24_clamped ** (-1.0 / POWER_ALPHA)) - 1.0
    return 24.0 / max(denom, 1e-6)


def retention_at_gap(delta_hours: float, stability_hours: float) -> float:
    """Short-window power-law retrievability R(delta_t, S)."""
    if stability_hours <= 0:
        return 0.0
    if delta_hours <= 0:
        return 0.99
    return (1.0 + (delta_hours / stability_hours)) ** (-POWER_ALPHA)


def estimate_effective_chars(text: str, explicit_count: Optional[int] = None) -> int:
    """Count Chinese characters + English word equivalents if char_count not given."""
    if explicit_count is not None and explicit_count > 0:
        return int(explicit_count)
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin_words = len(re.findall(r"[A-Za-z0-9_]+", text))
    return max(15, cjk + int(latin_words * 1.5))


def estimate_memorizability(text: str) -> float:
    """
    Estimate m from unit text features (stdlib only, bounded heuristic).

    Reference point (m = 1.0) is typical academic outline text: ~16-word
    sentences, ~7-word clauses, ~6.4-char average word, 16% long words
    (>=10 chars), 5% proper names, 1% numeric tokens, 0.5% jargon-list
    words. Shorter sentences/clauses, shorter and plainer words, and
    bullet structure raise m; long words, jargon, dense proper names and
    numbers lower it. The result is clamped to
    [MEMORIZABILITY_MIN, MEMORIZABILITY_MAX].

    This is a heuristic, not a measurement: calibrate against the actual
    learner (e.g. time them memorizing one plain and one dense unit and
    rescale m) before trusting absolute values. Relative comparisons of
    outlines written in different styles are the intended use.
    """
    # Strip a leading "[T1Q1 · Define]"-style tag: it is metadata, not prose.
    body = re.sub(r"^\s*\[[^\]]+\]\s*", "", str(text or ""))
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", body)
    if len(words) < 5:
        return 1.0
    n = len(words)
    sentences = [s for s in re.split(r"[.!?]+", body) if len(s.split()) > 2] or [body]
    clauses = [s for s in re.split(r"[.!?;:,]+", body) if len(s.split()) > 2] or [body]
    sent_len = n / len(sentences)
    clause_len = n / len(clauses)
    avg_word_len = sum(len(w) for w in words) / n
    long_word_density = sum(1 for w in words if len(w) >= 10) / n
    proper_name_density = len(re.findall(r"(?<!^)\b[A-Z][a-z]{2,}\b", body)) / n
    numeric_density = len(re.findall(r"\b\d+(?:\.\d+)?%?\b", body)) / n
    jargon_density = sum(1 for w in words if w.lower() in ACADEMIC_JARGON) / n
    bullets = len(re.findall(r"(?:^|\n)\s*(?:[-*•]|\d+[.)])\s", body)) + body.count("•")
    bullets_per_100_words = bullets / max(n / 100.0, 0.01)

    log_m = (
        -0.22 * math.log(sent_len / 16.0)
        - 0.18 * math.log(clause_len / 7.0)
        - 0.55 * math.log(avg_word_len / 6.4)
        - 1.2 * (long_word_density - 0.16)
        - 0.8 * (proper_name_density - 0.05)
        - 2.0 * (numeric_density - 0.01)
        - 6.0 * (jargon_density - 0.005)
        + 0.03 * min(bullets_per_100_words, 3.0)
    )
    return max(MEMORIZABILITY_MIN, min(MEMORIZABILITY_MAX, math.exp(log_m)))


def resolve_memorizability(unit: Dict[str, Any], estimate: bool = False) -> float:
    """Explicit memorizability wins; else estimate from text if asked; else 1.0."""
    mem = unit.get("memorizability")
    if mem is not None:
        return float(mem)
    if estimate:
        return estimate_memorizability(str(unit.get("content", "")))
    return 1.0


def fill_estimated_memorizability(units: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return copies with memorizability estimated from text where absent."""
    filled = []
    for unit in units:
        copy = dict(unit)
        if copy.get("memorizability") is None:
            copy["memorizability"] = round(estimate_memorizability(str(copy.get("content", ""))), 4)
            copy["memorizability_source"] = "estimated"
        else:
            copy.setdefault("memorizability_source", "explicit")
        filled.append(copy)
    return filled


def compute_pass1_minutes(
    unit: Dict[str, Any],
    profile: Dict[str, Any],
) -> float:
    """Personalized Pass-1 memorization time (in minutes) for an atomic knowledge unit."""
    mins_per_250 = float(profile.get("minutes_per_250_chars", 15.0))
    chars_per_min = 250.0 / max(mins_per_250, 1.0)

    content = str(unit.get("content", ""))
    eff_chars = estimate_effective_chars(content, unit.get("char_count"))

    k_type = str(unit.get("knowledge_type", "concept"))
    fmt = str(unit.get("format_style", "bullets"))
    chapter = str(unit.get("chapter", ""))
    fam_override = unit.get("prior_familiarity")
    if not fam_override:
        fam_map = profile.get("chapter_familiarity", {})
        fam_override = fam_map.get(chapter, "none")

    type_mults = {**DEFAULT_TYPE_MULT, **profile.get("type_difficulty_multipliers", {})}
    fmt_mults = {**DEFAULT_FORMAT_MULT, **profile.get("format_preference_multipliers", {})}

    w_type = float(type_mults.get(k_type, 1.0))
    w_fmt = float(fmt_mults.get(fmt, 1.0))
    w_fam = float(FAMILIARITY_MULT.get(str(fam_override), 1.0))

    # Working-memory chunk overload penalty for overly long unstructured blocks.
    # Based on raw length (block structure), not m-adjusted length, so the
    # memorizability discount is not applied twice to the same effect.
    chunk_penalty = 1.0
    if eff_chars > 160 and fmt in ("prose", "bullets"):
        chunk_penalty += 0.15 * ((eff_chars - 160) / 160.0)

    # Easier wording -> fewer effective chars -> more units per hour.
    mem = resolve_memorizability(unit)
    return (eff_chars / mem / chars_per_min) * w_type * w_fmt * w_fam * chunk_penalty


def pick_auto_review_method(
    session: Dict[str, Any],
    remaining_minutes: float,
    est_full_pass1_minutes: float,
    dominant_format: str,
) -> str:
    """Choose the highest-leverage review method when review_method == 'auto'."""
    hrs_before_exam = float(session.get("hours_before_exam_at_end", 12.0))
    if hrs_before_exam <= 6.0 and remaining_minutes < est_full_pass1_minutes * 0.45:
        return "mnemonic_scan"
    if dominant_format == "table":
        return "framework_compare"
    if dominant_format == "qa_flashcard":
        return "active_recall"
    if hrs_before_exam <= 4.0:
        return "mnemonic_scan"
    return "active_recall"


def normalize_sessions(schedule: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], float]:
    """
    Convert schedule sessions into chronological timeline [t_start, t_end] in hours
    leading up to t_exam.
    """
    raw_sessions = list(schedule.get("sessions", []))
    if not raw_sessions:
        # Fallback: build from days_until_exam + total_hours
        days = int(schedule.get("days_until_exam", 3))
        total_h = float(schedule.get("total_hours", 6.0))
        per_day = total_h / max(days, 1)
        for d in range(1, days + 1):
            hrs_before = max(2.0, (days - d) * 24.0 + 2.0)
            raw_sessions.append(
                {
                    "day": d,
                    "hours": per_day,
                    "hours_before_exam_at_end": hrs_before,
                    "review_method": "auto",
                    "late_night": False,
                }
            )

    # Sort chronologically: largest hours_before_exam_at_end first
    raw_sessions.sort(
        key=lambda s: float(s.get("hours_before_exam_at_end", 0.0)) + float(s.get("hours", 0.0)),
        reverse=True,
    )
    t_exam = max(
        float(s.get("hours_before_exam_at_end", 0.0)) + float(s.get("hours", 0.0))
        for s in raw_sessions
    )
    normalized = []
    for idx, s in enumerate(raw_sessions, start=1):
        hrs = float(s.get("hours", 0.0))
        h_before_end = float(s.get("hours_before_exam_at_end", 0.0))
        t_end = t_exam - h_before_end
        t_start = max(0.0, t_end - hrs)
        normalized.append(
            {
                "day": int(s.get("day", idx)),
                "raw_hours": hrs,
                "hours_before_exam_at_end": h_before_end,
                "t_start": t_start,
                "t_end": t_end,
                "review_method": str(s.get("review_method", "auto")),
                "late_night": bool(s.get("late_night", False)),
            }
        )
    return normalized, t_exam


def simulate_memory(
    profile: Dict[str, Any],
    schedule: Dict[str, Any],
    outline_units: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Run chronological multi-day, multi-pass, multi-method learning & forgetting
    simulation and output exam-time (P_clear, P_fuzzy, P_forgot) per unit.
    """
    validate_inputs(profile, schedule, outline_units)
    focus_cap = float(profile.get("daily_focus_cap_hours", 3.5))
    r24 = float(profile.get("next_day_retention_single_pass", 0.42))
    base_stability = calibrate_base_stability_hours(r24)
    confusion_base = float(profile.get("confusion_proneness", 0.20))
    overload_behavior = str(schedule.get("overload_behavior", "truncate_tail"))

    sessions, t_exam = normalize_sessions(schedule)
    for s in sessions:
        s["effective_hours"] = effective_study_hours(s["raw_hours"], focus_cap)
        s["effective_minutes"] = s["effective_hours"] * 60.0
        s["consolidation_mult"] = 0.80 if s["late_night"] else 1.00

    total_raw_hours = sum(s["raw_hours"] for s in sessions)
    total_eff_hours = sum(s["effective_hours"] for s in sessions)
    total_eff_minutes = total_eff_hours * 60.0

    # Dominant outline format (for auto review method selection)
    fmt_counts: Dict[str, int] = {}
    items: List[Dict[str, Any]] = []
    for unit in outline_units:
        fmt = str(unit.get("format_style", "bullets"))
        fmt_counts[fmt] = fmt_counts.get(fmt, 0) + 1
        p1_min = compute_pass1_minutes(unit, profile)
        items.append(
            {
                "id": str(unit["id"]),
                "chapter": str(unit.get("chapter", "")),
                "title": str(unit.get("title", "")),
                "content": str(unit.get("content", "")),
                "char_count": estimate_effective_chars(
                    str(unit.get("content", "")), unit.get("char_count")
                ),
                "knowledge_type": str(unit.get("knowledge_type", "concept")),
                "format_style": fmt,
                "memorizability": resolve_memorizability(unit),
                "pass1_minutes": p1_min,
                "passes": 0,
                "stability_hours": 0.0,
                "last_studied_hour": None,
                "methods_used": [],
                "confusion_reduction_accum": 0.0,
                "partial_minutes": 0.0,
                "partial_sessions": 0,
                "last_partial_hour": None,
            }
        )

    dominant_format = max(fmt_counts, key=fmt_counts.get) if fmt_counts else "bullets"
    total_pass1_minutes = sum(it["pass1_minutes"] for it in items)
    total_chars = sum(it["char_count"] for it in items)

    # Check overload rush_skim scaling
    skim_scale = 1.0
    skim_stability_penalty = 1.0
    if (
        overload_behavior == "rush_skim"
        and total_pass1_minutes > total_eff_minutes
        and total_eff_minutes > 0
    ):
        skim_scale = total_eff_minutes / total_pass1_minutes
        skim_stability_penalty = skim_scale ** 1.35

    session_logs: List[Dict[str, Any]] = []
    next_unstudied_idx = 0

    for s in sessions:
        rem_min = s["effective_minutes"]
        if rem_min <= 0 or not items:
            session_logs.append(
                {
                    "day": s["day"],
                    "raw_hours": s["raw_hours"],
                    "effective_hours": round(s["effective_hours"], 2),
                    "new_items_learned": 0,
                    "items_reviewed": 0,
                    "review_method_used": None,
                    "minutes_spent_new": 0.0,
                    "minutes_spent_review": 0.0,
                }
            )
            continue

        new_count = 0
        partial_count = 0
        rev_count = 0
        mins_new = 0.0
        mins_rev = 0.0
        used_review_method: Optional[str] = None

        # Helper to map elapsed session progress to exact study timestamp
        eff_total = max(s["effective_minutes"], 1e-6)

        def current_hour(remaining: float) -> float:
            frac = 1.0 - (remaining / eff_total)
            return s["t_start"] + frac * (s["t_end"] - s["t_start"])

        # Step A: First-pass learning of unstudied items.
        # Partial progress carries over across sessions, so one oversized unit
        # can no longer block the whole queue forever with 0 items studied:
        # it is resumed next session, and if the exam arrives with >=60% of it
        # covered it still counts as a (penalized) partial pass.
        while next_unstudied_idx < len(items) and rem_min > 0.01:
            it = items[next_unstudied_idx]
            cost = it["pass1_minutes"] * skim_scale
            remaining_cost = max(0.0, cost - it["partial_minutes"])
            if rem_min + 1e-6 >= remaining_cost:
                rem_min -= remaining_cost
                mins_new += remaining_cost
                t_now = current_hour(rem_min)
                fmt_bonus = FORMAT_STABILITY_BONUS.get(it["format_style"], 1.0)
                # Fragmented first passes encode slightly worse than one sitting.
                fragmentation_penalty = 0.92 ** it["partial_sessions"]
                it["passes"] = 1
                it["stability_hours"] = (
                    base_stability
                    * fmt_bonus
                    * math.sqrt(it["memorizability"])
                    * s["consolidation_mult"]
                    * skim_stability_penalty
                    * fragmentation_penalty
                )
                it["last_studied_hour"] = t_now
                it["methods_used"].append(
                    "first_pass_carryover" if it["partial_sessions"] else "first_pass"
                )
                it["partial_minutes"] = cost
                new_count += 1
                next_unstudied_idx += 1
            elif rem_min >= 5.0:
                # Spend the rest of the session on this unit and resume it
                # next session instead of discarding the progress.
                it["partial_minutes"] += rem_min
                it["partial_sessions"] += 1
                it["last_partial_hour"] = s["t_end"]
                mins_new += rem_min
                rem_min = 0.0
                partial_count += 1
                break
            else:
                # A few stray minutes are worth more as review (Step B).
                break

        # Step B: Repeat passes / next-day review if time remains!
        if rem_min > 0.5 and next_unstudied_idx > 0:
            req_method = s["review_method"]
            if req_method == "auto" or req_method not in REVIEW_METHODS:
                req_method = pick_auto_review_method(
                    s, rem_min, total_pass1_minutes, dominant_format
                )
            method_cfg = REVIEW_METHODS[req_method]
            used_review_method = req_method

            # Loop over studied items, always picking the lowest current retrievability first.
            # The per-item cap starts at 2 per session (no endless re-clicking one
            # tiny item), but rises when every item is capped and time remains:
            # otherwise extra study time was silently wasted and what-if "+2h"
            # could paradoxically lower retention.
            session_review_counts: Dict[str, int] = {}
            review_cap = 2
            while rem_min > 0.25:
                t_now = current_hour(rem_min)
                candidates = []
                for it in items[:next_unstudied_idx]:
                    if session_review_counts.get(it["id"], 0) >= review_cap:
                        continue
                    gap = max(0.0, t_now - float(it["last_studied_hour"]))
                    r_pre = retention_at_gap(gap, it["stability_hours"])
                    candidates.append((r_pre, -gap, it))

                if not candidates:
                    review_cap += 1
                    if review_cap > 6:
                        break
                    continue
                candidates.sort(key=lambda x: (x[0], x[1], x[2]["id"]))
                r_pre, _, target = candidates[0]
                gap = max(0.0, t_now - float(target["last_studied_hour"]))

                # Review is faster when retrievability is higher (familiarity speedup)
                review_cost = (
                    target["pass1_minutes"]
                    * method_cfg["time_factor"]
                    * (0.35 + 0.65 * (1.0 - r_pre))
                )
                review_cost = max(0.25, review_cost)

                if rem_min < review_cost:
                    # Try finding a smaller candidate if time is almost out
                    smaller = [
                        c for c in candidates[1:]
                        if max(
                            0.25,
                            c[2]["pass1_minutes"]
                            * method_cfg["time_factor"]
                            * (0.35 + 0.65 * (1.0 - c[0])),
                        )
                        <= rem_min
                    ]
                    if not smaller:
                        break
                    r_pre, _, target = smaller[0]
                    gap = max(0.0, t_now - float(target["last_studied_hour"]))
                    review_cost = max(
                        0.25,
                        target["pass1_minutes"]
                        * method_cfg["time_factor"]
                        * (0.35 + 0.65 * (1.0 - r_pre)),
                    )

                rem_min -= review_cost
                mins_rev += review_cost
                t_after = current_hour(rem_min)

                # Spacing effect: overnight / next-day review gives much bigger gain than same-day repeat
                if gap >= 8.0:
                    spacing_bonus = 1.45 + 0.35 * min(1.0, (1.0 - r_pre) / 0.60)
                else:
                    spacing_bonus = 1.00 + 0.30 * (gap / 8.0)

                # Diminishing marginal stability gain after pass 3, and sharply
                # diminishing returns for 3rd+ reviews inside one session
                # (massed re-scanning is not spaced retrieval practice).
                diminish = 1.0 if target["passes"] <= 2 else (0.82 ** (target["passes"] - 2))
                session_count = session_review_counts.get(target["id"], 0)
                if session_count >= 2:
                    diminish *= 0.40 ** (session_count - 1)
                effective_gain = 1.0 + (method_cfg["stability_gain"] - 1.0) * diminish

                target["passes"] += 1
                target["stability_hours"] = min(
                    2400.0,
                    target["stability_hours"]
                    * effective_gain
                    * spacing_bonus
                    * s["consolidation_mult"],
                )
                target["last_studied_hour"] = t_after
                target["methods_used"].append(req_method)
                target["confusion_reduction_accum"] = min(
                    0.60,
                    target["confusion_reduction_accum"] + method_cfg["confusion_reduction"],
                )
                session_review_counts[target["id"]] = session_review_counts.get(target["id"], 0) + 1
                rev_count += 1

        session_logs.append(
            {
                "day": s["day"],
                "raw_hours": round(s["raw_hours"], 2),
                "effective_hours": round(s["effective_hours"], 2),
                "hours_before_exam_at_end": s["hours_before_exam_at_end"],
                "new_items_learned": new_count,
                "items_partially_studied": partial_count,
                "items_reviewed": rev_count,
                "review_method_used": used_review_method,
                "minutes_spent_new": round(mins_new, 1),
                "minutes_spent_review": round(mins_rev, 1),
                "minutes_unused": round(max(0.0, rem_min), 1),
            }
        )

    # Finalize a head unit left incomplete at exam time: >=60% covered counts
    # as a penalized partial pass instead of vanishing entirely.
    if next_unstudied_idx < len(items):
        head = items[next_unstudied_idx]
        head_cost = head["pass1_minutes"] * skim_scale
        if head_cost > 0 and head["partial_minutes"] >= 0.60 * head_cost:
            frac_done = min(1.0, head["partial_minutes"] / head_cost)
            head["passes"] = 1
            head["stability_hours"] = (
                base_stability
                * FORMAT_STABILITY_BONUS.get(head["format_style"], 1.0)
                * math.sqrt(head["memorizability"])
                * skim_stability_penalty
                * (frac_done ** 1.5)
                * (0.92 ** head["partial_sessions"])
            )
            head["last_studied_hour"] = head["last_partial_hour"]
            head["methods_used"].append("first_pass_partial")

    # Compute exam-time retention & 3-state probabilities (clear / fuzzy / forgot)
    studied_count = sum(1 for it in items if it["passes"] > 0)
    # Volume-driven interference grows softly as total studied items increase
    volume_interference = min(0.18, 0.03 * math.log1p(studied_count / 10.0))

    unit_results: List[Dict[str, Any]] = []
    for it in items:
        if it["passes"] == 0 or it["last_studied_hour"] is None:
            r_exam = 0.0
            p_clear, p_fuzzy, p_forgot = 0.0, 0.0, 1.0
        else:
            gap_to_exam = max(0.0, t_exam - float(it["last_studied_hour"]))
            r_exam = retention_at_gap(gap_to_exam, it["stability_hours"])

            fmt_cmod = FORMAT_CONFUSION_MOD.get(it["format_style"], 1.0)
            c_raw = (confusion_base + volume_interference) * fmt_cmod
            c_eff = max(0.04, min(0.45, c_raw * (1.0 - it["confusion_reduction_accum"])))

            p_clear = max(0.0, min(0.98, r_exam * (1.0 - c_eff)))
            p_fuzzy = min(1.0 - p_clear, r_exam * c_eff + (1.0 - r_exam) * r_exam * 0.50)
            p_forgot = max(0.0, 1.0 - p_clear - p_fuzzy)

        unit_results.append(
            {
                "id": it["id"],
                "chapter": it["chapter"],
                "title": it["title"],
                "content": it["content"],
                "char_count": it["char_count"],
                "knowledge_type": it["knowledge_type"],
                "format_style": it["format_style"],
                "memorizability": round(it["memorizability"], 4),
                "effective_char_count": round(it["char_count"] / it["memorizability"], 1),
                "pass1_minutes": round(it["pass1_minutes"], 2),
                "passes": it["passes"],
                "methods_used": it["methods_used"],
                "stability_hours": round(it["stability_hours"], 2),
                "retention_at_exam": round(r_exam, 4),
                "p_clear": round(p_clear, 4),
                "p_fuzzy": round(p_fuzzy, 4),
                "p_forgot": round(p_forgot, 4),
            }
        )

    n_units = max(len(unit_results), 1)
    avg_passes = sum(u["passes"] for u in unit_results) / n_units
    avg_retention = sum(u["retention_at_exam"] for u in unit_results) / n_units
    avg_clear = sum(u["p_clear"] for u in unit_results) / n_units
    avg_fuzzy = sum(u["p_fuzzy"] for u in unit_results) / n_units
    avg_forgot = sum(u["p_forgot"] for u in unit_results) / n_units
    studied_ratio = studied_count / n_units

    if studied_ratio < 0.98 or skim_scale < 0.98:
        regime = "overloaded"
        regime_label = "超载（时间不够背完一遍）"
    elif avg_passes < 1.60:
        regime = "single_pass"
        regime_label = "单轮极限（基本只能背一遍，仅够少量局部回顾）"
    else:
        regime = "multi_pass"
        regime_label = "多轮巩固（精炼高效，可重复背诵并跨天回顾）"

    warnings: List[str] = []
    max_session_minutes = max((s["effective_minutes"] for s in sessions), default=0.0)
    oversized = [it["id"] for it in items if it["pass1_minutes"] > max_session_minutes > 0]
    if oversized:
        warnings.append(
            f"{len(oversized)} unit(s) need longer than any single session "
            f"({', '.join(oversized[:5])}); consider splitting them into smaller atomic units."
        )
    unused_minutes = sum(log.get("minutes_unused", 0.0) for log in session_logs)
    if unused_minutes > 15:
        warnings.append(f"{unused_minutes:.0f} effective study minutes went unused.")

    return {
        "summary": {
            "total_units": len(unit_results),
            "total_chars": total_chars,
            "effective_total_chars": round(
                sum(it["char_count"] / it["memorizability"] for it in items), 1
            ),
            "mean_memorizability": round(
                sum(it["memorizability"] for it in items) / max(len(items), 1), 4
            ),
            "total_pass1_hours_needed": round(total_pass1_minutes / 60.0, 2),
            "total_raw_study_hours": round(total_raw_hours, 2),
            "total_effective_study_hours": round(total_eff_hours, 2),
            "studied_units": studied_count,
            "studied_ratio": round(studied_ratio, 4),
            "average_passes": round(avg_passes, 2),
            "regime": regime,
            "regime_label": regime_label,
            "avg_retention_at_exam": round(avg_retention, 4),
            "avg_p_clear": round(avg_clear, 4),
            "avg_p_fuzzy": round(avg_fuzzy, 4),
            "avg_p_forgot": round(avg_forgot, 4),
            "base_stability_hours_1pass": round(base_stability, 2),
            "warnings": warnings,
        },
        "session_logs": session_logs,
        "units": unit_results,
    }


def degrade_text_to_fuzzy(title: str, content: str, rng: random.Random) -> str:
    """
    Deterministically degrade a memory item into a 'fuzzy' partial-recall version:
    masks precise numbers, years, formulas, parenthetical qualifiers, and drops ~40%
    of secondary clauses so the Student subagent experiences tip-of-the-tongue recall.
    """
    text = content.strip()
    if not text:
        return f"[FUZZY_MEMORY] 模糊记得标题：{title}"

    # 1. Mask numbers, years, percentages, and formula right-hand sides
    text = re.sub(r"=\s*[^，。；;\n]+", "= [公式细节记不清]", text)
    text = re.sub(r"\d+(?:\.\d+)?%?", "[某数值]", text)
    text = re.sub(r"[（(][^（）()]{2,30}[）)]", "([细节模糊])", text)

    # 2. Split into clauses and randomly obscure ~40% of non-first clauses
    parts = re.split(r"([，。；;、\n])", text)
    clauses: List[Tuple[str, str]] = []
    i = 0
    while i < len(parts):
        seg = parts[i]
        sep = parts[i + 1] if i + 1 < len(parts) else ""
        if seg.strip():
            clauses.append((seg, sep))
        i += 2

    if len(clauses) <= 1:
        # Keep first half of a single short clause
        cut = max(6, int(len(text) * 0.55))
        degraded = text[:cut] + "... [后半部分记不清]"
    else:
        kept = []
        for idx, (seg, sep) in enumerate(clauses):
            if idx == 0 or rng.random() > 0.42:
                kept.append(seg + sep)
            else:
                kept.append("[___]" + sep)
        degraded = "".join(kept)

    return f"[FUZZY_MEMORY] 模糊印象（缺失细节不可脑补）：{degraded}"


def generate_degraded_memory_books(
    simulation: Dict[str, Any],
    num_exams: int,
    seed: int,
) -> List[Dict[str, Any]]:
    """Sample `num_exams` independent post-forgetting memory books for closed-book testing."""
    if num_exams < 1:
        raise ValueError(f"num_exams must be >= 1, got {num_exams}.")
    rng = random.Random(seed)
    books: List[Dict[str, Any]] = []

    for exam_idx in range(1, num_exams + 1):
        remembered_items: List[Dict[str, Any]] = []
        clear_cnt = 0
        fuzzy_cnt = 0
        forgot_cnt = 0

        for u in simulation["units"]:
            roll = rng.random()
            if roll < u["p_clear"]:
                clear_cnt += 1
                remembered_items.append(
                    {
                        "id": u["id"],
                        "chapter": u["chapter"],
                        "title": u["title"],
                        "state": "clear",
                        "content": u["content"],
                    }
                )
            elif roll < u["p_clear"] + u["p_fuzzy"]:
                fuzzy_cnt += 1
                remembered_items.append(
                    {
                        "id": u["id"],
                        "chapter": u["chapter"],
                        "title": u["title"],
                        "state": "fuzzy",
                        "content": degrade_text_to_fuzzy(u["title"], u["content"], rng),
                    }
                )
            else:
                forgot_cnt += 1
                # Completely forgotten -> omitted from the student's exam memory book

        books.append(
            {
                "exam_index": exam_idx,
                "paper_id": f"paper_{exam_idx:02d}",
                "stats": {
                    "clear_count": clear_cnt,
                    "fuzzy_count": fuzzy_cnt,
                    "forgot_count": forgot_cnt,
                    "total_outline_units": len(simulation["units"]),
                },
                "memory_items": remembered_items,
            }
        )

    return books


def run_what_if(
    profile: Dict[str, Any],
    schedule: Dict[str, Any],
    outline_units: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compare time deltas (-2h, current, +2h, +4h) and Day-2 review methods."""
    base_sessions = schedule.get("sessions", [])
    time_scenarios = []
    for delta in (-2.0, 0.0, 2.0, 4.0):
        mod_sched = json.loads(json.dumps(schedule))
        if mod_sched.get("sessions"):
            total_now = sum(float(s.get("hours", 0.0)) for s in mod_sched["sessions"])
            target = max(0.5, total_now + delta)
            scale = target / max(total_now, 1e-6)
            for s in mod_sched["sessions"]:
                s["hours"] = round(float(s["hours"]) * scale, 2)
        else:
            mod_sched["total_hours"] = max(0.5, float(mod_sched.get("total_hours", 6.0)) + delta)
        sim = simulate_memory(profile, mod_sched, outline_units)["summary"]
        time_scenarios.append(
            {
                "delta_hours": delta,
                "raw_hours": sim["total_raw_study_hours"],
                "regime": sim["regime"],
                "avg_passes": sim["average_passes"],
                "avg_retention_at_exam": sim["avg_retention_at_exam"],
                "avg_p_clear": sim["avg_p_clear"],
            }
        )

    method_scenarios = []
    if base_sessions:
        for method in ("reread", "active_recall", "framework_compare", "mnemonic_scan"):
            mod_sched = json.loads(json.dumps(schedule))
            for s in mod_sched["sessions"]:
                s["review_method"] = method
            sim = simulate_memory(profile, mod_sched, outline_units)["summary"]
            method_scenarios.append(
                {
                    "review_method": method,
                    "avg_passes": sim["average_passes"],
                    "avg_retention_at_exam": sim["avg_retention_at_exam"],
                    "avg_p_clear": sim["avg_p_clear"],
                    "avg_p_fuzzy": sim["avg_p_fuzzy"],
                }
            )

    return {"time_sensitivity": time_scenarios, "method_comparison": method_scenarios}


def build_blank_memory_book(paper_id: str = "paper_01") -> Dict[str, Any]:
    """
    Create a zero-memory book (empty memory_items) for anti-prior-leak faithfulness
    calibration (inspired by StuSim-Faithfulness). Any non-guess score on this book
    proves prior-knowledge leakage or auditor failure.
    """
    return {
        "exam_index": 0,
        "paper_id": paper_id,
        "is_blank_sanity_check": True,
        "stats": {
            "clear_count": 0,
            "fuzzy_count": 0,
            "forgot_count": 0,
            "total_outline_units": 0,
        },
        "memory_items": [],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate student memory & generate degraded exam memory books.")
    parser.add_argument("--profile", help="Path to profile.json (required unless --blank-only)")
    parser.add_argument("--schedule", help="Path to schedule.json (required unless --blank-only)")
    parser.add_argument("--outline", help="Path to atomic_outline.json (required unless --blank-only)")
    parser.add_argument("--out-dir", required=True, help="Directory to write simulation outputs and degraded memory books")
    parser.add_argument("--num-exams", type=int, default=10, help="Number of independent exam memory books (default: 10)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducible sampling")
    parser.add_argument("--what-if", action="store_true", help="Include time and review-method what-if sensitivity tables")
    parser.add_argument("--estimate-memorizability", action="store_true", help="Estimate each unit's memorizability coefficient m from its text (explicit m in the outline always wins); default m=1.0 reproduces the original model")
    parser.add_argument("--blank-only", action="store_true", help="Only emit degraded_memory_blank.json for anti-prior-leak self-check")
    parser.add_argument("--blank-paper-id", default="paper_01", help="Paper ID used for blank anti-leak check (default: paper_01)")
    parser.add_argument("--no-blank-check", action="store_true", help="Skip emitting degraded_memory_blank.json")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.blank_only:
        blank_book = build_blank_memory_book(args.blank_paper_id)
        (out_dir / "degraded_memory_blank.json").write_text(
            json.dumps(blank_book, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[OK] Emitted zero-memory anti-leak check book -> {out_dir / 'degraded_memory_blank.json'}")
        return

    if not (args.profile and args.schedule and args.outline):
        parser.error("--profile, --schedule, and --outline are required unless --blank-only is set.")
    if args.num_exams < 1:
        parser.error(f"--num-exams must be >= 1, got {args.num_exams}.")

    try:
        profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
        schedule = json.loads(Path(args.schedule).read_text(encoding="utf-8"))
        outline_raw = json.loads(Path(args.outline).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        parser.error(f"Input file not found: {exc.filename}")
    except json.JSONDecodeError as exc:
        parser.error(f"Invalid JSON in an input file: {exc.msg} (line {exc.lineno}).")
    outline_units = outline_raw["units"] if isinstance(outline_raw, dict) and "units" in outline_raw else outline_raw
    if args.estimate_memorizability:
        outline_units = fill_estimated_memorizability(outline_units)

    try:
        simulation = simulate_memory(profile, schedule, outline_units)
    except ValueError as exc:
        parser.error(str(exc))
    if args.what_if:
        simulation["what_if"] = run_what_if(profile, schedule, outline_units)

    (out_dir / "memory_simulation.json").write_text(
        json.dumps(simulation, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    books = generate_degraded_memory_books(simulation, args.num_exams, args.seed)
    for book in books:
        fname = f"degraded_memory_{book['exam_index']:02d}.json"
        (out_dir / fname).write_text(
            json.dumps(book, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    if not args.no_blank_check:
        blank_book = build_blank_memory_book(args.blank_paper_id)
        (out_dir / "degraded_memory_blank.json").write_text(
            json.dumps(blank_book, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    s = simulation["summary"]
    print(
        f"[OK] Regime={s['regime']} | Units={s['total_units']} ({s['total_chars']} chars) | "
        f"Pass1Needed={s['total_pass1_hours_needed']}h vs EffAvail={s['total_effective_study_hours']}h | "
        f"AvgPasses={s['average_passes']} | AvgRetention={s['avg_retention_at_exam']*100:.1f}% "
        f"(Clear {s['avg_p_clear']*100:.1f}% / Fuzzy {s['avg_p_fuzzy']*100:.1f}% / Forgot {s['avg_p_forgot']*100:.1f}%)"
    )
    for warning in s.get("warnings", []):
        print(f"[WARN] {warning}")


if __name__ == "__main__":
    main()
