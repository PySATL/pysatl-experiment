"""Construct midpoint quantile samples under the alternative."""

from collections.abc import Callable
from typing import Any

import numpy as np
from pysatl_criterion.generator import generators as g
from pysatl_criterion.generator.model import AbstractRVSGenerator
from scipy import stats as s
from scipy.special import ndtr, ndtri

from pysatl_experiment.types.sample import Sample


laws: dict[type, Callable[[Any], Any]] = {
    g.NormalGenerator: lambda x: s.norm(x.mean, np.sqrt(x.var)),
    g.LognormGenerator: lambda x: s.lognorm(x.s, scale=np.exp(x.mu)),
    g.TruncnormGenerator: lambda x: s.truncnorm(x.a, x.b, loc=x.mean, scale=np.sqrt(x.var)),
    g.UniformGenerator: lambda x: s.uniform(x.a, x.b - x.a),
    g.BetaRVSGenerator: lambda x: s.beta(x.a, x.b),
    g.ExponentialGenerator: lambda x: s.expon(scale=1 / x.lam),
    g.GammaGenerator: lambda x: s.gamma(x.alfa, scale=1 / x.beta),
    g.WeibullGenerator: lambda x: s.weibull_min(x.shape, scale=x.scale),
    g.ExponentiatedWeibullGenerator: lambda x: s.exponweib(x.exponent, x.shape, scale=x.scale),
    g.LogLogisticGenerator: lambda x: s.fisk(x.beta, scale=x.alpha),
    g.InverseGammaGenerator: lambda x: s.invgamma(x.alpha, scale=x.beta),
    g.ParetoGenerator: lambda x: s.pareto(x.shape, scale=x.scale),
    g.HyperbolicGenerator: lambda x: s.genhyperbolic(1, x.alpha * x.delta, x.beta * x.delta, loc=x.mu, scale=x.delta),
    g.CauchyRVSGenerator: lambda x: s.cauchy(x.t, x.s),
    g.LaplaceRVSGenerator: lambda x: s.laplace(x.t, x.s),
    g.LogisticRVSGenerator: lambda x: s.logistic(x.t, x.s),
    g.TRVSGenerator: lambda x: s.t(x.df, loc=x.loc, scale=x.scale),
    g.TukeyRVSGenerator: lambda x: s.tukeylambda(x.lam),
    g.Chi2Generator: lambda x: s.chi2(x.df),
    g.GumbelGenerator: lambda x: s.gumbel_r(x.mu, x.beta),
    g.InvGaussGenerator: lambda x: s.invgauss(x.mu, scale=x.lam),
    g.RiceGenerator: lambda x: s.rice(x.nu, scale=x.sigma),
    g.GompertzGenerator: lambda x: s.gompertz(x.eta, scale=x.b),
}


def quantiles(x: AbstractRVSGenerator, n: int) -> Sample:
    """Evaluate the generator's inverse CDF at the n midpoint probabilities."""
    if n < 1:
        raise ValueError("Sample size must be positive")
    cls = type(x)
    u = (np.arange(n) + 0.5) / n
    if cls in laws:
        y = laws[cls](x).ppf(u)
    elif isinstance(x, (g.LoConNormGenerator, g.ScConNormGenerator, g.MixConNormGenerator)):
        a, b = getattr(x, "a", 0), getattr(x, "b", 1)
        if b <= 0 or not 0 <= x.p <= 1:
            raise ValueError("Invalid mixture")
        z = ndtri(u)
        lo, hi = np.minimum(z, a + b * z), np.maximum(z, a + b * z)
        for _ in range(60):
            mid = (lo + hi) / 2
            less = x.p * ndtr((mid - a) / b) + (1 - x.p) * ndtr(mid) < u
            lo, hi = np.where(less, mid, lo), np.where(less, hi, mid)
        y = (lo + hi) / 2
    else:
        raise ValueError(f"No quantiles for {cls}")
    if not np.isfinite(y).all():
        raise ValueError("Invalid quantiles")
    return Sample(np.asarray(y, dtype=np.float64))
