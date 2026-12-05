import numpy as np

from flair import calibrated


class Low:
    """Un faux Timestral qui prévoit toujours 20 % trop bas, avec une fourchette étroite."""
    model = "faux"

    def forecast(self, series, horizon):
        class Out:
            def __init__(self, base):
                self.base = base
                self.model = "faux"

            def q(self, level):
                factor = {0.1: 0.76, 0.5: 0.8, 0.9: 0.84}[level]
                return np.repeat((self.base * factor)[:, None], horizon, axis=1)

        return Out(np.array([np.mean(s[-8:]) for s in series]))


def test_correction_takes_bias_from_recent_windows_and_bounds_from_all():
    ratios = np.array([1.2] * 6 + [1.0] * 13)
    bias, low, high = calibrated.correction(ratios)
    assert bias == 1.2
    assert low == 1.0 / 1.2 and high == 1.0                      # 2e et 18e plus petits des rapports corrigés


def test_correction_is_bounded_and_refuses_too_little_history():
    assert calibrated.correction(np.array([3.0] * 19))[0] == calibrated.BIAS_MAX
    assert calibrated.correction(np.array([1.0] * 5 + [np.nan] * 14)) is None


def test_recalibration_removes_a_constant_bias_and_never_looks_ahead():
    rng = np.random.default_rng(0)
    values = 50 + rng.normal(0, 2, 300)
    matrix = np.array([values])
    found = calibrated.totals(Low(), matrix, origin=250)
    actual = matrix[0, 250:258].sum()
    assert abs(found.raw_median[0] - actual) / actual > 0.15       # le brut est 20 % trop bas
    assert abs(found.median[0] - actual) / actual < 0.05           # le recalé retombe juste
    assert found.q10[0] < actual < found.q90[0]
    changed = matrix.copy()
    changed[0, 250:] = 9999                                        # le futur ne doit rien changer
    again = calibrated.totals(Low(), changed, origin=250)
    assert again.median[0] == found.median[0] and again.q90[0] == found.q90[0]
