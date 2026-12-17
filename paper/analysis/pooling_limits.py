# /// script
# requires-python = ">=3.14"
# dependencies = ["scipy==1.18.1"]
# ///
"""Sharp pooling premia and an independent quality-floor integral.

Run with no arguments for the paper's edge counts, or give one or more
positive integers, e.g. python pooling_limits.py 2 3 4 8. The function
premium(h) returns max A_pool/I - 1 for h positive frontier edges.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from functools import cache
from math import cos, exp, expm1, fsum, log, pi, sin, sinh, tanh

from scipy.optimize import brentq

DEFAULT_EDGES: tuple[int, ...] = (2, 3, 4, 8, 10, 100, 500)


@dataclass(frozen=True, slots=True)
class Step:
    """One Bellman transition, in backward order from the last edge."""

    before: float
    after: float
    log_ratio: float

    def mirror(self, beta: float) -> Step:
        return Step(beta - self.after, beta - self.before, self.log_ratio)

    def slope_fraction(self, beta: float) -> float:
        """Slope of this output edge divided by its entering mean yield."""
        t: float = self.log_ratio
        c: float = self.before
        return (0.5 * t - c * expm1(-t)) / _denominator(beta, c, t)


def _denominator(beta: float, c: float, t: float) -> float:
    return t + (beta - c) * expm1(t) - c * expm1(-t)


def _stationary_gain_over_x(beta: float, x: float) -> float:
    offset: float = x / tanh(x) - 1.0
    return offset / (2.0 * offset + 1.0 + beta)


def _advance(beta: float, c: float) -> Step:
    """At the unique maximizing x, the gain equals its stationary formula."""

    def gap(x: float) -> float:
        if x == 0.0:
            return (1.0 - 4.0 * c * (beta - c)) / (2.0 * (1.0 + beta))
        gain: float = (x * x - 4.0 * c * (beta - c) * sinh(x) ** 2) / (
            _denominator(beta, c, 2.0 * x)
        )
        return gain / x - _stationary_gain_over_x(beta, x)

    # Symmetry restricts c to [0,beta/2]. For beta >= 1/4 at x=4 the
    # gain/x is at most 32/(exp(8)-1), below the stationary expression.
    x: float = float(brentq(gap, 0.0, 4.0, xtol=2.0e-15))
    gain: float = x * _stationary_gain_over_x(beta, x)
    return Step(c, c + gain, 2.0 * x)


def _midpoint_residual(beta: float, h: int) -> float:
    """Shoot to the midpoint; reflected coefficients must sum to beta."""
    c: float = 0.0
    remaining: int = (h - 1) // 2
    while remaining > 0:
        c = _advance(beta, c).after
        remaining -= 1
        if 2.0 * c >= beta:
            # At an earlier midpoint the residual is still strictly positive:
            # extrapolate the positive central increment for a continuous sign test.
            count: int = 2 * remaining + int(h % 2 == 0)
            if count:
                c += 0.5 * count * (_advance(beta, beta / 2.0).after - beta / 2.0)
            return 2.0 * c - beta
    if h % 2:
        return 2.0 * c - beta
    return c + _advance(beta, c).after - beta


def range_limit(kappa: float) -> float:
    """Sharp relative premium when the peak-to-RMS range is bounded.

    Inverting log(kappa) keeps the kernel on a finite scale. For a finite
    binary64 input, pi/1024 is already below the smallest solution.
    """
    if kappa <= 1.0:
        return 0.0

    def cap_ratio(theta: float) -> float:
        s: float = sin(theta)
        return 4 * s * s / (3 + (pi - 3 * theta) / (s * cos(theta)))

    def residual(theta: float) -> float:
        u: float = pi - 3 * theta
        return u * cos(theta) / sin(theta) + 0.5 * log(cap_ratio(theta)) - log(kappa)

    theta: float = float(brentq(residual, pi / 1024, pi / 3, xtol=2e-15))
    return max(0.0, cos(2 * theta) + cap_ratio(theta) / 2)


@cache
def premium(h: int) -> float:
    """Return the largest relative premium with h positive edges."""
    if h < 1:
        raise ValueError(f"Expected a positive edge count, received {h}")
    if h == 1:
        return 0.0
    # beta_2 = W(1/e) > 1/4 and the sequence increases strictly to one.
    return float(brentq(_midpoint_residual, 0.25, 1.0, args=(h,), xtol=2.0e-15))


def _output_steps(h: int, beta: float) -> list[Step]:
    """Recover the h-1 edges that follow the initial unit edge."""
    c: float = 0.0
    half: list[Step] = []
    step: Step
    for _ in range(h // 2):
        step = _advance(beta, c)
        half.append(step)
        c = step.after
    return [step.mirror(beta) for step in half[: (h - 1) // 2]] + half[::-1]


def staircase(h: int) -> list[tuple[float, float]]:
    """Return (right endpoint volume, marginal yield), starting at (1,1)."""
    beta: float = premium(h)
    volume: float = 1.0
    successes: float = 1.0
    out: list[tuple[float, float]] = [(volume, successes)]
    step: Step
    for step in _output_steps(h, beta):
        slope: float = step.slope_fraction(beta) * successes / volume
        successes += slope * volume * expm1(step.log_ratio)
        volume *= exp(step.log_ratio)
        out.append((volume, slope))
    return out


def floor_integral_check(h: int, beta: float) -> float:
    """Evaluate the recovered menu by integrating F(q), without Bellman values.

    On an edge S=mN+b between consecutive means p and p', F(q)=bq/(q-m)
    for p'<=q<=p. Its integral is b*(p-p'+m*log((p-m)/(p'-m))).
    Below the final mean, F is constant and contributes the last solo SPI.
    Use dimensionless increments relative to the entering solo SPI N*p^2
    so even extreme endpoint volumes need not be represented explicitly.
    """
    solo: float = 1.0
    floor_areas: list[float] = []
    energy: list[float] = [solo]
    step: Step
    for step in _output_steps(h, beta):
        t: float = step.log_ratio
        u: float = step.slope_fraction(beta)
        mean_drop: float = -(1.0 - u) * expm1(-t)
        floor_areas.append(solo * (1.0 - u) * (mean_drop + u * t))
        energy.append(solo * u * u * expm1(t))
        solo *= exp(t) * (1.0 - mean_drop) ** 2
    floor_areas.append(solo)
    return fsum(floor_areas) / fsum(energy) - 1.0


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("h", type=int, nargs="*", default=DEFAULT_EDGES)
    args: argparse.Namespace = parser.parse_args()
    print("     h       sharp beta_h     integral check       abs error    h(1-beta_h)")
    h: int
    for h in args.h:
        if h < 1:
            parser.error(f"Expected a positive edge count, received {h}")
        beta: float = premium(h)
        check: float = floor_integral_check(h, beta)
        print(
            f"{h:6d}  {beta:17.13f}  {check:17.13f}  "
            f"{abs(beta - check):14.3g}  {h * (1.0 - beta):13.7f}"
        )


if __name__ == "__main__":
    main()
