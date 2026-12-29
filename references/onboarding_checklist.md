# Phase 0: Pre-Start Onboarding Checklist & Learner Profile Schema

Every time this skill starts, greet the user briefly and present the checklist below so they know exactly what to provide. If a saved `profile.json` or frozen course exam suite already exists in `.exam-sim/<course_id>/`, explicitly tell the user they can **reuse it directly** and only send the new outline file.

---

## Standard Pre-Start Prompt (Show to User)

> 在开始模拟考试打分前，请先提供以下资料（如果是**同一门课换新提纲对比**，已有档案和 10 套盲测卷可直接复用，只需把**新提纲 PDF**发给我并注明版本标签即可）：
>
> **【必填项】**
> 1. **待测提纲文件**：PDF / Markdown / Word / 纯文本（建议起个标签区分不同方式，如 `v1_详尽文字版`、`v2_表格精简版`、`v3_口诀问答版`）。
> 2. **课程原始资料（用于隔离出题，防自嗨）**：老师 PPT / 教材 PDF / 课堂笔记 / 往年真题（若没有电子资料，请至少提供**课程名 + 教材版本/章节目录**）。
> 3. **个人背书情况（首次填写后自动保存复用）**：
>    - **背书速度**：背 1 页约 250 字的密集要点到合书复述 80%，大概需要几分钟？（默认 15 分钟）
>    - **隔天遗忘情况**：只背一遍的话，第二天大概还能记得几成？（如 30% / 45% / 60%，默认 42%）
>    - **记忆强弱项**：对「概念论述 / 公式推导 / 零散数字时间 / 表格框架对比」哪类最轻松、哪类最吃力？
>    - **易混程度 & 专注上限**：背多了容不容易概念串台？每天最多能高效背书几小时？（默认 3.5 小时）
> 4. **计划可复习的时间 & 复习方法**：
>    - 距离考试还有几天？每天能分给这门课多少小时？（支持直接写排期，例如 `Day1: 2h, Day2: 1.5h, Day3(考前): 3h`）
>    - 如果提纲比较精简、有余力重复背，**第二天/二刷时习惯用什么回顾方法**？（如：通读重看 / 遮住默写自测 / 框架串讲对比 / 考前口诀速过；可按天指定不同方法，也可让系统自动匹配最佳回顾法）
>
> **【可选项（不填按默认处理）】**
> 5. **已有基础**：哪些章节平时已经听懂了、哪些几乎零基础？
> 6. **考场发挥波动区间**：默认每次考试乘以 `80%–90%` 随机系数（可按心态调整）。
> 7. **题型分值结构**：如“单选 30 + 判断 10 + 简答 30 + 论述/计算 30”。
> 8. **本次目的**：仅打分并加入多提纲对比榜（默认） / 同时诊断并生成优化版提纲。

---

## `profile.json` Schema

```json
{
  "student_name": "default",
  "minutes_per_250_chars": 15.0,
  "next_day_retention_single_pass": 0.42,
  "daily_focus_cap_hours": 3.5,
  "confusion_proneness": 0.20,
  "type_difficulty_multipliers": {
    "concept": 1.0,
    "formula": 1.25,
    "fact_detail": 1.35,
    "comparison_framework": 0.85
  },
  "format_preference_multipliers": {
    "prose": 1.20,
    "bullets": 1.00,
    "table": 0.85,
    "qa_flashcard": 0.92,
    "mnemonic": 0.78
  },
  "exam_jitter_range": [0.80, 0.90],
  "chapter_familiarity": {}
}
```

### Parameter Mapping Guide (Plain Chinese -> JSON)
- **背书速度 (`minutes_per_250_chars`)**：
  - 速记型：`10` 分钟 / 250 字
  - 常规型：`15` 分钟 / 250 字（默认）
  - 细嚼慢咽型：`22` 分钟 / 250 字
- **只背一遍隔天剩多少 (`next_day_retention_single_pass`)**：
  - 忘得很快：`0.30`
  - 正常水平：`0.42`（默认）
  - 记忆力较强：`0.58`
- **易混淆度 (`confusion_proneness`)**：
  - 不易混淆：`0.12`
  - 一般：`0.20`（默认）
  - 容易张冠李戴：`0.32`
- **章节熟悉度 (`chapter_familiarity`)**：
  - `"第1章": "solid"`（平时听懂了，负荷 ×0.45）
  - `"第2章": "heard"`（听过有印象，负荷 ×0.75）
  - 未列出或 `"none"`（零基础，负荷 ×1.00）

---

## `schedule.json` Schema (Multi-Day & Multi-Method Review)

```json
{
  "exam_datetime_note": "3 days from now, morning exam",
  "sessions": [
    {
      "day": 1,
      "hours": 2.0,
      "hours_before_exam_at_end": 48.0,
      "primary_method": "first_pass_study",
      "review_method": "reread",
      "late_night": false
    },
    {
      "day": 2,
      "hours": 2.0,
      "hours_before_exam_at_end": 24.0,
      "primary_method": "first_pass_study",
      "review_method": "active_recall",
      "late_night": false
    },
    {
      "day": 3,
      "hours": 2.5,
      "hours_before_exam_at_end": 2.0,
      "primary_method": "first_pass_study",
      "review_method": "mnemonic_scan",
      "late_night": false
    }
  ],
  "overload_behavior": "truncate_tail"
}
```

### Supported Review Methods (Day 2+ / Repeat Passes)
- `reread`（重读/通读复习）：速度快（耗时系数 `0.50`），稳定性提升中等（`1.65x`）。
- `active_recall`（遮住默写 / 问答自测）：稍耗脑（耗时系数 `0.70`），跨夜稳定性提升最强（`2.70x`）。
- `framework_compare`（框架串讲 / 表格对比 / 费曼复述）：耗时适中（`0.60`），强稳定性提升（`2.35x`）且显著降低相似概念混淆率。
- `mnemonic_scan`（口诀 / 关键词考前速过）：极快（耗时系数 `0.28`），稳定性提升 `1.45x`，极适合考前最后一轮快速刷新短期记忆。
- `auto`（系统自动选择）：根据剩余时间与提纲格式，自动在 Day 2 优先安排 `active_recall` / `framework_compare`，考前最后时段安排 `mnemonic_scan`。

### Overload Behavior (When Outline Exceeds Available Time for 1 Pass)
- `truncate_tail`（默认，真实背不完）：按提纲顺序认真背，时间耗尽后尾部知识点未学（`R = 0`）。
- `rush_skim`（走马观花硬扫一遍）：压缩每条停留时间强行过完一遍，但编码质量大幅折损（初始稳定性 $S_1$ 显著下降）。
