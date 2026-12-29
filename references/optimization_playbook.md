# Optimization Playbook (Optimize Mode)

Use this playbook ONLY when the user wants to **improve an outline** (not just benchmark/compare).

## Anti-Overfitting Rule (Mandatory)
- **Never diagnose or rewrite the outline using the 10 Frozen Blind Benchmark Papers!**
- Run diagnostic simulations on the **5 separate Calibration Papers** (`calib_01`..`calib_05`).
- Only after generating the new outline `O_next` do you evaluate `O_next` from scratch on the **10 Frozen Blind Benchmark Papers** (`paper_01`..`paper_10`) to prove true out-of-sample improvement.

---

## Step 1: Four-Quadrant Knowledge Diagnosis
Aggregate results across the 5 Calibration Papers + `memory_simulation.json`:

| Quadrant | Signature | Action |
| :--- | :--- | :--- |
| **Q1 — Gold Core** | Tested frequently AND remembered clearly | Keep intact; place in **Tier 1**. |
| **Q2 — High-Value Blind Spots** | Tested on $\ge 1$–2 calibration papers AND `miss_reason == "not_in_outline"` | **Patch** concisely from raw course materials into the outline. |
| **Q3 — High-Value Memory Leaks** | Tested frequently, present in outline, but lost via `forgotten` or `fuzzy_detail_lost` | **Rewrite** into a memory-friendly format matching the student's `profile.json` strengths (shorten wall-of-text, add comparison table, causal chain, Q&A cue, or mnemonic). |
| **Q4 — Low-ROI Bloat** | 0 hits across calibration papers AND high character/load weight (especially if the outline is overloaded or stuck in Single-Pass Regime!) | **Prune or collapse** into a 1-line skim note so freed study time pushes Q1–Q3 from 1 pass into 2–3 passes with Day 2 active review! |

---

## Step 2: Time-Budget Capacity Targeting
Inspect `memory_simulation.json`'s `regime` and `average_passes`:
- If `regime == "overloaded"` or `regime == "single_pass"`:
  - **Cutting bloat is the #1 highest-leverage move.** Target a total character load where Pass 1 takes **40%–65%** of total effective study time, freeing **35%–60%** for Pass 2/3 spaced review using `active_recall` or `framework_compare` on Day 2+!
- If `regime == "multi_pass"` and `average_retention > 0.85` while `outline_ceiling_score < 85`:
  - The student has spare memory budget! Invest it in patching Q2 blind spots from the raw course materials.

---

## Step 3: Personalized Format Rewriting
Adapt the rewritten format to `profile.json`:
- Weak at `concept` walls of text → convert to **3-bullet causal chains** (`条件 -> 机制 -> 结果`).
- High `confusion_proneness` → group similar theories/terms into **side-by-side comparison tables** (`table` format) highlighting exact differences.
- Weak at `fact_detail` (dates/lists/enums) → add **short mnemonics / acronym anchors** (`mnemonic` format) or drop ultra-low-probability trivia.
- Strong with Day 2 `active_recall` → format key short-answer targets as **Question -> Concise Scoring Points** (`qa_flashcard` format).

---

## Step 4: ROI Three-Tier Ordering
Order the final optimized outline strictly by expected **Score Gain per Study Minute**:
- **Tier 1 — 保底及格层 (Must Master)**: Highest-ROI core concepts & recurring short-answer/essay pillars. Must finish Pass 1 + Day 2 review.
- **Tier 2 — 冲优提分层 (High Score)**: Secondary mechanisms, formulas, and comparative analyses. Study after Tier 1 is solid.
- **Tier 3 — 眼熟混脸熟层 (Skim Only)**: Ultra-condensed 1-line cues/keywords for edge topics (only skim before exam to enable MCQ elimination).
