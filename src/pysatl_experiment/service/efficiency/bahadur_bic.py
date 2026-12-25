"""Bahadur efficiency estimation using binomial likelihood and BIC."""

from collections.abc import Sequence

import numpy as np
from scipy.optimize import brentq, minimize


def fit_bahadur_bic(
    sizes: Sequence[int],
    counts: Sequence[int],
    m0: int,
) -> tuple[float, str]:
    """Estimate the Bahadur slope and select a model using BIC."""
    slope, model, _ = fit_bahadur_with_se(
        sizes,
        counts,
        m0,
    )

    return slope, model


def fit_bahadur_with_se(
    sizes: Sequence[int],
    counts: Sequence[int],
    m0: int,
    *,
    two_sided: bool = False,
) -> tuple[float, str, float | None]:
    """Estimate the Bahadur slope, select a model and calculate SE."""
    if len(sizes) != len(counts):
        raise ValueError("Provide one count per sample size.")
    if type(m0) is not int or m0 <= 0:
        raise ValueError("M0 must be a positive integer.")
    if any(not _integer(n) or n <= 0 for n in sizes) or len(set(sizes)) != len(sizes):
        raise ValueError("Sample sizes must be distinct positive integers.")
    if any(not _integer(k) or not 0 <= k <= m0 for k in counts):
        raise ValueError("Exceedance counts must be integers between 0 and M0.")

    factor = 4 if two_sided else 2
    pairs = sorted((int(n), int(k)) for n, k in zip(sizes, counts, strict=True) if factor * int(k) <= m0)
    if len(pairs) < 5 or sum(k > 0 for _, k in pairs) < 3:
        raise ValueError("At least five tail points and three positive exceedance counts are required.")

    # At b=0 the fitted probability is pooled. The sign of the linear
    # profile derivative is exact, even for large sample sizes and counts.
    count_sum = sum(k for _, k in pairs)
    cross = len(pairs) * sum(n * k for n, k in pairs) - sum(n for n, _ in pairs) * count_sum
    minimum = pairs[0][0]
    span = pairs[-1][0] - minimum
    total = m0 * len(pairs)
    counts_array = np.asarray([k for _, k in pairs], dtype=float)
    x = np.asarray([(n - minimum) / minimum for n, _ in pairs])
    log_x = np.log1p(x)
    # Normalize columns before checking KKT conditions. Rescale only after BIC.
    linear_column = x / x[-1]
    log_column = log_x / log_x[-1]
    exponential = x - log_x
    small = x < 1e-4
    t = x[small]
    exponential[small] = t**2 * (0.5 - t / 3 + t**2 / 4 - t**3 / 5)
    exp_column = exponential / exponential[-1]

    linear_design = np.column_stack((np.ones_like(x), linear_column))
    log_design = np.column_stack((np.ones_like(x), exp_column, log_column))
    pooled = count_sum / total
    linear_score = cross / (len(pairs) * span * (1 - pooled))
    linear = _profile_fit(linear_column, counts_array, m0, pooled, linear_score)

    # On the logarithmic model's b=0 face, optimize intercept and log term.
    # Both free scores vanish unless the log coefficient itself is at zero.
    centered = np.asarray([(len(pairs) * k - count_sum) / len(pairs) for _, k in pairs])
    log_score = float(log_column @ centered) / (1 - pooled)
    intercept, coefficient = _profile_fit(log_column, counts_array, m0, pooled, log_score)
    logarithmic = np.array([intercept, 0.0, coefficient])
    gradient = log_design.T @ _score(log_design @ logarithmic, counts_array, m0)
    # Columns lie in [0, 1]. Allow roundoff relative to the number of events.
    if gradient[1] < -64 * np.finfo(float).eps * count_sum:
        logarithmic = _fit_log_model(log_design, counts_array, m0, logarithmic)

    def bic(design: np.ndarray, params: np.ndarray) -> float:
        """Keep the full model penalty even when a coefficient is zero."""
        return float(2 * _loss(design @ params, counts_array, m0) + len(params) * np.log(total))

    if bic(log_design, logarithmic) < bic(linear_design, linear):
        model, params, design = "log", logarithmic, log_design
        scale = 2.0 / minimum / exponential[-1]
    else:
        model, params, design = "linear", linear, linear_design
        scale = 2.0 / span

    if params[1] == 0:
        return 0.0, model, None

    slope = float(scale * params[1])
    z = design @ params

    weights = m0 * np.exp(-z) / (-np.expm1(-z))

    information = design.T @ (weights[:, None] * design)

    if np.any(params == 0) or np.linalg.matrix_rank(information) < len(params):
        return slope, model, None

    covariance = np.linalg.inv(information)

    std_error = float(scale * np.sqrt(covariance[1, 1]))

    return slope, model, std_error


def _integer(value: int) -> bool:
    """Accept integer-valued observations without rounding them through float64."""
    return isinstance(value, (int, np.integer)) or (
        isinstance(value, (float, np.floating)) and np.isfinite(value) and value.is_integer()
    )


def _score(z: np.ndarray, counts: np.ndarray, trials: int) -> np.ndarray:
    """Differentiate the negative binomial log likelihood with respect to z."""
    return (counts - trials * np.exp(-z)) / (-np.expm1(-z))


def _loss(z: np.ndarray, counts: np.ndarray, trials: int) -> float:
    """Evaluate the negative log likelihood without parameter-independent terms."""
    return float(counts @ z - (trials - counts) @ np.log(-np.expm1(-z)))


def _profile_fit(
    column: np.ndarray, counts: np.ndarray, trials: int, pooled: float, initial_score: float
) -> np.ndarray:
    """Minimize a convex two-parameter model with a nonnegative coefficient."""
    base = -np.log(pooled)
    if initial_score >= 0:
        return np.array([base, 0.0])

    # Evaluate changes from the pooled score with expm1. This preserves tiny
    # departures from a flat curve even when base + change rounds to base.
    weights = (trials - counts) * pooled / (1 - pooled)

    def profile(coefficient: float) -> tuple[float, float]:
        if coefficient == 0:
            return base, initial_score
        scaled = coefficient * column

        def score_change(offset: float) -> np.ndarray:
            delta = offset + scaled
            return weights * (-np.expm1(-delta)) / (-np.expm1(-(base + delta)))

        # At offset 0 every predictor has increased. At -coefficient
        # every predictor has decreased. Keep the intercept positive.
        def intercept_score(change: float) -> float:
            return float(score_change(change).sum())

        offset = brentq(
            intercept_score,
            max(-coefficient, 1e-10 - base),
            0.0,
            xtol=np.finfo(float).tiny,
        )
        intercept = base + offset
        if coefficient > 1:
            # For steep decay, summing the actual scores avoids subtracting
            # almost equal large terms when very few exceedances remain.
            return intercept, float(column @ _score(intercept + scaled, counts, trials))
        return intercept, initial_score + float(column @ score_change(offset))

    def slope_score(value: float) -> float:
        return profile(value)[1]

    upper = 1.0
    while slope_score(upper) < 0:
        upper *= 2
        if not np.isfinite(upper):
            raise ArithmeticError("Could not bracket the Bahadur coefficient.")
    coefficient = brentq(slope_score, 0.0, upper, xtol=np.finfo(float).tiny)
    return np.array([profile(coefficient)[0], coefficient])


def _fit_log_model(design: np.ndarray, counts: np.ndarray, trials: int, initial: np.ndarray) -> np.ndarray:
    """Fit the full log model when the restricted solution violates KKT."""
    events = counts.sum()

    def objective(params: np.ndarray) -> tuple[float, np.ndarray]:
        z = design @ params
        return _loss(z, counts, trials) / events, design.T @ _score(z, counts, trials) / events

    result = minimize(
        objective,
        initial,
        jac=True,
        method="L-BFGS-B",
        bounds=[(1e-10, None), (0, None), (0, None)],
        options={"maxiter": 600, "maxls": 60, "ftol": 1e-15, "gtol": 1e-12},
    )
    gradient = result.jac.copy()
    gradient[(result.x == 0) & (gradient > 0)] = 0
    if not result.success or not np.isfinite(result.fun) or not np.all(abs(gradient) <= 2e-6):
        raise ArithmeticError("Bahadur model failed to converge.")
    return np.asarray(result.x)
