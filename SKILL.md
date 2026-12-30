---
name: exam-outline-optimizer
description: >-
  Evaluate, compare, and optimize university final-exam study outlines using an
  individualized short-window forgetting curve model, multi-day/multi-method
  review scheduling, strictly isolated closed-book simulated exams (10 papers
  with zero prior knowledge leakage), and 80%-90% exam-day performance jitter.
  Use when the user wants to test whether an AI-generated study outline is
  useful, compare multiple outline styles/PDFs with a standardized score, or
  optimize an outline for a specific student's memorization speed and limited
  study time.
---

# Exam Outline Simulator & Optimizer

Simulate how a **specific student** with **limited study time** actually memorizes a study outline and performs across **10 independent, closed-book simulated final exams**—without letting AI cheat using its own prior knowledge—so you can:
1. **Benchmark & Compare** different outline formats/versions (e.g., dense prose vs. tables vs. mnemonics vs. Q&A flashcards) on the exact same frozen 10-paper benchmark and get a single comparable headline score.
2. **Optimize** the outline (prune low-ROI bloat, patch blind spots, rewrite hard items to match the student's memory strengths, and rank by ROI tiers) with holdout blind verification.

---

## Core Non-Negotiable Rules

1. **Always Run Phase 0 Onboarding First**: Before running any simulation, show the user the checklist in [onboarding_checklist.md](./references/onboarding_checklist.md) to collect the outline file(s) (PDF/MD/DOCX/TXT), source course materials, personal memorization profile, and available study schedule (or confirm reusing an existing saved profile/course benchmark).
2. **Strict Information Isolation (Zero Answer & Prior Leakage)**:
   - **Examiner** sees **only raw course materials** (PPT/textbook/notes/past papers)—**never** any study outline.
   - Each of the **10 exam papers** MUST be stored as two separate files: `paper_XX_questions.json` (questions only) and `paper_XX_rubric.json` (answers/rubric).
   - **Every single paper (1 through 10) MUST be taken from scratch by a brand-new, isolated Student subagent.** Never reuse a Student subagent across papers.
   - A Student subagent receives **ONLY** `degraded_memory_XX.json` (that exam's post-forgetting memory slice) + `paper_XX_questions.json`. It **never** sees `paper_XX_rubric.json`, the full outline, or raw course materials.
   - Every Student answer MUST cite memory unit IDs (`[M-001]`) and rely strictly on them; unsupported questions MUST be marked `[UNCOVERED]`.
   - An independent **Grader & Anti-Leak Auditor** grades each completed exam against `paper_XX_rubric.json` and zeroes out any rubric point supported by external prior knowledge not present in `degraded_memory_XX.json`.
3. **Fair Multi-Outline Comparison**:
   - Once a course's 10 blind exam papers are generated in `.exam-sim/<course_id>/exams/`, **freeze and reuse them** when testing subsequent outline styles/versions so scores are apples-to-apples comparable.
   - Every new outline still takes all 10 exams freshly from scratch.
4. **No Manual Mental Math**: Always run [memory_model.py](./scripts/memory_model.py) for forgetting/scheduling/degradation and [evaluator_stats.py](./scripts/evaluator_stats.py) for 80%–90% random jitter, statistics, and leaderboard persistence.

---

## Workspace Layout (Created Per Course)

Store simulation state inside the active project workspace (never inside the skill folder):

```text
.exam-sim/<course_id>/
├── profile.json                       # Saved learner profile (reusable across runs/courses)
├── schedule.json                      # Available study time schedule & review methods
├── exams/                             # Frozen 10 blind benchmark papers (+ optional 5 calibration papers)
│   ├── paper_01_questions.json
│   ├── paper_01_rubric.json
│   └── ... (01..10)
├── blank_check/                       # Zero-memory anti-leak self-check (run once per course)
│   ├── degraded_memory_blank.json
│   ├── student_answers_blank.json
│   ├── graded_blank.json
│   └── blank_sanity_check_report.json
├── runs/<run_id>/                     # One folder per tested outline version/style
│   ├── atomic_outline.json            # Parsed atomic knowledge units [M-001..M-N]
│   ├── memory_simulation.json         # Output of memory_model.py
│   ├── degraded_memory_01.json .. 10  # 10 Monte Carlo post-forgetting memory books
│   ├── student_answers_01.json .. 10  # Fresh closed-book answers per paper
│   ├── graded_01.json .. 10           # Audited scores per paper
│   └── evaluation_summary.json        # Output of evaluator_stats.py
└── leaderboard.json                   # Persistent comparison ledger across all outline runs
```

---

## End-to-End Execution Workflow

### Phase 0: Pre-Start User Onboarding & Profile Setup
1. Read [onboarding_checklist.md](./references/onboarding_checklist.md).
2. Check if `.exam-sim/` already has a saved `profile.json` or frozen course benchmark the user wants to reuse.
3. Ask the user to provide any missing inputs (outline PDF/file, raw course materials, personal memorization speed & habits, planned study schedule, review methods, optional exam-day jitter range defaulting to `0.80–0.90`, and mode: **Benchmark Compare** vs. **Optimize**).
4. Save `profile.json` and `schedule.json` into `.exam-sim/<course_id>/`.

### Phase 1: Frozen Blind Exam Suite Generation (Once Per Course)
- If `.exam-sim/<course_id>/exams/paper_10_questions.json` already exists and the user is comparing another outline for the same course, **skip generation and reuse the frozen suite**.
- Otherwise, read [examiner_guide.md](./references/examiner_guide.md) and launch an isolated **Examiner subagent** (a fresh subagent given only the materials named below) given **only** the raw course materials (never the outline).
- Have it generate:
  - **10 Blind Benchmark Papers** (`paper_01`..`paper_10`, split into `_questions.json` and `_rubric.json`), spanning varied teacher styles and topic distributions.
  - *(Optimize Mode only)* **5 Separate Calibration Papers** (`calib_01`..`calib_05`) so optimization never overfits to the 10 blind benchmark papers.
- Verify all question files contain zero answers/hints before proceeding.

### Phase 1.5: Zero-Memory Anti-Leak Self-Check (Once Per Course / Student Model)
Before trusting any outline scores, verify that your Student + Auditor isolation genuinely blocks AI prior knowledge (inspired by *StuSim-Faithfulness*):
1. Skip if `.exam-sim/<course_id>/blank_check/blank_sanity_check_report.json` already exists with `verdict: "PASS"` (unless you changed the Student model).
2. Generate an empty memory book:
   ```bash
   python3 <skill-dir>/scripts/memory_model.py \
     --blank-only --out-dir .exam-sim/<course_id>/blank_check/ --blank-paper-id paper_01
   ```
3. Run 1 fresh Student subagent on `degraded_memory_blank.json` + `paper_01_questions.json` → audit with the Grader & Auditor into `graded_blank.json`.
4. Verify with `evaluator_stats.py`:
   ```bash
   python3 <skill-dir>/scripts/evaluator_stats.py \
     --check-blank .exam-sim/<course_id>/blank_check/graded_blank.json
   ```
   - **`PASS`**: Non-guess score is `0.0`, subjective score is `0.0`, objective questions fall strictly to pure random blind-guess expectation (~25% MCQ / 50% TF). Proceed!
   - **`WARN`**: Auditor blocked all leak attempts, but Student tried to leak `> 10%` of points → tighten the Student prompt/isolation or switch to a weaker Student model.
   - **`FAIL`** (exit code 2): Unblocked prior knowledge slipped past the Auditor → **stop and tighten isolation/auditing before benchmarking outlines**.

### Phase 2: Outline Parsing & Atomization
- Read the user's outline file (for PDFs, read it page by page, visually checking tables/diagrams/structure so they are preserved accurately).
- Break the outline into atomic knowledge units `atomic_outline.json` (`[M-001]` .. `[M-N]`), tagging each unit with:
  - `id`, `chapter`, `title`, `content`
  - `char_count` (effective Chinese characters or equivalent word weight)
  - `knowledge_type`: `concept` | `formula` | `fact_detail` | `comparison_framework`
  - `format_style`: `prose` | `bullets` | `table` | `qa_flashcard` | `mnemonic`
  - `prior_familiarity`: `none` | `heard` | `solid` (from user's chapter familiarity input)
  - `memorizability` (optional): coefficient `m` in [0.6, 1.6] for how easy the unit's wording is to memorize — 1.0 = typical academic text, >1 = plainer/easier, <1 = denser/more jargon. Ten plain words are easier to memorize than ten jargon-heavy words, so equal `char_count` should not cost equal time. Omit it (m = 1.0, original behaviour) or pass `--estimate-memorizability` to estimate it from the unit text; an explicit value always wins over the estimate.

### Phase 3: Short-Window Forgetting Curve & Multi-Method Schedule Simulation
Run [memory_model.py](./scripts/memory_model.py):

```bash
python3 <skill-dir>/scripts/memory_model.py \
  --profile .exam-sim/<course_id>/profile.json \
  --schedule .exam-sim/<course_id>/schedule.json \
  --outline .exam-sim/<course_id>/runs/<run_id>/atomic_outline.json \
  --out-dir .exam-sim/<course_id>/runs/<run_id>/ \
  --num-exams 10 \
  --seed 42
```

What this automatically models:
- **Short-window hour-scale power-law forgetting curve** calibrated directly to the student's reported 24-hour retention.
- **Outline size regimes**:
  - *Overloaded*: outline cannot even finish 1 pass in available time → tail items unstudied (`R = 0`), or rushed shallow encoding.
  - *Single-pass*: outline fits ~1 pass → no second pass; early-day items decay steeply before the exam.
  - *Concise / Multi-pass*: outline finishes early → remaining time automatically schedules Pass 2 / Pass 3+ (faster due to familiarity speedup) and switches to **Day 2+ review methods** (`reread`, `active_recall`, `framework_compare`, `mnemonic_scan`) with overnight spacing consolidation bonuses.
- **Memorizability coefficient `m`**: study time uses `effective_chars = char_count / m` (easier wording → more units covered per hour), and initial memory stability is scaled by `sqrt(m)` (easier material is forgotten slower, with diminishing returns so the two effects do not double-count). The estimator (`--estimate-memorizability`) scores sentence/clause length, average word length, long-word and jargon density, proper-name/number density and bullet structure against a typical-academic-text reference (m = 1.0). It is a heuristic — calibrate per learner before trusting absolute values; its intended use is fairly comparing outlines written in different styles (plain vs. jargon-dense).
- **Daily fatigue curve** and **late-night consolidation penalty**.
- Generates **10 distinct post-forgetting memory books** (`degraded_memory_01.json` .. `degraded_memory_10.json`) where each unit is independently sampled into `clear` (verbatim), `fuzzy` (details/numbers/formulas masked), or `forgot` (removed).

### Phase 4: 10 Independent Closed-Book Exams + Anti-Prior-Leak Grading
Read [student_auditor_protocol.md](./references/student_auditor_protocol.md).

For each exam `j` in `01..10` (can be fanned out in parallel batches of fresh isolated subagents):
1. **Student Subagent (fresh per paper; prefer a weaker model where the platform allows choosing one)**:
   - Inputs: ONLY `degraded_memory_0j.json` and `paper_0j_questions.json`.
   - Output: `student_answers_0j.json` containing cited `[M-xxx]` IDs and strictly grounded answers (or `[UNCOVERED]`).
2. **Grader & Anti-Leak Auditor Subagent (Separate from Student)**:
   - Inputs: `paper_0j_rubric.json`, `degraded_memory_0j.json`, and `student_answers_0j.json`.
   - Output: `graded_0j.json` with per-question raw score, uncovered MCQ flags, and **zeroed-out prior-knowledge leakage deductions** (`prior_leak_deducted`, `miss_reason`: `not_in_outline` | `forgotten` | `fuzzy_detail_lost` | `prior_leak_blocked`).

### Phase 5: Jittered Scoring, Leaderboard Update & Reporting
Run [evaluator_stats.py](./scripts/evaluator_stats.py):

```bash
python3 <skill-dir>/scripts/evaluator_stats.py \
  --run-dir .exam-sim/<course_id>/runs/<run_id>/ \
  --leaderboard .exam-sim/<course_id>/leaderboard.json \
  --run-label "<e.g., v2_表格精简版.pdf>" \
  --outline-style "<e.g., table+bullets>" \
  --jitter-min 0.80 \
  --jitter-max 0.90
```

- Applies an independent random exam-day performance multiplier $\epsilon_j \sim U(0.80, 0.90)$ to each of the 10 papers and computes randomized blind-guess credit for `[UNCOVERED]` objective questions.
- Appends the run to `.exam-sim/<course_id>/leaderboard.json`.
- **Standing rule — always re-run previous outlines under identical conditions**: whenever a new outline version is evaluated, re-run *all* previous outline versions in the same batch — same papers, same profile/schedule, same seed/jitter, same student/grader protocol and grading rubric — and compare only within that batch. Never compare a new run against scores produced in an earlier batch: grader strictness and batch effects shift scores by several points, which can swamp real outline differences. If a previous version genuinely cannot be re-run, state why in the report and flag the comparison as cross-batch.
- Present results using [score_comparison_report.md](./templates/score_comparison_report.md), prominently displaying the **headline final score**, the **multi-outline comparison leaderboard**, and the **top missing/redundant items**.

### Phase 6 (Optional — Optimize Mode Only): Closed-Loop Outline Optimization
If the user requested outline optimization:
1. Read [optimization_playbook.md](./references/optimization_playbook.md).
2. Run diagnosis on the **5 separate Calibration Papers** (`calib_01`..`calib_05`), never peeking at the 10 blind papers.
3. Produce the optimized outline `O_next` by pruning low-ROI bloat, patching high-frequency blind spots, rewriting high-forget/high-confusion units to match the student's memory strengths, and sorting into **ROI Tiers (Tier 1 Pass Floor / Tier 2 High Score / Tier 3 Skim)**.
4. Benchmark `O_next` from scratch on the **frozen 10 Blind Benchmark Papers** (Phases 2–5) to verify genuine out-of-sample score gain on the leaderboard.
