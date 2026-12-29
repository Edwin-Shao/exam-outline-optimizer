# Exam Outline Optimizer (`exam-outline-optimizer`)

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

3. **80%–90% 考场发挥随机波动 + 固定盲测卷公平对比榜**（[evaluator_stats.py](./scripts/evaluator_stats.py)）
   - 同一门课固化 10 套风格各异的盲测卷，每次换不同风格的提纲 PDF（如纯文字详版 vs 表格精简版 vs 口诀问答版）都在同一基准上从零重考。
   - 每次考试乘以独立随机发挥系数 $\epsilon \sim U(0.80, 0.90)$（可自定义区间），输出单一核心实战均分、保底分、及格率与历史横向对比排行榜。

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
