from collections import defaultdict

import numpy as np

from flair import cats, clinics


def test_clinic_series_are_complete_weekly_and_seasonal():
    rows = clinics.simulate()
    weeks = clinics.weeks()
    assert len(rows) == len(clinics.CLINICS) * len(clinics.SERIES) * len(weeks)
    assert str(weeks[0]) == "2021-01-04" and str(weeks[-1]) == "2026-11-23"
    assert all(np.diff(weeks).astype(int) == 7)

    by_month = defaultdict(list)
    for clinic, series, week, value in rows:
        if series == "epillets_chien":
            by_month[int(week[5:7])].append(value)
    assert np.mean(by_month[6]) > 10 * np.mean(by_month[12])      # les épillets, c'est au printemps


def test_at_risk_list_is_ranked_and_finds_more_future_cases_at_the_top():
    flagged = cats.at_risk()
    assert len(flagged) > 100
    assert all(c.signals and c.facts for c in flagged)

    one = [c for c in flagged if c.clinic == "B"]
    assert [c.score for c in one] == sorted((c.score for c in one), reverse=True)

    ranked = sorted(flagged, key=lambda c: -c.score)
    top = np.mean([c.future_case for c in ranked[: len(ranked) // 4]])
    rest = np.mean([c.future_case for c in ranked[len(ranked) // 4:]])
    assert top > rest
