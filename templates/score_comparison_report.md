# 期末复习提纲实战仿真评测报告

## 1. 核心成绩卡：`{{run_label}}`

- **最终实战均分（10 卷独立闭卷 × 考场发挥 {{jitter_range}} 随机）**：**`{{mean_final_score}} / 100`**
- **保底分（10 卷最低）**：`{{min_final_score}}` ｜ **最高分**：`{{max_final_score}}` ｜ **标准差**：`{{std_final_score}}`
- **及格率（≥60 分）**：`{{pass_rate}}` ｜ **优良率（≥80 分）**：`{{good_rate}}`

### 分数拆解与可信度审计
- **提纲理论覆盖上限**：`{{mean_ceiling_score}} / 100`（假设 100% 清晰记住且无考场发挥折损）
- **考前平均记忆保留率**：`{{avg_retention_pct}}`（清晰 `{{avg_clear_pct}}` / 模糊 `{{avg_fuzzy_pct}}` / 遗忘或未学 `{{avg_forgot_pct}}`）
- **模拟学习状态**：`{{regime_label}}`（平均复习轮次：`{{avg_passes}}` 轮；已学覆盖条目：`{{studied_ratio}}`）
- **考场发挥系数均值**：`{{mean_jitter}}`
- **防先验泄露审计**：拦截偷跑扣分 `{{total_prior_leak_deducted}}` 分（泄露率 `{{prior_leak_rate}}`，{{audit_verdict}}）
- **零提纲空跑防偷跑自检（Blank Baseline）**：`{{blank_check_verdict}}`（未拦截偷跑分 `{{blank_unblocked_score}}` / 纯随机盲猜理论基准 `{{blank_guess_expected}}`）

---

## 2. 同课程不同方式提纲横向对比榜

> 对比基准：同一课程固化 10 套盲测卷 · 同一人背书画像 · 同一复习时间表

{{leaderboard_markdown_table}}

---

## 3. 逐天复习与遗忘轨迹（本次提纲适配情况）

{{daily_schedule_summary}}

---

## 4. 失分根因拆解

- **提纲漏写（盲区）**：平均每卷丢 `{{loss_not_in_outline}}` 分
- **写了但背不完 / 彻底遗忘**：平均每卷丢 `{{loss_forgotten}}` 分
- **记得模糊（细节/公式残缺）**：平均每卷丢 `{{loss_fuzzy}}` 分
- **考场发挥随机折损（{{jitter_range}}）**：平均每卷折损 `{{loss_jitter}}` 分

### 高频失分点 Top 5（建议优先补漏或改写助记）
{{top_missed_topics}}

### 提纲瘦身建议（低频高负荷项 / 过载提示）
{{pruning_suggestions}}
