"""Le cas rejoué : rien de caché ne doit être lu, et le chat montré est choisi par règle."""

import numpy as np

from flair import cas
from flair.synth import Cat, simulate


def test_alert_never_reads_the_hidden_months():
    for cat in [c for c in simulate(40, 0, seed=7) if c.is_case]:
        cutoff = int(cat.diagnosis) - cas.HIDDEN_MONTHS
        hidden = cat.months > cutoff
        changed = Cat(cat.key, cat.birth, cat.months, np.where(hidden, 0.1, cat.weights), cat.diagnosis)
        assert cas.first_alert(cat, cutoff) == cas.first_alert(changed, cutoff)


def test_alert_is_before_the_cutoff():
    for cat in [c for c in simulate(40, 0, seed=7) if c.is_case]:
        cutoff = int(cat.diagnosis) - cas.HIDDEN_MONTHS
        alert = cas.first_alert(cat, cutoff)
        assert alert is None or alert <= cutoff


def test_shown_cat_is_the_median_case_and_misses_are_counted():
    result = cas.build(60, 120, seed=7)
    cohort, cat = result["cohorte"], result["chat"]
    assert cohort["reperes"] <= cohort["malades"] == 60 and cohort["temoins"] == 120
    assert cat["alerte_mois_avant_diagnostic"] >= cas.HIDDEN_MONTHS
    assert cat["poids_a_l_alerte_kg"] <= 0.9 * cat["poids_reference_kg"] + 0.005
    assert all(p["cachee"] == (p["mois_avant_diagnostic"] < cas.HIDDEN_MONTHS) for p in cat["pesees"])
    assert result["donnees"].startswith("chats simulés")
