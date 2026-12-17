# Google coding-plan evidence — 2026-12-17

The unit in [google.csv](../../data/quotas/google.csv) is the paid **personal subscription × quota pool × model**. Fees are US monthly list prices, counted once per plan. A blank is unknown or inapplicable. Dates describe measurement windows (e.g. 2026-12-01/05 covers Dec 1–5) or observation of a rule. The USD numbers inferred from meters are local exchange rates, not payments or fungible credits.

## What can be compared

[Google's Antigravity plans](https://antigravity.google/docs/plans/) and [model matrix](https://antigravity.google/docs/models/) control eligibility. [Google One](https://one.google.com/about/google-ai-plans/), [Google I/O](https://blog.google/products-and-platforms/products/google-one/google-ai-subscriptions/) and [Wokey's US prices](https://wokey.ai/antigravity-limits) identify the tiers. Free and Plus ($4.99) have weekly Hydrogen access on the [same quota tier](https://discuss.ai.google.dev/t/google-ai-plus-entire-weekly-antigravity-quota-exhausted-in-just-25-minutes/208923). A report of depletion after 25 minutes supplies neither token counts nor a transferable exchange rate. Paid Pro and Ultra refresh every five hours subject to a weekly cap. Standard Pro trials differ from paid Pro. Consumer subscriptions [moved from Gemini CLI to Antigravity](https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals) on June 18; historical Gemini CLI request limits describe another service.

| Personal plan | Fee | Neon or Hydrogen, week / 5 h | Carbon, week / 5 h | Basis |
|---|---:|---:|---:|---|
| Pro | $19.99 | $121 / $30 | $40 / $10 | Dec 1–5 fitted median |
| Ultra 5× | $99.99 | $600 / $150 | $200 / $50 | Nov 19 single-account meter; December transfer conditional |
| Ultra 20× | $199.99 | $2,190 / $600 | $730 / $200 | Dec 1–5 fitted median |

These are **alternatives within one Gemini pool**. For attempt cost `c_i` on model/effort i and weekly/short-window exchange rates `B_i,H_i`, a feasible schedule consumes `sum(n_i c_i/B_i) <= 1` weekly and `sum(n_i,w c_i/H_i) <= 1` per active window w. One all-Neon Pro session gets about 25% of the weekly model budget; three well-spaced full sessions reach $90, not $121. For attempts evenly distributed across W fully usable windows, take the minimum of weekly and W-window capacities of the **mixture**. Charge all calls in an attempt, including failed attempts, thinking, tools, review and background work, at comparable prices. Where benchmark access omits agent overhead, apply a separately labeled conversion factor or directly measure pool share per task. Never treat a successful task's cost as a generic attempt's mean.

### Why model and effort matter differently

* [Standard text API rates](https://aistudio.google.com/docs/pricing) in USD per million fresh input / cached reads / generated tokens including thinking are Hydrogen 1.50 / 0.075 / 7.50, Neon 3 / 0.15 / 15, Carbon 4 / 0.20 / 20. Use the same price epoch for cost and quota. A shared input/output mix that costs $1 on Hydrogen costs $2 on Neon and $2.67 on Carbon. Carbon spends about three times the quota per **API dollar**; its per-token charge is then about eight times Hydrogen's. The token comparison holds the token mix fixed, unlike task comparisons.
* [Matched Pro runs, Dec 3 + forum reply Dec 9](https://discuss.ai.google.dev/t/google-ai-pro-quota-i-reproduced-1-20-per-weekly-percentage-point-on-neon-high-but-measured-0-40-on-carbon-is-this-expected/209009): identical six prompts spent $1.2059 on Neon High and $1.2540 on Carbon Low, but burned 4.02% versus 11.55–12.54% of a 5 h allowance. This implies $30.00 versus $10.00–10.86 per window. Carbon High separately implies $10.00–10.56. The forum response confirms model weighting, not a contractual multiplier. A [Nov 27–30 retest](https://discuss.ai.google.dev/t/antigravity-cli-custom-agents-agent-use-4x-the-gemini-quota-of-the-default-agent-reproduced-on-1-5-18/206231) reports ~$120/week on Neon after an earlier custom-agent surcharge was reversed. [Dec 5 raw probes](https://www.dreamfree.space/articles/quota_tests/google-ai/) independently support the relative weights and show asynchronous meter movements.
* [Wokey's Dec 1–5 gateway study](https://wokey.ai/antigravity-limits) fitted model weights and account-specific budgets with a steady off-gateway use term. In its Pro 5 h regression, model weights raised reported R² from 0.77 to 0.92. Pro: 23 accounts, 7 owners, 1.17B tokens. Ultra 20×: 33 weekly accounts, 4 owners, 11.2B tokens; 38 short-window accounts. Weekly middle halves are $112–127 and $1,990–2,430 (Carbon $37–42 and $663–810). These describe fitted accounts, not independent samples of users, confidence intervals, or reliable quantiles for one person's future weeks. Wokey sells inference. Its standalone Hydrogen fit on Pro (~$109/week, $26–29/5 h) motivates sensitivity below the pooled class. The $2,400/week implied by 20 × $120 is plausible within the reported dispersion, not the observed median.
* [Subvalue's Ultra 5× call-level study](https://www.subvalue.app/plans/google-ai-ultra-5x/) supplies a separate tier. Carbon was priced at $2 / $0.10 / $10 on Nov 19; carrying its historical $200/week into December assumes its **relative charge per API dollar** stayed at 3× as the price doubled. The December Pro and Ultra 20× comparisons support this scenario, not a December measurement on Ultra 5×. At unchanged token debits, repricing alone would imply $400/week at December prices. Do not mix November costs and December rates. [Pro on Nov 19](https://www.subvalue.app/plans/google-ai-pro/) measured $105/week on Neon, so even the week-to-window ratio changed.

### Raw quota check: low versus high

We downloaded the [Pro](https://www.subvalue.app/data/google-ai-pro-quota-2026-11-19.csv) and [Ultra 5×](https://www.subvalue.app/data/google-ai-ultra-5x-quota-2026-11-19.csv) public logs and recomputed per-call USD / change in remaining fraction from the raw meter columns. Antigravity CLI 1.5.12, Nov 19, 2026. SHA-256 respectively `89e166453e7dc7140b2e788b91258d620ea3d6033bd4440f4f21c13b9604a3ca` and `afb6f77ffd26ea340d6507ec62ff2d173e35667f962cc95aa1700a182157a61a`. Medians in the **then-current** price basis:

| Plan/model | Low weekly USD (calls) | High weekly USD (calls) | 5 h USD, pooled efforts |
|---|---:|---:|---:|
| Pro Neon | 105.002 (8) | 105.001 (11) | 30.000 |
| Pro Hydrogen | 105.001 (8) | 105.004 (11) | 30.001 |
| Ultra 5× Neon | 599.949 (10) | 599.980 (11) | 150.002 |
| Ultra 5× Hydrogen | 600.235 (8) | 599.984 (11) | 150.016 |
| Ultra 5× Carbon | 200.018 (10) | 200.006 (11) | 50.000 |

Reproduce on each file with this DuckDB query (replace the file name). This uses positive observed deltas, not the precomputed budget column or a model of successful tasks. It keeps concurrent-usage outliers; three Pro calls had suspected outside usage.

```sql
SELECT model, thinkingLevel, count(*) AS calls,
       median(apiUsd / (weekLeftBefore - weekLeftAfter)) AS weekly,
       median(apiUsd / (fiveHourLeftBefore - fiveHourLeftAfter)) AS short_window
FROM read_csv_auto('google-ai-pro-quota-2026-11-19.csv')
WHERE model IN ('gemini-4-neon', 'gemini-4-hydrogen', 'gemini-4-carbon')
  AND apiUsd > 0 AND weekLeftBefore > weekLeftAfter
  AND fiveHourLeftBefore > fiveHourLeftAfter
GROUP BY GROUPING SETS ((model, thinkingLevel), (model));
```

In these two accounts, extrapolated weekly medians for Low and High differ by less than 0.05% within model. The observed exchange rate is stable enough to test a common model-specific budget across these efforts, with effort-specific cost and success. This is not a matched comparison of task cost or quality. Neon and Hydrogen support Low, Medium, High, Extra (xhigh); Carbon has Low, Medium, High. [Antigravity Orchestrator](https://antigravity.google/docs/models/) can use a high-effort planner and lower-effort executor within the same task. That is a sequential policy requiring joint outcomes and cumulative cost, distinct from assigning different tasks randomly.

## Separate resources on the same subscription

* **Claude inside Antigravity** (`agy-partner`): Opus 5.5 and Sonnet 5.5 share this second pool. Subvalue's Nov 19 paired-call estimates are $5/week ($2.50/5 h) on Pro and $25 ($12.50) on Ultra 5×. Single-call token reports omit cache writes. Wokey observed $24–26/week on one Ultra 5× account Dec 5. A [separate paid Pro session](https://www.reddit.com/r/AntigravityGoogle/comments/1yigwx3/i_bought_google_ai_pro_and_burned_a_5hour_window/) used $2.29 for 50% of a week. This is distinct from purchasing Claude Code.
* **Gemini inside eligible third-party apps** (`outside-apps`): [Google's pilot](https://aistudio.google.com/docs/google-ai-plan-in-other-apps) runs through Jan 9, 2027 for eligible personal Ultra subscribers. One **monthly** allowance across OpenCode, Amp, fx, Hermes Agent, omp, OpenClaw and Pi, independent of Antigravity and of OpenCode Go. [SemiAnalysis, Dec 11](https://x.com/SemiAnalysis_/status/2131419553854865842), accessed via [BAAI's transcription](https://hub.baai.ac.cn/view/60586), reports exhaustion near $100 / $200 on Neon for Ultra 5× / 20×. [An independent Ultra 5× run](https://www.reddit.com/r/AntigravityGoogle/comments/1yl9ysq/omg_gemini_ultra_quota_is_terrible_or_is_it_i/) reports $99.89 mostly Neon. These are pilot observations, not recurring weekly rights. Multiplying a monthly allowance by 7/30 would model paced spend over a 30-day pilot, not its burst capacity.
* **Separate API credits** (`cloud-credit`): [Official grants](https://aistudio.google.com/learn/claim-google-ai-plan-credits-in-ai-studio) of $10 / $40 / $100 monthly for Pro / Ultra 5× / 20× apply to eligible claimed paid-key usage. Each grant lasts 12 months. New Prepay activation needs a $5 deposit. These are the same promotional Cloud credits listed in Google One; count once. [AI Studio web allowances](https://aistudio.google.com/docs/google-ai-plans) reset daily and are another surface. Purchased overages are additional spend.

Use the pool specific to the actual workflow. Including several independent resources requires both the ability to move tasks across surfaces and success/cost estimates for each. Adding dollars across those resources and dividing by one client's task cost silently assumes both conditions.
