# Exam Outline Optimizer (`exam-outline-optimizer`)

**English** | [中文](#中文)

An AI Agent Skill plus deterministic simulation engines for **evaluating,
comparing, and closed-loop optimizing university final-exam study outlines**.

It answers the classic finals-week question: **when the instructor gives no
exam scope, is an AI-generated study outline actually useful? Too long and you
cannot finish memorizing it; too short and it misses what is tested. Which
outline style scores highest within your limited study time?**

---

## Core Features

1. **Three lines of defence against AI prior knowledge (no cheating)**
   - **Examiner isolation**: the examiner agent reads only the raw course
     materials (slides / textbook / notes / past papers), never touches the
     study outline, and physically splits every paper into a questions-only
     file `paper_XX_questions.json` and a rubric file `paper_XX_rubric.json`.
   - **10 fully independent closed-book sittings**: each paper is taken by a
     brand-new isolated student subagent that receives only its degraded
     memory book plus the questions — no cross-paper memory, no answer key.
     Every answer must cite memory unit IDs `[M-xxx]`; anything unsupported
     must be marked `[UNCOVERED]`.
   - **Independent anti-leak auditor**: after each sitting, a separate grader
     audits the answers; any point earned with external knowledge outside the
     degraded memory book is zeroed out and counted in the prior-leak rate.
   - **Zero-outline blank baseline (inspired by *StuSim-Faithfulness*)**:
     before benchmarking, the student sits one paper with a completely empty
     memory book `degraded_memory_blank.json`, verifying the system really
     compresses the AI to "0 on subjective questions + pure random
     blind-guess expectation on objective ones (e.g. 25% / 50%)". Otherwise
     the benchmark scores are not trusted.

2. **Personalized learner profile + hour-scale short-window forgetting curve**
   ([memory_model.py](./scripts/memory_model.py))
   - Fits your memorization speed (minutes per 250 characters), next-day
     retention (inverted to calibrate single-pass memory stability), strengths
     and weaknesses across four knowledge types, confusion proneness, daily
     focus-cap fatigue, and late-night penalties.
   - **Three outline-size regimes**:
     - **Overloaded**: cannot finish even one pass; the tail is uncovered or
       only shallowly skimmed;
     - **Single-pass**: exactly one pass fits, so early material decays
       heavily before the exam;
     - **Multi-pass**: a concise outline frees time for pass 2/3 (faster with
       familiarity), switching to day-2+ review methods (`reread`,
       `active_recall`, `framework_compare`, `mnemonic_scan`) with overnight
       spacing consolidation bonuses.
   - Generates 10 independent **degraded memory books** (clearly retained /
     fuzzy-masked numbers, formulas and details / completely forgotten).
   - **Memorizability coefficient `m`** (per unit, 0.6–1.6, default 1.0):
     plain wording is easier to memorize than jargon at the same length, so
     study time uses `effective_chars = char_count / m` (easier → more
     covered per hour) and initial memory stability scales by `sqrt(m)`
     (forgotten slower, diminishing returns to avoid double counting).
     `--estimate-memorizability` estimates `m` from text features (sentence
     and clause length, word length, long-word/jargon density, proper-name
     and number density, bullet structure) centred on typical academic
     text = 1.0; an explicit `m` always wins. It is a heuristic — calibrate
     it per learner; the intended use is fairly comparing outlines written
     in different styles.

3. **80%–90% exam-day performance jitter + frozen benchmark leaderboard**
   ([evaluator_stats.py](./scripts/evaluator_stats.py))
   - Freezes 10 stylistically varied blind papers per course; every new
     outline style (dense prose vs. compact tables vs. mnemonic Q&A) retakes
     the same benchmark from scratch.
   - Applies an independent random performance multiplier
     $\epsilon \sim U(0.80, 0.90)$ per paper (customizable) and reports a
     single headline score, floor score, pass rate, and a persistent
     comparison leaderboard.
   - **Standing rule — re-run previous outlines under identical conditions**:
     whenever a new outline version is evaluated, all previous versions are
     re-run in the same batch (same papers, profile/schedule, seed/jitter,
     student/grader protocol and rubric) and compared only within that
     batch. Scores from earlier batches are never compared directly —
     grader strictness and batch effects shift results by several points.
     If a version cannot be re-run, the report must say why and flag the
     comparison as cross-batch.

4. **Closed-loop outline optimization (anti-overfitting)**
   - Diagnoses blind spots, bloat, and memory leaks on a separate set of
     5 calibration papers, prunes/patches/rewrites to match the student's
     memory strengths, orders content into ROI tiers, then verifies the
     result blind on the untouched 10 benchmark papers.

---

## Quick Install (as an Agent Skill)

Clone the repo into your agent's skills directory (the path differs by
platform), for example:

```bash
# Muse
git clone https://github.com/Edwin-Shao/exam-outline-optimizer.git ~/workspace/custom-skills/exam-outline-optimizer
# Gemini
git clone https://github.com/Edwin-Shao/exam-outline-optimizer.git ~/.gemini/config/skills/exam-outline-optimizer
# Project-local (.agents convention)
git clone https://github.com/Edwin-Shao/exam-outline-optimizer.git .agents/skills/exam-outline-optimizer
```

`SKILL.md` uses `<skill-dir>` for the install directory; substitute your
actual path when switching platforms.

Once installed, just ask your agent (e.g. "Use `exam-outline-optimizer` to
evaluate/compare this final-exam study outline PDF"). It first shows an
**onboarding checklist** to collect the outline, raw course materials, your
memorization speed, and available study time, then runs the full simulation.

---

## Repository Layout

```text
exam-outline-optimizer/
├── SKILL.md                             # Main workflow & strict isolation protocol
├── scripts/
│   ├── memory_model.py                  # Hour-scale forgetting curve, multi-day/multi-method
│   │                                    # scheduling, 10 degraded memory books (stdlib only)
│   └── evaluator_stats.py               # 80%-90% jitter, blind-guess credit, leaderboard (stdlib only)
├── references/
│   ├── onboarding_checklist.md          # Intake checklist, learner profile & schedule schemas
│   ├── examiner_guide.md                # Isolated exam generation & paper split rules
│   ├── student_auditor_protocol.md      # Closed-book student protocol + anti-leak audit rules
│   └── optimization_playbook.md         # Four-quadrant diagnosis, pruning/patching, ROI tiers
├── templates/
│   └── score_comparison_report.md       # Score card & comparison leaderboard template
├── examples/                            # Runnable sample profile / schedule / atomic outline
└── tests/
    └── test_engines.py                  # Engine regression tests (stdlib unittest, zero deps)
```

Verify your install with the examples first:

```bash
python3 scripts/memory_model.py --profile examples/profile.json \
  --schedule examples/schedule.json --outline examples/atomic_outline.json \
  --out-dir ./run_example/ --num-exams 10 --what-if
python3 -m unittest discover -s tests -v
```

---

## Running the Python Engines Standalone (zero third-party dependencies)

```bash
# 0. (Once per course, before benchmarking) zero-outline blank baseline
python3 scripts/memory_model.py --blank-only --out-dir ./blank_check/ --blank-paper-id paper_01
# (after the blank sitting + auditor produce graded_blank.json, verify it)
python3 scripts/evaluator_stats.py --check-blank ./blank_check/graded_blank.json

# 1. Simulate your memory trajectory and generate 10 degraded memory books
#    (add --what-if for study-time / review-method sensitivity)
python3 scripts/memory_model.py \
  --profile profile.json \
  --schedule schedule.json \
  --outline atomic_outline.json \
  --out-dir ./run_v1/ \
  --num-exams 10 \
  --what-if

# 2. Aggregate the 10 audited papers, apply 80%-90% exam-day jitter,
#    and update the comparison leaderboard
python3 scripts/evaluator_stats.py \
  --run-dir ./run_v1/ \
  --leaderboard ./leaderboard.json \
  --run-label "v1_table_compact.pdf" \
  --outline-style "table+bullets" \
  --jitter-min 0.80 \
  --jitter-max 0.90
```

Inputs are strictly validated with readable errors (no tracebacks): the
outline must be non-empty, unit `id`s must exist and be unique, and
knowledge-type/format values must be legal; graded files must contain exactly
10 papers by default (calibration runs can override with `--expected-papers`),
no question score may exceed its maximum, the jitter range must satisfy
`0 < min <= max <= 1`, and an empty blank paper no longer vacuously passes.
For non-100-point papers, loss breakdowns and weak-topic losses are
normalized to a 100-point scale.

---

## License

MIT

---

# 中文

[English](#exam-outline-optimizer-exam-outline-optimizer) | **中文**

一个用于**评测、横向对比与闭环优化大学期末复习提纲**的 AI Agent Skill 与确定性仿真引擎。

解决期末周最经典的痛点：**老师不给考试范围，用 AI 总结出的复习提纲到底有没有用？写太长背不完、写太短考不到，哪一种提纲写法在有限复习时间里拿分最高？**

---

## 核心特性

1. **三道防线禁用 AI 先验知识（严禁偷跑）**
   - **出题隔离**：出题教授 Agent 只读取原始课程资料（PPT / 教材 / 笔记 / 往年题），全程严禁接触复习提纲，并将每套试卷物理拆分为纯题目 `paper_XX_questions.json` 与答案采分点 `paper_XX_rubric.json`。
   - **10 套卷完全独立闭卷作答**：每套试卷启动全新隔离的考生 Subagent，只喂给它经过遗忘模型退化后的残缺记忆本 + 纯题目，绝不跨卷记忆、绝不看答案；每题强制引用记忆编号 `[M-xxx]`，无依据必须标记 `[UNCOVERED]`。
   - **独立防偷跑审计官**：作答完成后由独立阅卷审计官核对答案，凡是偷用了残缺记忆本之外的外部专业知识，直接零分拦截并统计先验泄露率。
   - **零提纲空跑防偷跑自检（Blank Baseline，借鉴 *StuSim-Faithfulness*）**：正式评测前给考生喂一份完全空白的记忆本 `degraded_memory_blank.json` 空跑 1 卷，验证系统是否真能把 AI 压到「主观题 0 分 + 客观题仅剩纯随机盲猜基准（如 25% / 50%）」，否则拒绝采信评测结果。

2. **个性化记忆画像 + 小时级期末短期遗忘曲线**（[memory_model.py](./scripts/memory_model.py)）
   - 适配个人背诵速度（如每 250 字耗时）、隔天遗忘率（精确反解校准 1 轮记忆稳定性）、4 类内容强弱项、易混淆度、每日专注上限疲劳曲线与熬夜折损。
   - **体量三态动力学**：
     - **提纲过长（`overloaded`）**：连一遍都背不完，尾部未覆盖或浅层扫过；
     - **提纲偏多（`single_pass`）**：只能背一遍，前期内容在考前大幅衰减；
     - **提纲精简（`multi_pass`）**：省下时间自动二刷/三刷（熟悉度加速），支持第二天切换不同回顾方法（`reread` 重读 / `active_recall` 遮住默写 / `framework_compare` 框架对比 / `mnemonic_scan` 考前口诀速过）并触发跨夜间隔巩固加成。
   - 为 10 场模拟考独立抽样生成 10 份**残缺记忆本**（清晰保留 / 模糊遮盖数字公式与细节 / 彻底遗忘移除）。
   - **好背系数 `m`**（每单元 0.6–1.6，默认 1.0）：同样字数，通俗话比术语堆砌好背，所以学习时间按 `有效字数 = char_count / m` 计算（越好背，每小时覆盖越多），初始记忆稳定性乘 `sqrt(m)`（忘得更慢，边际递减避免重复计数）。`--estimate-memorizability` 可按文本特征自动估计 `m`（句长/分句长、词长、长词与术语密度、专有名词与数字密度、条目结构），以典型学术文本为 1.0 中心；显式填写的 `m` 优先。它是启发式估计，应按具体学习者校准；主要用途是公平比较不同文风的提纲（通俗版 vs 术语版）。

3. **80%–90% 考场发挥随机波动 + 固定盲测卷公平对比榜**（[evaluator_stats.py](./scripts/evaluator_stats.py)）
   - 同一门课固化 10 套风格各异的盲测卷，每次换不同风格的提纲 PDF（如纯文字详版 vs 表格精简版 vs 口诀问答版）都在同一基准上从零重考。
   - 每次考试乘以独立随机发挥系数 $\epsilon \sim U(0.80, 0.90)$（可自定义区间），输出单一核心实战均分、保底分、及格率与历史横向对比排行榜。
   - **长期规则——新提纲必须同条件重算旧提纲**：每次输入新的提纲版本，都要把之前的全部版本在同一批次重新算一遍（同卷、同档案/计划、同种子/波动、同考生与评分口径），只在同一批次内对比。绝不拿新分数和旧批次分数直接比——评分者严厉程度和批次效应能让分数差出好几分，足以淹没提纲本身的真实差距。某版实在无法重算时，报告必须说明原因，并标注该对比为跨批次。

4. **闭环提纲优化模式（防过拟合）**
   - 在独立的 5 套诊断卷上定位盲区、冗余项与易忘点，按个人记忆强弱项剪枝/补漏/改写助记并按 ROI 三层排序，最后在从未见过的 10 套盲测卷上盲测验收。

---

## 快速安装（作为 Agent Skill 使用）

把仓库克隆到你的 Agent 的技能目录即可（不同平台路径不同），例如：

```bash
# Muse
git clone https://github.com/Edwin-Shao/exam-outline-optimizer.git ~/workspace/custom-skills/exam-outline-optimizer
# Gemini
git clone https://github.com/Edwin-Shao/exam-outline-optimizer.git ~/.gemini/config/skills/exam-outline-optimizer
# 项目局部（.agents 约定）
git clone https://github.com/Edwin-Shao/exam-outline-optimizer.git .agents/skills/exam-outline-optimizer
```

`SKILL.md` 里用 `<skill-dir>` 指代安装目录，换平台时替换成实际路径即可。

安装完成后，在对话中直接向 Agent 提出需求（例如：“用 `exam-outline-optimizer` 帮我评测/对比这份期末复习提纲 PDF”），Agent 会先弹出**开考前资料引导清单**收集提纲、原始资料、个人背书速度与复习时间，再自动执行完整仿真流程。

---

## 目录结构

```text
exam-outline-optimizer/
├── SKILL.md                             # Skill 主流程与严格隔离协议
├── scripts/
│   ├── memory_model.py                  # 小时级遗忘曲线、逐天多方法排期与 10 场记忆退化引擎（Python 3 标准库）
│   └── evaluator_stats.py               # 80%-90% 随机发挥波动、盲猜计分与多提纲排行榜汇总（Python 3 标准库）
├── references/
│   ├── onboarding_checklist.md          # 开场资料收集清单、个人画像与排期 JSON 规范
│   ├── examiner_guide.md                # 隔离出题与 10 套盲测卷拆分规范
│   ├── student_auditor_protocol.md      # 禁先验闭卷作答协议 + 防偷跑审计标准
│   └── optimization_playbook.md         # 四象限诊断、剪枝/补漏/助记改写与 ROI 分层手册
├── templates/
│   └── score_comparison_report.md       # 成绩卡与横向对比榜输出模板
├── examples/                            # 可直接运行的示例 profile / schedule / atomic_outline
└── tests/
    └── test_engines.py                  # 引擎回归测试（标准库 unittest，零依赖）
```

先拿示例验证安装：

```bash
python3 scripts/memory_model.py --profile examples/profile.json \
  --schedule examples/schedule.json --outline examples/atomic_outline.json \
  --out-dir ./run_example/ --num-exams 10 --what-if
python3 -m unittest discover -s tests -v
```

---

## 独立运行 Python 引擎（无需第三方依赖）

```bash
# 0. （每门课首次运行前）零提纲空跑防偷跑自检
python3 scripts/memory_model.py --blank-only --out-dir ./blank_check/ --blank-paper-id paper_01
# （考生空本答题 + 审计官输出 graded_blank.json 后执行校验）
python3 scripts/evaluator_stats.py --check-blank ./blank_check/graded_blank.json

# 1. 运行个人记忆轨迹仿真并生成 10 份残缺记忆本（可加 --what-if 查看时间与回顾方法敏感性）
python3 scripts/memory_model.py \
  --profile profile.json \
  --schedule schedule.json \
  --outline atomic_outline.json \
  --out-dir ./run_v1/ \
  --num-exams 10 \
  --what-if

# 2. 汇总 10 份已审计阅卷结果，叠加 80%-90% 考场随机波动并更新对比榜
python3 scripts/evaluator_stats.py \
  --run-dir ./run_v1/ \
  --leaderboard ./leaderboard.json \
  --run-label "v1_表格精简版.pdf" \
  --outline-style "table+bullets" \
  --jitter-min 0.80 \
  --jitter-max 0.90
```

输入会做严格校验并给出可读报错（不抛 traceback）：提纲不能为空、知识点 `id` 必须存在且唯一、题型/格式取值必须合法；阅卷文件默认必须正好 10 套（校准卷可用 `--expected-papers` 覆盖）、单题得分不得超过满分、jitter 区间必须满足 `0 < min <= max <= 1`，空的 blank 卷不会再误判 PASS。非 100 分制的试卷，失分拆解与薄弱主题也会统一归一化到百分制。

---

## License

MIT
