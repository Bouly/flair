import numpy as np

from flair import baselines
from flair.grid import from_month, interpolate, monthly_grid, to_month
from flair.synth import simulate


def test_month_round_trip():
    assert from_month(to_month("2026-12-05")) == "2026-12"


def test_monthly_grid_averages_a_month_and_leaves_gaps():
    grid = monthly_grid([10, 10, 13], [4.0, 5.0, 3.0], start=10, end=14)
    assert grid[0] == 4.5
    assert np.isnan(grid[1]) and np.isnan(grid[2]) and np.isnan(grid[4])
    assert grid[3] == 3.0


def test_interpolate_fills_inside_and_carries_last_value_but_invents_no_past():
    out = interpolate(np.array([np.nan, 4.0, np.nan, 5.0, np.nan]))
    assert np.isnan(out[0])
    assert list(out[1:]) == [4.0, 4.5, 5.0, 5.0]


def test_baselines_never_read_after_asof():
    months, weights = [0, 6, 12, 18], [5.0, 5.0, 5.0, 1.0]
    assert list(baselines.last_value(months, weights, asof=12, horizon=2)) == [5.0, 5.0]
    assert np.allclose(baselines.linear_trend(months, weights, asof=12, horizon=2), 5.0)


def test_treats_rule_fires_on_senior_cat_losing_ten_percent():
    birth = 0
    asof = 12 * 12
    months = [asof - 20, asof - 2]
    assert baselines.treats_rule(months, [5.0, 4.2], asof, birth)          # -16 %
    assert not baselines.treats_rule(months, [5.0, 4.8], asof, birth)      # -4 %
    assert not baselines.treats_rule(months, [5.0, 4.2], asof, birth=asof - 8 * 12)  # 8 ans


def test_simulation_is_reproducible_and_cases_lose_weight():
    cats = simulate(n_cases=40, n_controls=40)
    again = simulate(n_cases=40, n_controls=40)
    assert all(np.array_equal(a.weights, b.weights) for a, b in zip(cats, again))

    def last_over_first(cat):
        return cat.weights[-1] / cat.weights[0]

    sick = np.median([last_over_first(c) for c in cats if c.is_case])
    well = np.median([last_over_first(c) for c in cats if not c.is_case])
    assert sick < 0.9 < well
