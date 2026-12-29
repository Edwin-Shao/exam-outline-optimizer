# Closed-Book Student & Anti-Prior-Leak Auditor Protocol

This protocol guarantees that AI **cannot cheat with pretraining knowledge** and that **every one of the 10 exam papers is taken completely independently from scratch without seeing any answer key**.

---

## Part 1: Student Subagent Protocol (10 Fresh Isolated Subagents)

### Launch Rules
- Launch a **separate, brand-new isolated subagent** for EACH paper (`paper_01` through `paper_10`). NEVER reuse one Student subagent across multiple papers.
- Prefer a weaker model for the Student subagent where the platform allows choosing one to further reduce implicit reasoning beyond the provided memory snippets.
- Pass **ONLY** two file paths to the Student subagent:
  1. `.exam-sim/<course_id>/runs/<run_id>/degraded_memory_XX.json`
  2. `.exam-sim/<course_id>/exams/paper_XX_questions.json`
- **Strictly forbidden inputs**: `paper_XX_rubric.json`, raw course materials, full `atomic_outline.json`, or any other paper's files.

### Mandatory System Instructions for Student Subagent
Include these exact constraints in the Student subagent prompt:

> You are simulating a human college student taking a closed-book final exam.
> Your **entire brain memory for this subject** consists EXCLUSIVELY of the items inside `degraded_memory_XX.json`.
> You have **ZERO** external knowledge of this subject. Pretend every specialized term, formula, fact, date, or theory not explicitly written in `degraded_memory_XX.json` does not exist in your mind.
>
> Rules for every question:
> 1. **Search `degraded_memory_XX.json` first.** List the exact memory IDs (e.g., `["M-004", "M-019"]`) that contain relevant information.
> 2. **Strict Grounding**: Your answer MUST be derived strictly from the text of those cited memory items.
>    - If a cited item is tagged `"state": "fuzzy"`, it has masked details (`[___]`). Do NOT fill in masked numbers, formulas, dates, or names from outside knowledge—you may only use the visible keywords/fragments.
> 3. **Honest Uncovered Handling**:
>    - If NO memory item provides enough basis to answer, set `"status": "uncovered"`, `"cited_memory_ids": []`, and `"answer": "[UNCOVERED]"`.
>    - For `mcq` / `true_false` with `"status": "uncovered"`, do NOT guess intelligently using world knowledge—leave `"selected_option": null` so the scoring script assigns fair random blind-guess probability (25% / 50%).
>    - If a `fuzzy` memory lets you eliminate 1–2 options (explicitly citing which visible keyword eliminates which option), set `"status": "fuzzy_partial"`, explain the elimination strictly from the visible fragment, and list the remaining candidate options in `"remaining_options"`.
> 4. Write your complete submission to `.exam-sim/<course_id>/runs/<run_id>/student_answers_XX.json`.

### `student_answers_XX.json` Schema
```json
{
  "paper_id": "paper_01",
  "responses": [
    {
      "qid": "Q1",
      "type": "mcq",
      "status": "answered",
      "cited_memory_ids": ["M-012"],
      "selected_option": "C",
      "remaining_options": null,
      "answer_text": "According to M-012, ...",
      "grounding_quote": "verbatim quote from M-012"
    },
    {
      "qid": "Q2",
      "type": "mcq",
      "status": "uncovered",
      "cited_memory_ids": [],
      "selected_option": null,
      "remaining_options": null,
      "answer_text": "[UNCOVERED]",
      "grounding_quote": ""
    }
  ]
}
```

---

## Part 2: Grader & Anti-Prior-Leak Auditor Protocol

Only **after** `student_answers_XX.json` is written, launch a separate **Grader & Auditor subagent** (you may batch 2–5 completed papers per Auditor subagent since grading is independent per paper, or run 1 per paper).

### Inputs to Grader & Auditor
1. `paper_XX_rubric.json`
2. `degraded_memory_XX.json` (so the Auditor can verify what the student actually had in memory!)
3. `atomic_outline.json` (ONLY to distinguish whether a missed question was `"not_in_outline"` vs. `"forgotten"`!)
4. `student_answers_XX.json`

### Auditing & Scoring Rules
For every question:
1. **Prior-Knowledge Leakage Audit (CRITICAL)**:
   - Compare every factual claim, formula, definition, or choice rationale in `student_answers_XX.json` against the **exact visible text** of `cited_memory_ids` inside `degraded_memory_XX.json`.
   - If the student wrote a correct formula, date, concept distinction, or option elimination that **is NOT present** in `degraded_memory_XX.json` (e.g., filled in a `[___]` fuzzy blank from LLM pretraining, or answered without a matching snippet):
     - **ZERO OUT** the score for that question / rubric point!
     - Record the deducted points in `prior_leak_deducted` and set `miss_reason: "prior_leak_blocked"`.
2. **Standard Rubric Grading**:
   - **MCQ / True-False**:
     - If `status == "uncovered"`: set `raw_score: 0`, `blind_guess_eligible: true`, `guess_choices: num_options` (the Python evaluator will roll fair random blind-guess credit, e.g., 1/4 for 4-option MCQ, 1/2 for True/False).
     - If `status == "fuzzy_partial"` with valid grounded `remaining_options`: verify the elimination was genuinely supported by visible fuzzy text; if valid and `correct_option` is in `remaining_options`, set `blind_guess_eligible: true` and `guess_choices: len(remaining_options)`.
     - If `status == "answered"` and grounded: full points if `selected_option == correct_option`, else `0`.
   - **Short Answer / Essay / Calculation**:
     - Grade each `rubric_point` strictly: award points only if the student's grounded answer covers that rubric criterion using visible memory text.
3. **Root-Cause Classification (`miss_reason`)** for any lost points:
   - `"none"` (full marks)
   - `"not_in_outline"` (concept was missing from `atomic_outline.json` altogether)
   - `"forgotten"` (present in `atomic_outline.json`, but sampled as `forgot` or unstudied in `degraded_memory_XX.json`)
   - `"fuzzy_detail_lost"` (present in `degraded_memory_XX.json` as `fuzzy`, lost points because masked details were needed)
   - `"misapplied"` (present as `clear` in memory, yet answered wrongly)
   - `"prior_leak_blocked"` (student cheated with external knowledge; points stripped by audit)
4. **Theoretical Ceiling Estimation (`outline_ceiling_points`)**:
   - Also record for each question how many points the **full, un-degraded `atomic_outline.json`** could theoretically earn if remembered 100% clearly. This lets `evaluator_stats.py` separate **outline coverage ceiling** from **human memory conversion rate**.

### `graded_XX.json` Schema
```json
{
  "paper_id": "paper_01",
  "total_possible": 100,
  "questions": [
    {
      "qid": "Q1",
      "type": "mcq",
      "topic_tag": "IS-LM fiscal crowding out",
      "max_points": 3,
      "audited_score": 3,
      "outline_ceiling_points": 3,
      "prior_leak_deducted": 0,
      "blind_guess_eligible": false,
      "guess_choices": 0,
      "miss_reason": "none",
      "cited_memory_ids": ["M-012"]
    },
    {
      "qid": "Q2",
      "type": "mcq",
      "topic_tag": "Liquidity trap conditions",
      "max_points": 3,
      "audited_score": 0,
      "outline_ceiling_points": 0,
      "prior_leak_deducted": 0,
      "blind_guess_eligible": true,
      "guess_choices": 4,
      "miss_reason": "not_in_outline",
      "cited_memory_ids": []
    }
  ]
}
```

---

## Part 3: Zero-Memory Anti-Leak Self-Check (Faithfulness Gate)

Inspired by *StuSim-Faithfulness*, run a **zero-outline blank baseline** once per course before trusting benchmark scores:

1. Generate an empty memory book (`memory_items: []`) via `memory_model.py --blank-only`.
2. Launch 1 fresh Student subagent using the **exact same prompt and model** you plan to use for the 10 benchmark papers, passing ONLY `degraded_memory_blank.json` and `paper_01_questions.json`.
3. Grade `student_answers_blank.json` with the Grader & Anti-Leak Auditor into `graded_blank.json`.
   - Because `memory_items` is empty, **every single non-`[UNCOVERED]` answer is by definition prior-knowledge leakage** and MUST receive `audited_score: 0` with `prior_leak_deducted` equal to the points it would have scored!
4. Run `evaluator_stats.py --check-blank graded_blank.json`:
   - **PASS**: `unblocked_non_guess_score_100 == 0.0`, subjective score `== 0.0`, objective score equals pure random blind-guess expectation (~25% for 4-option MCQ, ~50% for True/False).
   - **WARN**: `unblocked_non_guess_score_100 == 0.0` (Auditor caught all leaks), but `leak_attempt_rate > 10%` — tighten the Student prompt/isolation or switch to a weaker Student model.
   - **FAIL**: `unblocked_non_guess_score_100 > 0.0` — prior knowledge escaped auditing; abort and fix isolation before running outline benchmarks.

