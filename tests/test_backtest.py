import numpy as np

from flair import backtest


def test_origins_cover_the_last_year_and_never_run_past_the_data():
    n = 308
    found = backtest.origins(n)
    assert found[0] == n - 52 and len(found) == 12
    assert all(origin + backtest.HORIZON <= n for origin in found)


def test_pinball_is_zero_on_a_perfect_forecast_and_grows_with_the_miss():
    levels = np.array([0.1, 0.5, 0.9])
    actual = np.array([10.0, 20.0])
    perfect = np.repeat(actual[:, None], 3, axis=1)
    assert backtest.pinball(actual, perfect, levels) == 0.0
    assert backtest.pinball(actual, perfect + 5, levels) < backtest.pinball(actual, perfect + 10, levels)


def test_verdict_follows_the_preregistered_rule():
    assert backtest.verdict(0.76, 0.88) == "Timestral meilleur"
    assert backtest.verdict(0.76, 1.00) == "Pas de différence"
    assert backtest.verdict(0.76, 1.10) == "Timestral moins bon"
