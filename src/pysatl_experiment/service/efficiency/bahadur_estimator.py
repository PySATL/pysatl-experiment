"""Estimate the Bahadur slope from the observed tail counts."""

from pysatl_experiment.service.efficiency.bahadur_bic import fit_bahadur_with_se
from pysatl_experiment.types.efficiency.bahadur_estimate import BahadurEstimate
from pysatl_experiment.types.efficiency.p_value_point import PValuePoint


class BahadurEstimator:
    """Select a binomial model and estimate twice the coefficient of sample size."""

    def estimate(self, points: tuple[PValuePoint, ...]) -> BahadurEstimate:
        """Return the fitted slope and the conditional Wald interval when estimable."""
        if not points or len({(p.samples_count, p.tail) for p in points}) != 1:
            raise ValueError("Expected one tail and one trial count across all sample sizes")
        slope, model, se = fit_bahadur_with_se(
            [p.sample_size for p in points],
            [p.exceedance_count for p in points],
            points[0].samples_count,
            two_sided=points[0].tail == "two_tailed",
        )
        interval = None if se is None else (slope - 1.96 * se, slope + 1.96 * se)
        return BahadurEstimate(slope, se, interval, model, points)
