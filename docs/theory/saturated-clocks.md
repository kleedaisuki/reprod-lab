# Saturated subscription clocks: a renewal calculation

2026-12-17 · reprod-lab 0.1.0, Python 3.14.7, seed 117.
[315 measured-setting transfers](../../results/baseline/saturation/saturated_clocks.csv) ·
[solver](../../src/reprod_lab/study/clocks.py) ·
[controls](../../tests/core/test_saturated_clocks.py) · [meter assumptions](../sources/leaderboards.md).

**Conclusion.** With an endless stream of distinct requests and free continuation across quota resets, the board rate $p/E[C]$ is exact in the long run for each fixed configuration, provided $C$ measures actual fractions of the binding weekly-equivalent credit and sufficient execution capacity is available. If exhaustion forfeits an in-flight job, the number of cuts per full-attempt equivalent bounds the loss in reliability. Throughput can move either way. A cheaper scoreboard success may require substantially more failed submissions.

## How to read the quick estimate

Use all starts, with joint grade $Y\in\{0,1\}$, charge $C>0$ and agent-hours $T$. For one fixed action let $p=E[Y]$, $a$ be the greatest mean debit among week, subcap, month × 4.348125 and short window / 33.6. A calendar with 168 hours and five-hour renewal supplies 33.6 window equivalents per week in the long run, not 34 fully usable windows every week. The simple saturated rate is $np$, $n=1/a$. In this snapshot all 315 plan × configuration pairs need at most 12.143 full short-window equivalents/week; none is blocked by that physical pace under the calendar below. A missing short meter contributes zero.

The labor demand of the resumed stream is $nE[T]$ agent-hours per week. Even with perfect overlap and a 24×7 schedule one needs at least $\lceil n E[T]/168\rceil$ concurrent slots. A single serial worker is bounded by $p\min(n,168/E[T])$. These are average *necessary* conditions: timing of individual calls, the provider's concurrency terms, verification and reset latency affect attainable service. Eleven of 315 choices exceed one full 24×7 slot. For example, on the modeled Pro 100/200/500 tiers the same Sol max workload gives 326.06/652.11/1,565.57 passes per week at the meter limit, requiring at least 2/3/6 slots; the continuous one-slot bound is 306.38 on all three. This separates package supply from how much an operator can use.

| Package and best single configuration by resumed passes | Pass probability | Agent-hours/week | Resumed passes/week | Forced discard passes/week | Discard passes per start |
|---|---:|---:|---:|---:|---:|
| ChatGPT Plus · Sol 6.2 max | 61.52% | 15.64 | 28.53 | 27.921–27.980 | 54.2–54.5% |
| OpenCode Go · DeepSeek Flash 1214 max | 56.97% | 48.58 | 42.33 | 42.262–42.304 | 55.7–55.8% |
| Google AI Pro · Hydrogen high | 56.36% | 27.24 | 28.70 | 31.061–31.115 | 52.3–52.5% |
| Claude Pro · Opus 5.5 max | 65.45% | 18.30 | 9.00 | 7.975–7.981 | 31.5–31.6% |

All results transfer public [Terminal-Bench 4.1](https://www.tbench.ai/?efforts=all) execution records into an empirical distribution of future jobs. Each of 36 complete configurations has 66 tasks × five trials. Reuse across 29 plans creates 315 rows, not independent replications. Grades are [reconstructed](../sources/expert-hours.md); the Claude Pro sample only includes max efforts under headless metering. Go assumes Global eligibility and off-peak pricing. These are configuration-level scenarios, not measured customer accounts, rankings of quality-adjusted packages or choices fitted to the next task. The intervals bracket numerical discretization, not transfer error or sampling uncertainty.

## An achievable quota calendar under fast execution

The [replay meter](../../src/reprod_lab/simulation/replay.py) is evaluated on individual trials. Its unit scenario reads the fraction of a single five-hour allowance, weekly and subcap charges, monthly-equivalent debit and hours. There is no one-hour limit in this experiment. For every fixed configuration, the nonzero meter charges are verified to be proportional trial by trial. This fact is specific to these settings: mixing configurations can break proportionality, so the scalar clock is never applied to a blended token bill.

The outer period is one week for a weekly binding pool or a subcap and one billing month for a monthly binding pool. Spend an outer allowance in successive weekly portions, and each portion in successive five-hour tranches. Start each short window with fresh credit and allow it five hours before the next, including in the full-burst model of rolling credit. A monthly user may wait until the first eligible weekly reset, leaving at least 21 days even in February. All observed monthly schedules finish within this bound. This proves sufficient opportunities for this *credit* process. It charges every attempt and never pretends that the invoice day refreshes all shorter meters. The burst span field denotes the elapsed clock slots reserved by this construction, excluding the initial alignment wait and actual execution latency. The rate is a saturation limit with arbitrarily fast credit consumption and many jobs ready; a fixed-concurrency process with simultaneous interruptions is a different policy.

For instance, [Go](https://opencode.ai/docs/console/go/) provides half a monthly allowance per week and a fifth per five hours. A full month splits into $(.2,.2,.1,.2,.2,.1)$, three short tranches per active week. Six potential interruptions a month give $6/4.348125=1.380$ per week, while the actual credit consumed is just $5/4.348125=1.150$ full short-window equivalents. Proportional spending, starting on first use and scheduling at reset are assumptions; an alternate schedule can expose different cut boundaries. The meter evidence is [Codex](../pricing/weekly-quota-evidence.md), [Claude](../pricing/claude-quota-evidence.md), [Antigravity](../pricing/google-evidence.md) and [the other providers](../pricing/opencode-evidence.md). Published promotions and estimated multipliers are frozen to study the recurring mechanism.

## How much can a hard boundary change?

Resuming across a boundary with no extra debit preserves the [renewal reward identity](https://ocw.mit.edu/courses/6-262-discrete-stochastic-processes-spring-2011/resources/lecture-11-renewals-strong-law-and-rewards/). For the stress case, continue to draw iid fresh jobs until each tranche is fully depleted. If a job exceeds the balance, consume the rest, forfeit that job's reward and proceed to a fresh job after renewal. There is no retry or job cap. For a tranche of size $b$, let $\tau$ be the first job whose cumulative cost reaches or exceeds $b$, $O=\sum_{i\le\tau} C_i-b$ the overshoot at full charge, and $L=Y_\tau 1_{\{O>0\}}$ the lost success. The event that a job starts depends only on prior jobs. Thus

$$
E[\tau]=\frac{b+E[O]}{E[C]},\qquad
E[W_b]=p E[\tau]-E[L].
$$

For $m$ such tranches per week on average and $n$ full-job equivalents, there are at least $n$ starts in expectation and at most $m$ lost successes. For the long-run ratio $p_{\rm starts}$ of wins to starts, including forfeitures, and expected weekly output $W$:

$$
\max(0,p-m/n)\le p_{\rm starts}\le p,\qquad
\max(0,np-m)\le W\le np+mp(1+\mathrm{CV}(C)^2).
$$

The upper bound follows from [Lorden's overshoot inequality](https://authors.library.caltech.edu/records/8eyxa-q6789), $E[O]\le E[C^2]/E[C]$ for positive iid increments with finite second moment. The board-only **boundary exposure** $m/n$ is 0.129 for Plus/Sol and 0.945 for Claude Pro/Opus. It flags cases where the original success rate could be a poor proxy for effective reliability. It is not a prediction of the loss.

Two policies can have exactly the same aggregate $p$ and $E[C]$ but opposite throughput shifts. Suppose each tranche has size one, and jobs cost 0.1 or 4 with equal probability. If only short jobs pass, a nonzero run of cheap successes may precede a forfeiture. If only long jobs pass, no job can earn credit. This counterexample is in the tests. In the actual records, Hydrogen high spends only 45.72% of total credit on successes at a 56.36% hit rate and has cost CV 1.65. Cutting a costly tail can free enough resources to start more fresh work. That produces more successes but a lower hit rate; intentionally abandoning assigned tasks may have a separate penalty.

### A second-order board correction

When every tranche is large compared with a job and cost is nonarithmetic, the renewal excess tends in expectation to $E[C^2]/(2E[C])$; the job containing the cut is length-biased, so its expected grade tends to $s=E[CY]/E[C]$. Equivalently, apply the key renewal theorem to kernels $E[(C-u)_+]$ and $E[Y1_{\{C>u\}}]$ on $u\ge0$, with respective integrals $E[C^2]/2$ and $E[CY]$. See [Gallager, Chapter 4](https://ocw.mit.edu/courses/6-262-discrete-stochastic-processes-spring-2011/931ffa0940899c27f34b71ad64fd2bb0_MIT6_262S11_chap04.pdf). Therefore the approximate number of successes **added per hard cut**, relative to resume, is

$$
\Delta\simeq \tfrac p2\left(1+\mathrm{CV}(C)^2\right)-s.
$$

The sign follows from the cost spread and how much of the bill went to passing tasks. Treat the formula as a diagnostic on rounded token ledgers. In the 194 rows averaging at least five full-job equivalents per tranche, moving from $np$ to $np+m\Delta$ lowers the median maximum relative distance to the two numerical bracket endpoints from 1.42% to 0.093%, scaling by $np$ throughout. On 164 rows both endpoints favor the correction even comparing the worse corrected error to the better uncorrected error. In the entire panel of 315 rows, the worst corrected relative error reaches 465%. Average tranche size can also hide a very small final portion. The raw asymptotic field deliberately preserves these failures; use the numerical estimates for short tranches.

## Calculation and checks

For integer cost ticks pooled over trials, let $F(z)=E[z^C]$ and $H(z)=E[Yz^C]$. The coefficients of $U=1/(1-F)$ count expected completed prefixes including the empty one. Sum $UH$ through the budget index for expected wins, $U-1$ through the index for expected finished jobs, and $U$ strictly before the index for expected starts. Newton doubling with FFT convolutions recovers all coefficients through the largest tranche. Applying ceiling then floor to the cost ticks monotonically brackets the counts path by path. This includes zero mass from rounded-down small charges. The numerical interval ignores machine roundoff. In all 315 rows the win bracket width relative to the fluid prediction is below 0.44%.

An independent prefix-sum simulation draws new trials until 1,024 *complete* weekly or monthly renewals have been funded. The resumed mode carries in-flight work through the stream. The forced-discard mode loses only the overshooting reward per tranche. Its reported standard error is Monte Carlo variation conditional on the empirical trials. Seeds are keyed by configuration, coupling matching configurations across plans. Rebuild with `uv run reprod-lab study --seed 117`. The clock stage, including catalog load and CSV write, took 10.6 seconds in the Windows Python 3.14.7 checkout. `uv run pytest tests/core/test_saturated_clocks.py` also compares the transform with a direct finite recursion, a stochastic prefix calculation and exact fits at the boundary.
