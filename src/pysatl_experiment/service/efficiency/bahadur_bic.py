"""Bahadur efficiency estimation using binomial likelihood and BIC."""

from collections.abc import Sequence

import numpy as np
from scipy.optimize import minimize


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
    n = np.asarray(sizes, dtype=float)
    k = np.asarray(counts, dtype=float)

    if n.ndim != 1 or n.shape != k.shape:
        raise ValueError("Provide one count per sample size.")

    if type(m0) is not int or m0 <= 0:
        raise ValueError("M0 must be a positive integer.")

    if not np.isfinite(n).all() or (n <= 0).any() or (n % 1).any() or len(set(n)) != len(n):
        raise ValueError("Sample sizes must be distinct positive integers.")

    if not np.isfinite(k).all() or (k % 1).any() or (k < 0).any() or (k > m0).any():
        raise ValueError("Exceedance counts must be integers between 0 and M0.")

    mask = (4 if two_sided else 2) * k <= m0

    n = n[mask]
    k = k[mask]

    if len(n) < 5 or np.count_nonzero(k) < 3:
        raise ValueError("At least five tail points and three positive exceedance counts are required.")

    x = n / n.min() - 1
    log_x = np.log1p(x)

    total = m0 * len(n)

    def fit(*columns: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
        """Fit one model using maximum likelihood."""
        design = np.column_stack((np.ones_like(x), *columns))

        def negative_log_likelihood(params: np.ndarray) -> tuple[float, np.ndarray]:
            """Compute the negative log-likelihood and its gradient."""
            z = design @ params

            q = -np.expm1(-z)

            value = (k @ z - (m0 - k) @ np.log(q)) / total

            gradient = (design.T @ ((k - m0 * np.exp(-z)) / q)) / total

            return value, gradient

        initial = [max(0.01, np.log(m0 / max(1, k[n.argmin()])))] + [1.0] * len(columns)

        bounds = [(1e-10, None)] + [(0, None)] * len(columns)

        result = minimize(
            negative_log_likelihood,
            initial,
            jac=True,
            method="L-BFGS-B",
            bounds=bounds,
            options={
                "maxiter": 600,
                "maxls": 60,
                "ftol": 1e-15,
                "gtol": 1e-12,
            },
        )

        gradient = result.jac.copy()

        gradient[(result.x < 1e-8) & (gradient > 0)] = 0

        if not result.success or not np.isfinite(result.fun) or not np.all(abs(gradient) <= 2e-6):
            raise ArithmeticError("Bahadur model failed to converge.")

        bic = 2 * total * result.fun + len(initial) * np.log(total)

        return bic, result.x, design

    linear = fit(x)

    logarithmic = fit(x - log_x, log_x)

    if logarithmic[0] < linear[0]:
        selected = logarithmic
        model = "log"
    else:
        selected = linear
        model = "linear"

    _, params, design = selected

    scale = 2.0 / n.min()

    slope = float(scale * params[1])

    if slope <= 1e-12:
        raise ValueError("Slope estimate is on the boundary.")

    z = design @ params

    weights = m0 * np.exp(-z) / (-np.expm1(-z))

    information = design.T @ (weights[:, None] * design)

    if np.any(params <= 1e-10) or np.linalg.matrix_rank(information) < len(params):
        return slope, model, None

    covariance = np.linalg.inv(information)

    std_error = float(scale * np.sqrt(covariance[1, 1]))

    return slope, model, std_error
