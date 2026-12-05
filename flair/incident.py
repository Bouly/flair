"""Un événement à injecter en démo : un vétérinaire absent, donc moins de créneaux de bilan.

    uv run python -m flair.incident --clinic B --slots 12    # 12 créneaux par semaine au lieu de 18
    uv run python -m flair.incident --clinic B --reset       # retour à la capacité simulée

Avec moins de créneaux que la demande médiane prévue, le critique doit répondre « demander_humain »
et les agents doivent s'arrêter au lieu de proposer une campagne.
"""

from __future__ import annotations

import argparse

from flair import clinics
from flair.store import Db

SERIES = "bilans_seniors_chat"


def main() -> None:
    parser = argparse.ArgumentParser(description="Change la capacité de bilans seniors chat d'une clinique.")
    parser.add_argument("--clinic", default="B")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--slots", type=float, help="créneaux par semaine pendant l'incident")
    group.add_argument("--reset", action="store_true", help="revenir à la capacité simulée")
    args = parser.parse_args()

    db = Db()
    before = db.capacity(args.clinic, SERIES)
    if args.reset:
        normal = {(clinic, series): slots for clinic, series, slots in clinics.capacity(clinics.simulate())}
        db.set_capacity(args.clinic, SERIES, normal[(args.clinic, SERIES)], "simulation")
    else:
        db.set_capacity(args.clinic, SERIES, args.slots, "incident")
    after = db.capacity(args.clinic, SERIES)
    fmt = lambda v: "inconnue" if v is None else f"{v:g}"
    print(f"clinique {args.clinic}, {SERIES} : {fmt(before)} → {fmt(after)} créneaux par semaine")


if __name__ == "__main__":
    main()
