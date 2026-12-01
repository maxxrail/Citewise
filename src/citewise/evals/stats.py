"""Small, dependency-light statistics for evals: rank correlation, chance-corrected
agreement, percentiles and a paired bootstrap. numpy only; seeded, so reports are stable."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


def _ranks(x: Sequence[float]) -> np.ndarray:
    """Average ranks (ties share the mean of their positions), 1-based."""
    a = np.asarray(x, dtype=float)
    order = a.argsort(kind="mergesort")
    ranks = np.empty(len(a), dtype=float)
    ranks[order] = np.arange(1, len(a) + 1)
    for v in np.unique(a):
        tie = a == v
        if tie.sum() > 1:
            ranks[tie] = ranks[tie].mean()
    return ranks


def spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Spearman's rho (Pearson on average ranks). None if undefined (n<3 or constant)."""
    if len(x) != len(y):
        raise ValueError("spearman: x and y differ in length")
    if len(x) < 3:
        return None
    rx, ry = _ranks(x), _ranks(y)
    if rx.std() == 0 or ry.std() == 0:
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


def cohen_kappa(a: Sequence[object], b: Sequence[object]) -> float | None:
    """Cohen's kappa for two raters over the same items. None if undefined (no items, or
    chance agreement is 1, e.g. both raters gave one label to everything)."""
    if len(a) != len(b):
        raise ValueError("cohen_kappa: raters differ in length")
    n = len(a)
    if n == 0:
        return None
    labels = sorted({*a, *b}, key=str)
    po = sum(1 for x, y in zip(a, b, strict=True) if x == y) / n
    pe = sum((list(a).count(lab) / n) * (list(b).count(lab) / n) for lab in labels)
    if pe >= 1.0:
        return None
    return float((po - pe) / (1 - pe))


def percentile(values: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile (q in 0-100); 0.0 for no values."""
    return float(np.percentile(np.asarray(values, dtype=float), q)) if len(values) else 0.0


MIN_PAIRS = 8  # below this, no verdict: the sign-flip test can't reach p < 0.05 anyway


@dataclass(frozen=True)
class PairedBootstrap:
    mean_diff: float  # mean(b - a)
    ci_low: float  # 95% percentile-bootstrap interval on mean(b - a)
    ci_high: float
    p_value: float  # two-sided paired sign-flip permutation test
    n: int
    resamples: int

    @property
    def significant(self) -> bool:
        """Both the permutation test and the bootstrap CI must agree. The CI alone is
        anti-conservative at small n (three identical differences give a zero-width CI)."""
        if self.n < MIN_PAIRS:
            return False
        return self.p_value < 0.05 and (self.ci_low > 0 or self.ci_high < 0)

    def note(self, metric: str, a: str, b: str) -> str:
        if self.n < MIN_PAIRS:
            return (
                f"{metric}: mean difference {b} - {a} = {self.mean_diff:+.3f} on {self.n} paired "
                f"cases: too few (< {MIN_PAIRS}) for a significance verdict."
            )
        verdict = (
            f"{b} is {'better' if self.mean_diff > 0 else 'worse'} than {a}"
            if self.significant
            else f"no significant difference between {b} and {a}"
        )
        return (
            f"{metric}: mean difference {b} - {a} = {self.mean_diff:+.3f} "
            f"(95% bootstrap CI {self.ci_low:+.3f} to {self.ci_high:+.3f}; sign-flip "
            f"permutation p={self.p_value:.3f}; n={self.n}): {verdict}."
        )


def sign_flip_p(
    d: np.ndarray, *, max_exact: int = 16, samples: int = 20_000, seed: int = 0
) -> float:
    """Two-sided paired permutation test: under H0 each difference is equally likely to
    have either sign. Exact enumeration over the non-zero differences when there are at
    most `max_exact`; Monte Carlo above that. Zero differences carry no sign information."""
    nz = d[d != 0]
    k = len(nz)
    if k == 0:
        return 1.0
    observed = abs(nz.mean()) * k  # compare sums: same ordering, fewer divisions
    if k <= max_exact:
        signs = ((np.arange(2**k)[:, None] >> np.arange(k)) & 1) * 2 - 1
    else:
        signs = np.random.default_rng(seed).choice([-1, 1], size=(samples, k))
    sums = np.abs(signs @ nz)
    return float(np.mean(sums >= observed - 1e-12))


def paired_bootstrap(
    a: Sequence[float], b: Sequence[float], *, resamples: int = 10_000, seed: int = 0
) -> PairedBootstrap:
    """Bootstrap CI over cases (not scores), so per-case difficulty is paired out, and a
    sign-flip permutation p-value."""
    if len(a) != len(b):
        raise ValueError("paired_bootstrap: variants scored different cases")
    d = np.asarray(b, dtype=float) - np.asarray(a, dtype=float)
    n = len(d)
    if n == 0:
        return PairedBootstrap(0.0, 0.0, 0.0, 1.0, 0, resamples)
    rng = np.random.default_rng(seed)
    means = d[rng.integers(0, n, size=(resamples, n))].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return PairedBootstrap(
        float(d.mean()), float(lo), float(hi), sign_flip_p(d, seed=seed), n, resamples
    )
