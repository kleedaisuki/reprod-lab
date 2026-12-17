# Fixed model menus, dispatch and the value of an extra slot

2026-12-17 · Python 3.14.7 · [solver](../../src/reprod_lab/planning/sparse_spi.py) · [Monge paths](../../src/reprod_lab/saturation.py) · [study](../../src/reprod_lab/research/compression.py) · [tables](../../results/market/sparse.csv) · [tests](../../tests/planning/test_sparse_spi.py)

**Decision.** Which models or reasoning tiers should be kept available,
before learning the value of a failure? This differs from picking an
operating point *after* learning the loss. All rates refer to a permanently
nonempty queue and the mean cost per **start**, including unsuccessful runs.
A row can be a whole measured policy. Workloads, benchmark versions, prices
and included resources must be matched before applying the algorithm.

## 1. Three different limits

Write $d_i$ for the charge per start as a fraction of a budget period,
$p_i$ for mean reward (on binary boards, pass probability) and
$L_i(t)=(p_i-t)/d_i$. The single-pool problem is

$$
 U_A(t)=\max\left(0,\max_{i\in A}L_i(t)\right),\qquad
 I(A)=2\int_0^1 U_A(t)\,dt .
$$

$t$ prices **each** admission in successful-job units. The optional
failure penalty is $\lambda=t/(1-t)$ in the binary setting. The value
of doing nothing is zero. See [SPI](../theory/saturation.md) for normalization and
the dual geometric derivation. A **fixed** contract chooses $A$ once,
but the price-time **dispatch** inside $A$ adapts to $t$.

| Information and restriction | Sufficient action on one pool |
|---|---|
| Known $\lambda$, maximize $S-\lambda F$ | One best row or idle. |
| Minimum mean quality $q$, maximize verified deliveries | Fastest row meeting the optimum, or a mixture of two adjacent efficient rows by jobs. |
| Choose at most $K$ distinct tiers for integrated SPI | Monge dynamic program on efficient rows. |
| Choose at most $K$ models, several tiers per model | Exact branch and bound; marginal greedy has a constant-factor guarantee. |
| Both caps simultaneously | Branch over models; use the capped-tier program as a relaxation in every state. |

Hard quality, staff time, indivisible subscriptions and multiple task
classes can require the [portfolio optimizer](portfolio.md). A support
price, an average quality floor and a strict minimum **per job** are three
distinct contracts. For the last contract, first discard individually
ineligible tiers. Production routers can choose using context, cache and
traffic observations; compare [OpenRouter's operating description](https://openrouter.ai/blog/auto-and-auto-code-routers/)
and [router results](https://openrouter.ai/benchmarks/routers/). These
tables do not assume a classifier that sees which model will solve each
new issue. [Shihab et al. (2026)](https://arxiv.org/abs/2608.08265)
distinguish oracle opportunity, usable signal and learned policy. Our
integral instead measures dispatch on a known *economic* signal.

A minimal reproducible example:

```python
from reprod_lab.capacity import Action
from reprod_lab.saturation import board_row
from reprod_lab.planning.sparse_spi import SparseChoice, select_spi

tiers: list[Action] = [
    board_row(str(i), p, i, 1)
    for i, p in enumerate((0.4, 0.7, 0.9, 1.0), start=1)
]
one: SparseChoice = select_spi(tiers, max_rows=1)
two: SparseChoice = select_spi(tiers, max_rows=2)
assert one.labels == ("3",) and two.labels == ("2", "4")
chosen: SparseChoice = select_spi(
    tiers, max_rows=3, max_models=2,
    model_by_label={"1": "A", "2": "B", "3": "A", "4": "D"},
)
print(chosen.labels, chosen.index, chosen.spectrum.at(1))
print(chosen.spectrum.curve.choose(0.95))
```

In the customer-facing selector, change the billing channel without
changing the models, then ask for a different objective:

```powershell
uv run reprod-lab pick --panel terminal --plan "ChatGPT Plus" --model "GPT-6.2 Sol" --model "GPT-6.2 Astra" --max-rows 2 --criterion uniform --floor 60%
uv run reprod-lab pick --panel terminal --plan API --model "GPT-6.2 Sol" --model "GPT-6.2 Astra" --max-rows 3 --min-retained 90% --floor 62.5%
```

The first request protects every price regime, then inspects 60% mean
quality. It chooses Sol High on 76.25% and Astra XHigh on 23.75% of
fresh jobs at that floor, for 18.69 passes/week. The second keeps at
least 90% of the full menu at every floor while maximizing SPI; the
selected three tiers meet 62.5% at 1.49 passes/week. Here `--floor`
inspects the selected menu. To maximize throughput at a known floor as
the primary objective, use the portfolio optimizer.

An action's `group` is a workload class. The separate `model_by_label`
maps a tier label to its activation identity. Omitting the mapping makes
each row its own identity. The returned spectrum retains the **effective**
tiers of the optimum; its index measures a menu, while `at` and `choose`
give implementable operating decisions.

## 2. Why model standings fail as a shopping list

Joining menus on the same budget gives $\max(U_A,U_B)$ pointwise. Thus

$$
 \Delta(B\mid A)=2\int_0^1(U_B-U_A)_+\,dt,\qquad
 I(A)+I(B)-I(A\cup B)=2\int_0^1\min(U_A,U_B)\,dt .
$$

The first integral is what the added model can actually contribute.
The second is overlapping economic value, **not** task success overlap.
For $A\subseteq A'$ the first integral can only decrease: this is
monotone submodularity, for tiers or entire model bundles. The same
argument works with any nonnegative price measure. If model B gets a
relative resource multiplier $r$, replace $U_B$ by $rU_B$. Standalone
scores tie at $r=I(A)/I(B)$; covering A *everywhere* requires
$r\ge\sup_{U_A>0} U_A/U_B$, with division by zero giving infinity.
The supremum reduces to common linear-piece endpoints and their one-sided
limits since each linear-fractional ratio is monotone on its segment.

For a **single** cardinality cap on $K$ groups, forward greedy picks
the largest **incremental** area at each step. After step $j$ its
residual to the optimum is at most $K$ times its next increment, by
submodularity. Iterating gives $1-(1-1/K)^K\ge1-1/e$ of the optimum,
the [Nemhauser–Wolsey–Fisher guarantee](https://thibaut.horel.org/submodularity/papers/nemhauser1978.pdf).
Sorting groups by their *standalone* SPI lacks this guarantee: $K$
copies of the best model can occupy nearly all slots and describe the
same line. Independent credit pools with no other limiting resources
instead add their support values.

Two limits of the greedy argument:

* **Simultaneous tier limit.** With the four-row example above let
  $G(S)=\max_{D\subseteq S,\,|D|\le2} I(D)$. Starting with rows 1 and 3
  gives 0.285. Either 2 or 4 alone adds nothing to $G$; adding both gives
  0.290 using exactly 2 and 4. Thus $G$ can fail submodularity. The
  joint-cap search uses actual feasible menus and upper bounds rather
  than assuming such gains decrease.
* **Multiple resources.** Three perfect rows a,b,c debit $(1,1)$,
  $(1,\varepsilon)$ and $(\varepsilon,1)$ with $0<\varepsilon<1$.
  $I(a)=I(a,b)=I(a,c)=1$ but $I(a,b,c)=2/(1+\varepsilon)$.
  The rows expose complementary slack. `single_pool` recognizes the
  more general safe case: one resource attains each row's maximum
  fractional debit, possibly tied. It then dominates every other
  resource on every nonnegative combination.

## 3. Selecting tiers is exact scalar quantization

Take the increasing upper concave envelope of $(d_i,p_i)$ including
zero. Equivalently, take the increasing concave boundary of
$(N_i,S_i)=(1/d_i,p_i/d_i)$ from zero to maximum $S$. They expose
the same efficient rows in reverse order. Restriction to these rows
is exact for a **tier** cap: given all other kept rows, the objective
is convex in the remaining point $(N,S)$, since it is an integral of
maxima of affine functions. It is also increasing in $S$ and decreasing
in $N$. A point below the efficient chain can be replaced by a convex
combination of neighboring exposed vertices or a dominating vertex.
Convexity lets one of these alternatives do at least as well, including
the option to omit the row. Repeat for all slots. A model cap permits
this reduction **within each model**, not across competing models.

For $h$ efficient points in increasing debit order, define $d_0=p_0=0$,

$$
 w(i,j)=\frac{(p_j-p_i)^2}{d_j-d_i},\qquad
 D_k(j)=\max_{k-1\le i<j}\{D_{k-1}(i)+w(i,j)\},\qquad D_1(j)=w(0,j).
$$

Any subsequence remains concave. The optimal value $I_k$ is
$\max_j D_k(j)$ for $k\le h$, then constant. On the dual output staircase,
with widths $b_i=\Delta N_i$ and marginal yields $m_i=\Delta S_i/b_i$,
discarding intermediate vertices merges their segments. A block's
lost SPI is the weighted within-block squared error

$$
 \sum_{i\in B} b_i(m_i-\bar m_B)^2,
 \quad \bar m_B=\frac{\sum_{i\in B} b_i m_i}{\sum_{i\in B} b_i}.
$$

An omitted tail is reconstructed at zero. Thus $I-I_k$ is exactly the
optimal squared-error scalar quantization cost with $k$ freely placed
centers and one extra **fixed zero center**. Nearest-center assignments
are contiguous on this decreasing staircase; replacing positive centers
by block means and using the prefix endpoints produces a valid menu.
Compare [fast 1D clustering](https://arxiv.org/abs/1701.07204); the
free idle tail is specific to the menu question.

### Monge search and diminishing returns in slot count

For $a<b<c<d$, $w(a,c)+w(b,d)\ge w(a,d)+w(b,c)$.
Indeed for the piecewise-linear concave frontier $P$ let
$s=(P(y)-P(x))/(y-x)$, so $P'(x)\ge s\ge P'(y)$. The mixed derivative of
$(P(y)-P(x))^2/(y-x)$ is $2(P'(x)-s)(s-P'(y))/(y-x)\ge0$ almost
everywhere. Integrate over the separated rectangle, splitting at knots.
The inequality persists for a dummy terminal $d=T$ with all incoming
weights zero, since adding a prefix of larger slopes increases the
weighted square on a block.

Adding the previous layer score to every row preserves the inequality.
The rightmost maximizing predecessor is nondecreasing in $j$: an inversion
would give a feasible swap with at least the same total, contradicting
rightmost tie-breaking. `sparse_paths` searches the middle endpoint and
bounds predecessor ranges recursively on either side using an explicit
stack. Its time is $O(kh\log(h+1))$ after the $O(n\log n)$ hull, and
$O(kh)$ storage includes all backpointers. This is the implementation
bound; totally monotone matrix search also admits faster asymptotic
bounds for long chains.

A stronger property than monotonicity follows:

$$
 \boxed{2I_k\ge I_{k-1}+I_{k+1}.}
$$

To see it, append $T$ to two optimal paths $u_0=0,\dots,u_k=T$ and
$v_0=0,\dots,v_{k+2}=T$. Pick $i$ where $u_i\le v_{i+1}$ and
$u_{i+1}\ge v_{i+2}$, which exists by the endpoint orders. Exchange
tails, replacing edges $(u_i,u_{i+1}),(v_{i+1},v_{i+2})$ by
$(u_i,v_{i+2}),(v_{i+1},u_{i+1})$. Both paths now keep $k$ tiers,
and anti-Monge guarantees at least the previous sum. Equal endpoints
give the same conclusion by a direct splice. Thus a constant **index**
overhead per tier can be charged by stopping when the next optimal
increment falls below it. A cash fee that shrinks the budget changes
the objective to $(B-kf)I_k^{\rm per\,dollar}$, so compare those
values across $k$. The optimal *sets* need not nest, as in the example.

### A finite-k certificate and its order

Write $N$ for the maximum-throughput vertex's starts, $p_f$ for its pass
rate, $p_*$ for peak pass rate and $\rho=p_*\sqrt{N/I}\le p_*/p_f$.
For positive $I$,

$$
 \boxed{\frac{I_k}{I}\ \ge\
 \max\left\{\min(1,k/h),\ 1-2\tanh^2\left(
 \frac{\operatorname{asinh}\rho}{2k+1}\right)\right\}.}
$$

The first term follows by selecting $k$ distinct efficient rows
uniformly: at every price the winning line survives with probability
at least $k/h$. For the second, put $\tau=\sqrt{I/N}$ and
$\alpha=\operatorname{asinh}(p_*/\tau)/(2k+1)$. Write
$m=\tau\sinh u$ and cover $0\le u\le(2k+1)\alpha$ by the radius-$\alpha$
neighborhoods of $v_j=2j\alpha$ for $j=0,\ldots,k$. Quantize to
$y_j=\tau\sinh(v_j)/\cosh\alpha$. The identity
$\tau\sinh(u\pm\alpha)/\cosh\alpha=m\pm\tanh\alpha\sqrt{m^2+\tau^2}$
bounds each squared error by $\tanh^2\alpha\,(m^2+\tau^2)$. Integrating
over widths gives at most $2I\tanh^2\alpha$. Replacing centers by means
only improves it. The estimate uses the observed first and last slopes;
replacing $\rho$ by $p_*/p_f$ needs only two leaderboard entries.
For $p_*/p_f\le1.5$, two tiers retain at least 89.0%, four at least 96.5%.
The same lower bound applies to $k$ models, since any $k$ tiers use
at most $k$ distinct models; for both caps use their minimum.

The $k^{-2}$ order for bounded $\rho$ is tight. Consider the output
staircase converging to uniform marginal yields on $[0,1]$ in decreasing
order over unit width. Finite examples use equal-width bins and midpoint
slopes, hence valid rows with $p=S/N\in[1/2,1]$. A tail of length $z$
costs $z^3/3$; each other block of length $b$ costs $b^3/12$. Equalizing
the non-tail lengths and minimizing at $z=1/(2k+1)$ gives relative loss
$1/(2k+1)^2$. Midpoint grids of size a multiple of $2k+1$ attain this
partition with only vanishing grid error.

## 4. Models are bundles: where the complexity changes

Suppose rows with $(d,p)=(1/4,1/2)$ and $(1,1)$ belong to separate
models X and Y. Both have $I=1$. A third model Z has the same two pass
rates with debits scaled by 1.04. Each of its rows is dominated individually.
Yet $I(Z)=(4/3)/1.04>1$, so Z wins when one model is allowed. Pruning on
the global hull before selecting model identities gives the wrong answer.

`select_spi` uses the following exact search:

1. Compress inside each model, seed an incumbent by iterated best
   incremental model addition, and reoptimize any row cap at each step.
2. Maintain allowed identities and a subset already paid for (usable
   but not compulsory in dispatch). Relax identity membership by taking
   the best row path on all allowed groups, respecting the row cap and
   the **implied** cardinality of paid groups plus the largest remaining
   bundles that fit. This is an upper bound.
3. Prune if the bound is no better than the incumbent. If the maximizing
   path uses at most the available number of unpaid identities, it
   attains the bound. Otherwise take any $s+1$ active unpaid identities
   for $s$ remaining slots. Every feasible descendant omits one.
   Partition by first omission: exclude that identity and reserve its
   predecessors. Rebuild the hull to expose previously hidden rows.

There is no grid discretization of prices. The exact algorithm is
exponential in the worst case, with singleton bundles reducing to the
polynomial row solver. `states` counts relaxation nodes (one for a direct
solve), not all forward-greedy trial scores.

**Why an exponential case is inherent.** Give each element of a
[3-dimensional matching](https://www.cs.umd.edu/~gasarch/BLOGPAPERS/Karp.pdf)
instance a distinct rational $p$ equally spaced in $[1/2,1]$ with
spacing $\Delta$ and debit $p^2$. A model corresponding to a triple has
those three rows. Assume every element occurs, otherwise the matching
instance is immediately infeasible. These are increasing, strictly convex
costs in probability, so **every distinct point is exposed**. Duplicate
points across different models are allowed. The full SPI can be reached
using at most $n$ models on $3n$ elements exactly when a perfect matching
exists. The reduction has three tiers per model and bounded cost ratio.
For an interior point with neighbors $p\pm\Delta$, dropping it costs
$\Delta^3/[p(4p^2-\Delta^2)]\ge\Delta^3/4$; endpoints lose at least
$\Delta/2$. This follows from the adjacent gain
$(p_j-p_i)/(p_j+p_i)$ and initial score 1. Omitting more points cannot
improve the score. Since the full score is at most $1+\tfrac12\ln2$,
a fully polynomial approximation scheme with $\epsilon=\Delta^3/8$
would solve the decision problem. Thus an FPTAS would imply P=NP.

**A useful boundary.** If the ratio $p_*/p_f$ is bounded independently
of problem size, the certificate above gives a PTAS for fixed accuracy:
use the row solver with $O(\epsilon^{-1/2})$ tiers when they fit the
model cap, otherwise enumerate the bounded number of model slots and
solve the tier subproblem inside each choice. If the row cap is smaller
than the model cap, the row solver alone is exact. The polynomial degree
can grow with accuracy, consistent with the hardness proof.

With unrestricted ranges and unrestricted bundle sizes the usual greedy
constant is essentially optimal among polynomial algorithms. Embed
[Max k-Cover](https://doi.org/10.1145/285055.285059) using one model per
set. Assign element $j$ the pair $p_j=r^{j-m},\,d_j=p_j^2$ for an
integer $r>1$ and $m$ elements. Each newly covered point contributes
between $(r-1)/(r+1)$ and 1 in the sorted union; initial score 1.
For $u$ covered items, $u(r-1)/(r+1)\le I\le u$. For any fixed improvement
over $1-1/e$, a sufficiently large **constant** $r$ transfers that
improvement to Max k-Cover with polynomial encoding length, contradicting
Feige's threshold unless P=NP. This is a worst-case theorem about wide
probability ranges, not a prediction of practical solver effort.

Even optimal marginal gains in **model count** need not decrease. Take
three disjoint triples and one six-element set taking two elements from
each triple. Maximum coverage at 1, 2 and 3 slots is 6, 7 and 9.
The construction with $r=100$ gives $I_1+I_3\ge15(99/101)>14\ge2I_2$,
although the underlying set function is submodular. This separates the
tier-count theorem from the bundled problem.

## 5. The same worst retention protects soft prices and hard quality

A near-perfect area can miss an entire quality regime. To measure this,
let $D_A(q)=\max\{S:S\ge qN,\ (N,S)\in K_A\}$ be maximum deliveries
at mean quality at least $q$, with value zero if only idle qualifies.
Use the attainable compact convex work sets of [the SPI derivation](../theory/saturation.md).
For two menus A and B, possibly non-nested and with multiple resources,
as long as B achieves positive output,

$$
 \boxed{\rho(A:B)=
 \inf_{t:U_B(t)>0}\frac{U_A(t)}{U_B(t)}
 =\inf_{q:D_B(q)>0}\frac{D_A(q)}{D_B(q)}.}
$$

The first infimum is also the worst ratio of failure-penalized net
values at any nonnegative $\lambda$, since $U=(1-t)V$.
In particular, $A$ dominates $B$ at **every** price iff it dominates
at **every** average quality floor. The two dispatch policies at a
particular price and floor can still be different.

**Proof.** Let $W_A(n)$ be the maximum successes at **at most** $n$
starts, extending it flat above saturation. Convexity, free disposal
of start capacity, and $0\le S\le N$ give a nondecreasing concave
polygon with slopes in $[0,1]$. Consequently
$W_A(n)=\min_{0\le t\le1}[U_A(t)+tn]$, by supporting lines.
If $U_A\ge rU_B$ then $W_A(rn)\ge r W_B(n)$ for every $n$.
Given a feasible target producing $s$ at $n$ starts with $s\ge qn$,
A can produce at least $rs$ on at most $rn$ starts. This proves
$D_A\ge rD_B$. Conversely, take a B maximizer at a price with positive
value, with mean quality $q=s/n>t$. If $D_A\ge rD_B$, A can achieve
at least $rs$ successes at that $q$ or better. Its surplus is at least
$rs(1-t/q)=rU_B(t)$. The proof uses convexity for the first direction:
time-sharing indivisible purchase decisions is generally a different
contract, so compare dispatch **after** purchase.

**Finite witnesses.** On any affine segment of $U_A$, a lower bound
$U_A\ge rU_B$ at both ends holds throughout because $U_B$ is convex.
It suffices to check zero and A's **own** switches. If A's peak is
below B's, retention is zero, witnessed by A's peak as price and B's
peak as floor. Otherwise a final piece truncated at the zero target
also satisfies the endpoint inequality there. At a minimizing positive
price point, any optimal target vertex with rate $q$ gives a witnessing
floor: exceeding $rD_B(q)$ would strictly beat the price ratio. This
also proves one may test B's efficient quality knots instead. The
implementation reports unclipped ratios including values above one;
a zero-output target is assigned parity by convention.

The two witnesses identify extremal **decision comparisons**, not a
mandated joint operating point. For example, when candidate quality
peaks lower, its own peak as the price and the target peak as a floor
both attain zero retention, although the target may dispatch different
rows there. When menus are filtered, ratios refer to the **supplied**
reference after those filters. Intermediate branches and tier caps
do not reset the denominator. Selecting a different benchmark or
removing a model before calling the solver changes that reference.

### Maximum worst-case retention with a fixed tier budget

`robust_tiers(actions, max_rows=k)` maximizes $\rho$ and, among ties,
maximizes SPI. `robust_tiers(actions, max_rows=k, min_retained=r)`
maximizes SPI subject to a specified $\rho\ge r$. Both compare against
the full supplied shared pool. An infeasible requirement reports its
best possible guarantee. The algorithm never discretizes prices.

A tier below the full concave envelope can be an excellent compromise.
For $(d,p)=(1,.5),(2,.6),(3,.8),(7,.9)$ the hull skips the second
point. With two slots the best worst-case pair is **2 and 4** (positions
in that list), retaining $9/16$ uniformly. The pairs 1+4 and 3+4
only retain $6/11$ and $8/15$ respectively. Thus prune only rows
individually dominated in both $S_i=p_i/d_i$ and $p_i$. Ordering
the remaining $m$ points by increasing $p$ gives strictly decreasing
$S$, hence increasing $d$. Every positive guarantee must reach the
highest-$p$ point.

For a proposed retention $r>0$, each line covers an interval of prices
where $L_i(t)\ge rU_{\rm full}(t)$, because the right hand side is
convex. Feasibility is ordinary interval covering: repeatedly choose
the interval extending farthest among those covering the first uncovered
price. For an exact optimum with no bisection, solve a **widest path**.
A path can start at $i$ with value $S_i/R$. For $i<j$ the pair's
intersection and switching guarantee are

$$
 a_{ij}=\frac{p_j-p_i}{d_j-d_i},\quad
 t_{ij}=p_i-d_i a_{ij},\quad
 e_{ij}=\frac{a_{ij}}{U_{\rm full}(t_{ij})}.
$$

$e_{ij}$ is the largest threshold at which their good intervals overlap
**at the crossing**. If all path edges meet $r$, the intervals cover
the domain from the initial price zero to the last tier's peak. Even
crossings out of order suffice for connectivity. Conversely the actual
active chain of any feasible menu has all these guarantees. Therefore
the optimal bottleneck with at most $k$ nodes is the last component of

$$
 Z_1(j)=S_j/R,\qquad
 Z_k(j)=\max\left(Z_{k-1}(j),\
 \max_{i<j}\min(Z_{k-1}(i),e_{ij})\right).
$$

For the tie-break or requested floor $r$, a second DP maximizes summed
edge credit on feasible **concave** paths. Its state remembers the last
edge, since an incoming slope must be at least the new slope. At each
middle point, sort incoming histories and outgoing transitions by slope
and scan compatible prefix maxima. An admissible path is an effective
menu; every feasible menu's active chain appears. A zero requirement
reduces to ordinary sparse tier selection. Current implementation costs
$O(k m^2\log(m+1))$ time after sorting (value at each intersection
uses binary search in the full menu's switching prices), and
$O(km^2)$ memory including reconstruction. It uses double precision and
a $10^{-13}$ relative tie convention, then recomputes the achieved
guarantee directly on the returned menu.

A distinct-model cap is available in both calls through `max_models`
and `model_by_label`. Use the same first-omission branching as in §4,
with two changes. Preserve all original tiers inside each eligible model
until the node's row relaxation (even a hidden tier can improve the
minimum), and always score the relaxation against the **original**
reference, not the current branch. Optimize the lexicographic pair
$(\min(\rho,r), I)$ with $r=1$ for maximum uniform retention or
the requested guard for constrained SPI. If the branch's highest
quality falls short of the target's peak, its uniform ratio is zero
and only its SPI still matters. Otherwise solve the widest-path problem
above against the original reference. When this relaxation meets the
identity budget, its value is attainable; when no allowed menu reaches
$r$, the best first coordinate reports the true feasibility threshold.
Identity-capped cases retain the exponential worst case from §4.

## 6. Empirical interpretation and reproducibility

Use `sparse_study.run(market, destination)` on [the priced ledger](../../results/market/rows.csv).
The [result](../../results/market/sparse.csv) separates channel, task panel,
plan and restriction. `scope=all` is the full homogeneous market shelf.
Subsets include the GPT-6.2 pair, provider-specific API and recorded-price
cases, and models marked open weight. Different cost channels stay
separate. As with other market tables, a weekly score for a subscription
uses the actual modeled seat; the direct API examples use the reference
monthly cash outlay divided by 4.348125. Data without one common
limiting meter belong to the multi-resource solver. Partial-credit
scores stay labeled and use reward rather than literal delivery units.

* `spi` is exact for the indicated row/model caps, `retention` is its
  fraction of full SPI, and `guarantee` the analytic integrated lower
  bound. `uniform_retention` is the worst ratio for that same selected
  menu. `uniform_floor` and `uniform_penalty` witness that ratio.
* `ranked_spi` selects the top standalone groups then top single-row
  scores when the corresponding caps apply. `greedy_spi` adds the largest
  incremental gain at each step. For both caps it reoptimizes the tier
  limit inside each trial activation. With a redundant model constraint
  it uses the tier algorithm. `states` counts actual search nodes.
* `robust_retention` and `robust_spi` report the alternative maximum
  uniform guarantee and resulting integrated score under the same caps.
  The two selected lists are `selected_rows` and `robust_rows`.
  Unset caps and inapplicable diagnostics appear as blank fields.
  Counts sweep through full hull size or two choices, whichever is
  greater, up to available options. Cases with sufficient choice also
  include a joint limit of three rows and two distinct models.

### Reading the matched-shelf comparison

The [summary](../../results/market/sparse_summary.csv) holds the sample
fixed across one, two and three slots. It includes all single-meter
binary shelves in the direct API and subscription ledgers with **at least
three efficient tiers**. The first unit gives each shelf equal weight.
The second groups nominally different plans with the same shape:
same panel, channel, model and effort labels, pass rates and relative
debits after dividing by the smallest debit and rounding to eight
significant figures. This prevents a long ladder of proportional
subscription tiers from repeating the same decision. The pooled
columns summarize relative performance, not raw SPI across workloads.
Strict losses for ranked and greedy baselines allow a relative
`1e-10` margin for numerical ties. A zero uniform guarantee means some
feasible quality requirement has zero deliverable work under the chosen
menu; it does not mean typical observed quality was zero.

### A ten-row decision that changes with the objective

AA Terminal-Bench 4.1 on GPT-6.2 Sol and Astra only. These are estimated
long-run productive capacities under the [matched workload assumption](../experiments/saturation-results.md),
not throughput tests on a paid seat. S and A denote Sol and Astra.

| Plus tier cap | SPI-optimal rows | SPI | Integrated retained | Uniform retained | Best possible uniform |
|---:|---|---:|---:|---:|---:|
| 1 | S High | 20.4880 | 85.98% | 0% | 15.87% |
| 2 | S Low, S High | 23.7252 | 99.56% | 0% | 69.65% |
| 3 | S Low, S High, A XHigh | 23.8243 | 99.98% | 83.94% | 83.94% |
| 4 | Add S Max | 23.8289 | 100% | 100% | 100% |

At two slots, ranking single scores would keep Sol High and Medium:
20.8370 instead of 23.7252. Low is a better complement to High. Yet
the SPI-optimal pair cannot reach an average quality above 58.08%.
Protecting *all* feasible quality targets instead keeps Sol High and
Astra XHigh, scoring 20.5872 (86.40% integrated). The highest guarantee
available at one slot always uses the highest-quality tier with the
largest throughput at that quality.

At three slots both objectives retain Sol Low, Sol High and Astra XHigh.
For Plus, the worst case is $q=119/198$ or $\lambda=1.27583$: weekly
passes at that floor fall from 21.7445 to 18.2534. Under direct API
pricing, the same three tiers retain **99.65% uniformly** and
99.99998% of SPI. The billing channel changed the importance of a
thin slice of the frontier much more than the integrated score indicated.
These numbers apply to this particular gauge, task distribution and
configuration menu. Empirical estimates near a switching point warrant
remeasurement before making a fine-grained deployment choice.

### Measured path computation

Python 3.14.7 on Windows, 2026-12-17. On the original 180 [saturated study](../../results/baseline/saturation/saturation_shortlist.csv)
panel-plan menus (maximum 10 efficient points), computing all row-count
optima from already projected vertices took 1.73 ms per complete batch
instead of 2.73 ms for the previous quadratic-per-layer implementation.
The re-exported CSV was byte-identical. Median of seven `timeit` runs,
100 whole batches per run, excluding loading and projection. For a
synthetic all-efficient chain $p_i=i/n,d_i=p_i^2$ and $k=6$, the
corresponding times were 0.068 vs 0.160 ms at $n=15$, 0.362 vs 2.051 ms
at 60, and 2.562 vs 48.222 ms at 300, with respectively 20, 5 and 1
batch per timing run. The two implementations returned identical paths
on each. These stress rows illustrate search cost rather than estimated
market performance. The [finite-case tests](../../tests/planning/test_sparse_spi.py)
also compare against all subsets with independent integration over every
pairwise price crossing and against hard-floor searches.
