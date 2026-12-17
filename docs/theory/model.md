# From a subscription meter to verified work

2026-12-17 · reprod-lab 0.1.0 · Python 3.14.7 · [research results](../experiments/experiments.md)

## 1. Choose what is being counted

A **job** is a distinct, incoming unit of work. An **attempt** is one execution, including the agent's tool loop. A **delivery** is a job that passes its acceptance test before its deadline. Extra attempts on that job spend resources but contribute at most one delivery. The primary measure is

$$
V(P,\pi,\mathcal W)=E_{\mathcal W}\sum_{j=1}^D v_j\,1\{\text{job }j\text{ is accepted in time under plan }P\text{ and policy }\pi\}.
$$

The reference values are $v_j=1$. A separate value sensitivity uses published best-case expert time estimates, discussed [here](../sources/expert-hours.md). $\mathcal W$ includes arrival count $D$, the mix of work, attempt uncertainty, available agent windows, review time and acceptance rules. Score one paid seat with its own pools. The subscription cost per successful job is the recurring monthly fee divided by $V\times365.2425/84$, conditional on this workload repeating. We retain CNY and USD as quoted, separate from list-price dollars used to reconstruct metering.

**Three probabilities answer different questions.** Let $N$ jobs be admitted, $S$ delivered and $A$ attempts started. A first-pass hit rate measures the first run. A policy's reliability is $E[S]/E[N]$; accepted coverage of a queue is $E[S]/D$ for fixed D. A service target such as $\Pr(S\ge12\mid D=20)$ measures the chance of hitting the deadline target. High reliability on a small admitted subset can coexist with low queue coverage. Retry productivity $E[S]/E[A]$ answers yet another question.

For actual human productivity, value by baseline effort on comparable work, track acceptance *after* a regression/reopening window, and subtract displaced human costs. One operational definition is
$\sum_j(t^{manual}_j-t^{human,assisted}_j)$ with the same scope and a common completion standard. It requires a defensible counterfactual, e.g. randomized assignment of comparable backlog blocks with and without assistance. The experiments measure verified workload, not this causal effect. [METR's field experiment](https://metr.org/Early_2025_AI_Experienced_OS_Devs_Study-paper.pdf) illustrates why the distinction matters.

## 2. Meter algebra

Let $a_{ri}$ be the fraction of available resource $r$ used by one new job under action $i$. Use **all** attempts and all outcomes. Prefer direct account-meter deltas over a comparable block divided by admitted jobs. A block covers a single policy on one task population, with retries and background activity attributed once. The same account can have multiple concurrent jobs. Aggregate meter deltas once per account, pool and uninterrupted reset segment, rather than summing overlapping task intervals. [The direct measurements](../sources/end-to-end-evidence.md) include examples of errors in both directions.

When the raw token vector $t_i$ and a disjoint per-token debit vector $w_{ri}$ are available, $a_{ri}=w_{ri}^{T}t_i$. Otherwise a conditional bridge is $a_{ri}=c_i/B_{ri}$, with **the same charging convention** on both sides: benchmark-priced cost per attempt and a model-specific, all-on-that-model budget inferred from a subscription. If exchange rates depend on unobserved token proportions, this bridge is an assumption. If the reported unit is already spend per success, its reciprocal is the delivery rate; multiplying by accuracy a second time changes the estimand.

| Meter | Charge in a sustained reference week |
|---|---|
| Shared weekly pool | $c_i/B_{week,i}$, even when the effective dollar allowance differs by model |
| W equally usable short windows | $c_i/(W B_{window,i})$; the replay additionally enforces each individual limit |
| Billing month | $c_i(365.2425/84)/B_{month,i}$; `--burst` uses one full remaining month as a one-week scenario |
| Subcap inside a shared pool | Both the full-pool charge and, for eligible actions, full-pool charge divided by the subcap share |
| Agent slots | Mean occupied seconds divided by total slot-seconds |
| Human time | $(h_{check}E[A_i]+h_{failure}(E[A_i]-p_i))/H$, for stop-on-success verification |

These are separate **rows**, not a sum of unrelated percentages. Independent claimable API credits create another execution lane. Repeated model rows of the same pool do not create more credit. The user's own remaining fractions, costs, calendars and model access can be changed through [the CLI](../../README.md).

## 3. What to interpolate and what to integrate

The initial prompt specified interpolation, a centroid, and mixing over reasoning effort, leaving the axes and density open. We implemented two natural conventions rather than ascribing a unique formula to the proposal. Let $t$ be ordinal effort rank, or alternatively the observed price axis. On each interval linearly interpolate both $p(t)$ and $a(t)$, the start probabilities and common-pool debit. An interior point is a randomized assignment to two supported settings; it requires no continuous API knob.

For allocation density $f$ the operational coordinates are

$$
p_f=\frac{\int fp}{\int f},\qquad a_f=\frac{\int fa}{\int f},\qquad R_f=p_f/a_f.
$$

Density 1 gives the uniform interpolation mix. Density $p$ gives the **success-weighted curve centroid**: $p_C=\int p^2/\int p$ and $a_C=\int ap/\int p$. This uses success to choose where to allocate **new tasks**, not as a second independent chance of success. On one edge with endpoint rates $p_0,p_1$ and width $h$, the exact unnormalized endpoint weights are $h(2p_0+p_1)/6$ and $h(p_0+2p_1)/6$. The centroid of the filled area under $p(t)$ instead has vertical coordinate $p_C/2$, a shape statistic. Changing from rank to cost changes the weight assigned to each interval. Equal cost nodes keep the highest measured reward in the cost-axis calculation. [Code](../../src/reprod_lab/frontier.py).

A blind mix with task shares $x_i$ yields $\bar p=\sum x_i p_i$ and $\bar a=\sum x_i a_i$. With a single shared pool and unlimited work, $\bar p/\bar a$ is a **spend-weighted average** of individual rates. This explains why a low setting can legitimately win on throughput. With a threshold $q$, a scarce reviewer, limited demand or information about the job, the optimal decision changes. [Derivations and counterexamples](policy-theory.md) cover the chord error, repeated failures and resource mix.

## 4. A plan has a feasible region before it has a score

For one value unit per verified job, let $x_i$ be expected weekly new jobs routed to policy $i$. The deterministic mean-resource or **fluid** model is

$$
\max_{x\ge0} p^Tx \quad\text{subject to}\quad Ax\le\mathbf{1},\
\mathbf{1}^Tx\le D,\qquad(p-q\mathbf{1})^Tx\ge0 .
$$

Positive service is marked infeasible if the desired floor exceeds the highest available rate. Zero assigned to that case in a **utility integral** is a separate convention. An integer solution at mean charges still has random realized spend. `--atomic-windows` allocates integer policies per separate window, imposing the corresponding short allowance and an even share of supplied slot-hours; other constraints span all windows. `--integer` alone allows execution to cross windows. The continuous model permits fractional assignments across equivalent weeks. It estimates a sustained rate, not an exact renewal expectation.

We project the full feasible polytope to $(N,S)=(\sum x_i,\sum x_i p_i)$. A chord of slope $\lambda$ joins two neighboring upper-hull vertices exactly when the support problem $\max_x(S-\lambda N)$ yields the same intercept. Otherwise it exposes another vertex. [The implementation](../../src/reprod_lab/capacity.py) constructs this upper chain, retaining the actual allocation at each point. Reparameterize by $(p=S/N,a=1/N)$: shares of **tasks** interpolate linearly. A lone binding meter needs only a two-dimensional convex hull. Multiple resources can activate more than two policies.

* $W(D)$ is the ceiling in $S$ to the left of the demand cap. It is concave, increasing and eventually flat. The finite-work case rewards reliability because cheap surplus starts have no buyers.
* $F(q)$ is the ceiling above the ray $S=qN$. It is flat then decreasing, and ends where quality is unattainable. Between two efficient points it is $q/(a+bq)$, not a straight line between weekly task totals.
* In this fluid model the joint solution is $\min(W(D), F(q))$ for attainable $q$: cutting this efficient chain by the stricter of the two bounds satisfies the other. The code returns a realizing mix, actual resource usage and the binding rows.
* If all users face random known-before-allocation floors $Q$, integrate $F$ under their distribution. Uniform $Q$ gives the area under $F$. With an unknown threshold and a **single fixed policy**, the objective is $p G_Q(p)/a$; uniform $Q$ gives $p^2/a$. The timing of this decision explains why these two scores disagree. With an empirical joint distribution of $(D,Q,H,W)$ integrate the joint value, preserving any dependence.

The experiment also fixes an exogenous mix of terminal, science, and document work. Constraints require admitted classes in the original proportions. In one version we observe the workflow label before selection and impose separate floors within each class. The blind control has the identical available actions. See [routing](../../results/baseline/workload/routing.csv) and [implementation transfer](../../src/reprod_lab/study/transfer.py). Compute different valuations only from tasks of comparable value or explicitly declared weights.

## 5. The price of sampling noise

Maximizing estimated rates over several neighboring settings selects favorable noise. The [centroid holdout study](../../src/reprod_lab/study/centroid.py) compares a fitted centroid $w_0$, the frontier at its **training** rate, and a variability-aware alternative. Within each training fold, with empirical means $\hat p,\hat c$, put $d_i=\hat p_i-w_0^T\hat p$. Form $R$ from centered, summed per-cluster differences between each setting's pass probability and the same job under $w_0$, multiplied by $\sqrt{G/(G-1)}/n$ for $G$ clusters and $n$ issues. Then $\|Rw\|_2$ is the cluster standard error of a policy's paired improvement over the fitted baseline, conditioning on that baseline.

Write $x=w/(w^T\hat c)$. The alternative solves

$$
\max_{x\ge0}\hat p^Tx\quad\text{s.t. }\hat c^Tx=1,\quad
d^Tx\ge z\|Rx\|_2 .
$$

This is a second-order cone problem. Each violated candidate supplies the linear cut $d^Tx\ge z u^TRx$ with $u=Rx_{candidate}/\|Rx_{candidate}\|$. Cauchy–Schwarz makes every cut valid; we refine the outer approximation to residual $10^{-7}$ in task-share coordinates. The centroid remains feasible. The values $z=1,1.645$ control the margin, **not** post-selection confidence guarantees. All strategies are evaluated on issues excluded from fitting. Historical models here test the method, not today's entitlement.

A separate robust comparison keeps exactly the same model-effort menu across two benchmark implementations. It commits one count vector before knowing the implementation, maximizing the minimum $S$ across both, with each state's budget and floor applied independently. This protects against the specified two scenarios only. Its value differs from optimizing each source in hindsight.

## 6. The finite-week experiment

[Replay code](../../src/reprod_lab/simulation/replay.py) · [calendar and deployment shifts](../../src/reprod_lab/simulation/variants.py) · [trial joins](../sources/expert-hours.md).

1. Use 66 task identities with five saved trials per configuration. Only configurations with complete metered input, reads, output and attributable duration enter the base replay. The full board supplies the separate fluid panel. Grade each run from the trial record after published disqualifications, treat missing rewards as failure and count all charges. The `exact` variant restricts the replay to rows whose entire five-repeat histogram reconciles. The `fill` sensitivity includes partially observed options and imputes missing resource charges from each training split; it keeps observed grades.
2. Seed 117. Each round generates two independent permutations of 66 positions. Hold out the first 20 positions of the second permutation, map through the first, then rotate the positions through all 66 offsets. Train only on the remaining 46. With 32 rounds each task enters 640 of 2,112 test sets. For each split simulate four random orders/trial draws, giving **8,448 pseudo-weeks** per plan-policy. Couple task order and each configuration's random trial across comparisons. Different configurations' trials have no implied pairing by repetition index. The weeks reuse 66 jobs and are not 8,448 independent subscriptions. The dispersion of task-pair counts matters: at this seed their coefficient of variation is 5.1%, versus 77.7% in the contiguous, two-round design used for forecast calibration.
3. The reference calendar has five active, separated five-hour windows, four available agent-hours in each, and a separate 180-minute review budget. Each reviewed attempt consumes 3 minutes plus 8 for a failure. The reference modality is headless; interactive Claude is separately repriced. Human time and agent time are resource budgets that may overlap. This scenario isolates the consequences of a particular work calendar.
4. Serve jobs in arrival order. Within a trial, time and meter charges accrue linearly with fractional progress. If local credit or time is exhausted, resume at the next window, sacrificing unused slack in the other local resource. The interrupt sensitivity discards the incomplete job. Weekly, smoothed monthly and subcap charges carry across windows. Reaching the Fable subcap leaves ordinary credit available. A job passing after its budget or deadline earns zero. A completed check that cannot fit the remaining review time is outside this week's deliveries.
5. The fixed mix solves the training LP and samples its job shares before a draw. Single-setting controls separately maximize starts, pass probability, passes per meter, or mean-resource weekly delivery. **Feedback:** before each new job with balance $b_r$, solve $n\mu_{ir}+z\sigma_{ir}\sqrt n\le b_r$ separately for each resource using the training means and standard deviations. Select the setting maximizing $\hat p_i\min(D_{remaining},\min_r n_{ir})$. $z=1$ reserves capacity for variation; $z=0$ tests a mean-only controller. This is a deployable heuristic rather than an optimal dynamic-programming claim.
6. In the retry treatments, serve all fresh jobs first. Then, where verification reveals failure, retry in queue order. At most one extra run per issue. A failing task's next cost and success come from the same **task**, not from an independent population draw. A same-setting retry excludes the previous recorded trial. No feedback text or repair prompts are synthesized. Perfect detection is an assumption; [the paired study](../experiments/paired-study.md) tests its importance.
7. For [predictor calibration](../../results/baseline/replay/calibration.csv), freeze the blind mix and first-attempt assignment. Here the target is the **mean conditional on a specific set of 20 jobs**, so spend 64 orders/trial draws on each of 132 sets (two permutations, all 66 contiguous shifts). The distributional estimator resamples 20 distinct **training** jobs and independent recorded trials for each queue, then runs the same clock, without using test costs or grades. Compare absolute error of the predicted and observed fold means and average 132 errors per plan. This tests prediction inside the defined billing simulation, not agreement with 29 paid account logs.

**Retry assignment.** The reference policy reuses the first setting. The two
`then_recover` policies condition on *which setting just failed*. Estimate the
conditional success and every cost moment for each potential rescue using only
the 46 training tasks. For each failed draw, average over the other four draws
on the same task and setting, or all five on that task at a different setting.
Average these values over failures. The same calculation with squared usage
gives the second moments; a zero-failure training action falls back to training
marginals. Apply the same remaining-capacity formula as in step 5 to the
outstanding verified failures, approximating the remaining group by the
current failure type. A different model uses its own random draw on the
held-out task. The [pair table](../../results/baseline/replay/rescue_pairs.csv) is descriptive,
using the entire sample; the scheduler fits its own table within each split.
The [stress study](../../results/baseline/replay/recovery_stress.csv) masks a random share of
failed checks from the retry queue while keeping all review costs and the
external grading standard. Its two redraw designs hold the 66 jobs fixed,
so scatter across seeds measures simulation design, not generalization.

**Isolating the meter.** The fixed high-pass rule chooses the setting with
the best training first-pass rate and defers one same-setting retry. With
the exact same trial sequence, count passes with all capacity limits relaxed,
then replay the time and review constraints, then apply the subscription.
Both differences must be nonnegative path by path. The fourth comparison
allows feedback to change which jobs and settings run. Its gain is a policy
effect, not a pure estimate of more quota. These bookkeeping effects depend
on the order of introducing constraints.

The [volume variant](../../results/baseline/replay/volume.csv) uses the same 26 training tasks for nested 5-, 20-, and 40-job queues, 2,112 splits × 2 draws. The larger calendar has ten windows, 40 slot-hours and six review-hours. The [domain shift](../../results/baseline/replay/domain_shift.csv) trains only on the opposite group of tasks. For [monthly renewals](../../results/baseline/replay/calendar.csv), retain the passes-per-meter policy and deferred retry; mix four- and five-week months so the mean length is $365.2425/84$. Each length has 2,112 simulated months. Even releases with carry, equal releases without carry and immediate availability share the same random weeks. This isolates pacing rather than pretending to know a customer's billing day.

## 7. Relationship to earlier work

[Subvalue](https://www.subvalue.app/method/) is a close practical comparison: it estimates a mix from usage and assigns a tenfold value to ten extra coding points. Those are editorial preferences. We keep the original acceptance unit, compare actual effort settings, and expose the workload and trade-offs instead. [Dekoninck et al.](https://arxiv.org/abs/2410.10347) separate routing from cascading; [Moslem et al.](https://arxiv.org/abs/2606.27457) show why changing the measured resource changes the selected policy. [Srinivasan & Menzies](https://arxiv.org/abs/2611.21515) show that agent costs and near-frontier differences deserve direct scrutiny. Here the additional decision is the **subscription**, including shared meters, renewal calendars, opportunity cost of unfinished jobs and a human verifier.
