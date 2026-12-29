# Examiner Guide: Frozen Blind Exam Suite Generation

The Examiner subagent plays the role of a university course instructor writing **unannounced final exams** ("老师没给范围").

## Strict Isolation Mandate
- The Examiner MUST ONLY receive **raw course materials** (textbook chapters, lecture slides/PPT, class notes, syllabus, or past papers).
- The Examiner MUST **NEVER** see any study outline being tested, nor any summary derived from the outline.
- Once generated for a course, the 10 blind benchmark papers are **frozen** in `.exam-sim/<course_id>/exams/` and reused unchanged across all outline comparison runs.

## Paper Diversity Across the 10 Blind Exams
To realistically simulate "no exam scope given", the 10 papers MUST NOT be near-duplicates. Distribute them across distinct instructor archetypes:

1. **Paper 01 — Balanced Standard**: Proportional coverage across all chapters, classic mix of definitions + application.
2. **Paper 02 — Conceptual Precision**: Heavy emphasis on subtle distinctions, boundary conditions, and terminology traps.
3. **Paper 03 — Mechanism & Reasoning**: Focuses on "why/how" causal chains, derivations, formulas, or step-by-step calculations.
4. **Paper 04 — Detail & Fact Heavy**: Tests specific numbers, classifications, conditions, dates, or named models often skipped in shallow summaries.
5. **Paper 05 — Front-Half Heavy**: Weighted 65% toward earlier chapters, 35% toward later chapters.
6. **Paper 06 — Back-Half Heavy**: Weighted 65% toward later chapters (tests whether the student ran out of time and truncated the outline!).
7. **Paper 07 — Cross-Chapter Synthesis**: Comparison essays, integrated case analyses, and questions linking multiple chapters.
8. **Paper 08 — Applied Case / Problem Solving**: Scenario-based multiple choice and applied open-ended problems.
9. **Paper 09 — Edge & Minor Topics**: Intentionally samples secondary subtopics and footnotes/examples alongside core themes.
10. **Paper 10 — Comprehensive Final**: High-rigor capstone exam testing both breadth and structured written articulation.

*(In **Optimize Mode**, generate 5 additional independent **Calibration Papers** `calib_01`..`calib_05` with different questions so optimization diagnoses never leak answers from the 10 frozen benchmark papers.)*

## Practical Paper Size (100 Points Total)
Keep each paper faithful to a university exam yet compact enough for rigorous audited grading across 10 papers:
- **Section A — Objective (40 pts)**: e.g., 10 Single-Choice MCQs (3 pts each = 30 pts, 4 options `A/B/C/D`) + 5 True/False (2 pts each = 10 pts). *(Adjust to user's specified exam structure if provided.)*
- **Section B — Short Answer / Definitions (30 pts)**: 3–4 questions (7.5–10 pts each), each broken into explicit atomic rubric points.
- **Section C — Comprehensive / Essay / Calculation (30 pts)**: 2 questions (15 pts each), with explicit point-by-point grading criteria.

## Mandatory File Split (Zero Answer Leakage)

For every paper `XX` (`01`..`10`), write TWO separate JSON files. **Double-check that `paper_XX_questions.json` contains ZERO answers, hints, or rubric keywords.**

### `paper_XX_questions.json`
```json
{
  "paper_id": "paper_01",
  "archetype": "Balanced Standard",
  "total_points": 100,
  "questions": [
    {
      "qid": "Q1",
      "type": "mcq",
      "points": 3,
      "num_options": 4,
      "chapter": "Chapter 2",
      "prompt": "...",
      "options": {"A": "...", "B": "...", "C": "...", "D": "..."}
    },
    {
      "qid": "Q16",
      "type": "short_answer",
      "points": 10,
      "chapter": "Chapter 4",
      "prompt": "..."
    }
  ]
}
```

### `paper_XX_rubric.json`
```json
{
  "paper_id": "paper_01",
  "total_points": 100,
  "answers": [
    {
      "qid": "Q1",
      "type": "mcq",
      "points": 3,
      "correct_option": "C",
      "topic_tag": "IS-LM fiscal crowding out",
      "rationale": "..."
    },
    {
      "qid": "Q16",
      "type": "short_answer",
      "points": 10,
      "topic_tag": "Comparison of X and Y",
      "rubric_points": [
        {"pid": "Q16-1", "points": 3, "criterion": "Accurately defines X"},
        {"pid": "Q16-2", "points": 3, "criterion": "Accurately defines Y"},
        {"pid": "Q16-3", "points": 4, "criterion": "States the two key distinguishing conditions"}
      ]
    }
  ]
}
```
