"""Les agents, joués avec un faux modèle et une fausse base : on teste les passages de relais et les garde-fous."""

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from flair import approval, guard, plan
from flair.agents import Run, critic_agent, data_agent, drafter_agent, forecast_agent, orchestrate
from flair.llm import Call, Reply

TODAY = date(2026, 12, 5)


class FakeDb:
    database = "flair"

    def __init__(self, weekly=10.0, slots=15.0, last_week=date(2026, 11, 23), backtest=None):
        self.weeks = [last_week - timedelta(days=7 * k) for k in range(119, -1, -1)]
        self.values = [weekly] * 120
        self.slots = slots
        self.backtest = backtest if backtest is not None else {"vs_saisonniere": 0.78, "vs_recente": 0.94,
                                                                "couverture_q10_q90": 0.8, "semaines_notees": 96}
        self.outputs, self.forecasts, self.log, self.selected = [], [], [], []

    def select(self, sql):
        self.selected.append(sql)
        return [{"n": 1}]

    def history(self, clinic, series):
        if series == "inconnue":
            return [], [], "SELECT 1"
        return self.weeks, self.values, "SELECT week, value FROM flair.clinic_weekly"

    def capacity(self, clinic, series):
        return self.slots

    def backtest_error(self, clinic, series):
        return self.backtest or None

    def top_cats(self, clinic, n, species="chat"):
        self.asked_species = species
        return [{"cat_key": f"sim-{i:04d}", "age_years": 13.0, "score": 8.0 - i * 0.1, "signals": ["CHAT_SENIOR_AMAIGRI"],
                 "facts": ["13 ans", "Poids -12 % en un an (4,5 kg → 4,0 kg)"], "last_weight_kg": 4.0,
                 "weight_change_pct": -12.0} for i in range(min(n, 200))]

    def save_forecast(self, rows):
        self.forecasts.extend(rows)

    def save_output(self, run_id, at, agent, kind, content, trace_id):
        self.outputs.append((agent, kind))

    def add_event(self, proposal_id, run_id, at, event, actor, payload):
        self.log.append({"proposal_id": proposal_id, "run_id": run_id, "at": at, "event": event, "actor": actor, "payload": payload})

    def events(self, proposal_id):
        return [event for event in self.log if event["proposal_id"] == proposal_id]


@dataclass
class FakeForecast:
    quantiles: np.ndarray
    levels: tuple
    model: str = "faux-timestral"
    made_at: datetime = datetime(2026, 12, 5, 11, 0, tzinfo=timezone.utc)

    def q(self, level):
        return self.quantiles[:, :, self.levels.index(level)]


class FakeForecaster:
    """Prévoit « comme les 8 dernières semaines », à ±20 %."""

    def forecast(self, series, horizon):
        base = float(np.mean(series[0][-8:]))
        steps = np.tile(np.array([0.8, 1.0, 1.2]) * base, (horizon, 1))
        return FakeForecast(steps[None, :, :], (0.1, 0.5, 0.9))


class FakeLLM:
    orchestrator = "mistral-large-4-0"
    worker = "petit-modele"

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    def chat(self, messages, *, model=None, tools=None, json_mode=False, effort=None):
        self.seen.append({"model": model, "messages": messages})
        reply = self.replies.pop(0)
        return reply(messages) if callable(reply) else reply


def reply(content="", *calls, cost=0.001):
    return Reply(content, [Call(f"c{i}", name, args) for i, (name, args) in enumerate(calls)], 100, 50, "m", cost)


def make_run(db=None, replies=()):
    return Run(db=db or FakeDb(), llm=FakeLLM(replies), forecaster=FakeForecaster(), clinic="B",
               question="Combien de propriétaires rappeler ?", today=TODAY)


def test_sql_guard_lets_reads_through_and_blocks_everything_else():
    assert guard.check_select("SELECT count() FROM flair.clinic_weekly FINAL", "flair").endswith("LIMIT 200")
    assert guard.check_select("select * from flair.cats_at_risk limit 5;", "flair") == "select * from flair.cats_at_risk limit 5"
    assert guard.check_select("SELECT 'drop table' AS texte FROM flair.clinic_weekly", "flair")
    for bad in ("DROP TABLE flair.clinic_weekly", "SELECT 1; SELECT 2", "SELECT * FROM system.users",
                "SELECT * FROM autre.table", "SELECT * FROM `autre`.`table`", 'SELECT * FROM "autre"."table"',
                "SELECT * FROM url('http://exemple.test/x', CSV)",
                "INSERT INTO flair.clinic_weekly VALUES (1)", "WITH x AS (SELECT 1) ALTER TABLE flair.t DELETE WHERE 1"):
        with pytest.raises(ValueError):
            guard.check_select(bad, "flair")
    commented = guard.check_select("SELECT count() FROM flair.clinic_weekly -- filtre", "flair")
    assert commented.endswith("\nLIMIT 200")


def test_capacity_plan_puts_the_range_next_to_the_decision():
    numbers = plan.capacity_plan([8] * 8, [10] * 8, [12] * 8, slots_per_week=15, response_rate=0.4)
    assert (numbers.slots_total, numbers.demand_q50, numbers.free_at_median) == (120, 80.0, 40)
    assert 80 + 5.6 < numbers.demand_q90 < 96            # plus large que des semaines indépendantes, moins que la somme des bornes
    assert numbers.free_at_q90 == 33 and (numbers.recall_safe, numbers.recall_at_median) == (82, 100)


def test_total_interval_sits_between_independent_weeks_and_the_sum_of_bounds():
    q10, q50, q90 = [8.0] * 8, [10.0] * 8, [12.0] * 8
    independent = plan.total_interval(q10, q50, q90, rho=0.0)
    summed = plan.total_interval(q10, q50, q90, rho=1.0)
    assert summed == pytest.approx((64.0, 80.0, 96.0))
    assert independent[2] == pytest.approx(80 + 2 * 8 ** 0.5)
    assert independent[2] < plan.total_interval(q10, q50, q90)[2] < summed[2]


def test_data_agent_refuses_a_write_and_never_runs_it():
    run = make_run(replies=[reply(json.dumps({"sql": "DROP TABLE flair.clinic_weekly"}))])
    result = data_agent(run, "supprime la table")
    assert "refusée" in result["erreur"] and run.db.selected == []


def test_forecast_agent_stores_every_forecast_with_model_and_date():
    run = make_run()
    result = forecast_agent(run, ["bilans_seniors_chat", "inconnue"], 8)
    total = result["series"]["bilans_seniors_chat"]["total"]
    assert total["q50"] == 80.0 and 64.0 < total["q10"] < 80.0 < total["q90"] < 96.0
    assert "inconnue" in result["series_refusees"]
    assert len(run.db.forecasts) == 8
    row = run.db.forecasts[0]
    assert row[2] == "faux-timestral" and row[5] == date(2026, 11, 30) and row[7] == 1


def test_forecast_agent_keeps_every_series_it_was_asked_for():
    result = forecast_agent(make_run(), ["consultations_chat_senior", "bilans_seniors_chat", "diagnostics_renaux_chat"], 8)
    assert set(result["series"]) == {"consultations_chat_senior", "bilans_seniors_chat", "diagnostics_renaux_chat"}
    assert all("total" in series for series in result["series"].values())


def test_critic_can_harden_the_checks_but_never_soften_them():
    stale = make_run(db=FakeDb(last_week=date(2026, 9, 28)), replies=[reply(json.dumps({"verdict": "ok", "raisons": []}))])
    forecast_id = forecast_agent(stale, ["bilans_seniors_chat"], 8)["prevision_id"]
    assert critic_agent(stale, forecast_id)["verdict"] == "demander_humain"      # données périmées : le « ok » du modèle ne compte pas

    fine = make_run(replies=[reply(json.dumps({"verdict": "prudence", "raisons": ["Noël approche"]}))])
    forecast_id = forecast_agent(fine, ["bilans_seniors_chat"], 8)["prevision_id"]
    assert critic_agent(fine, forecast_id)["verdict"] == "prudence"


    hardened = make_run(replies=[reply(json.dumps({"verdict": "demander_humain", "raisons": ["pic inhabituel"], "question": ""}))])
    forecast_id = forecast_agent(hardened, ["bilans_seniors_chat"], 8)["prevision_id"]
    res = critic_agent(hardened, forecast_id)
    assert res["verdict"] == "demander_humain" and "pic inhabituel" in res["question"]


def test_drafter_needs_a_critique_and_stops_to_ask_when_the_critic_says_so():
    run = make_run(db=FakeDb(weekly=20.0, slots=15.0), replies=[reply(json.dumps({"verdict": "ok", "raisons": []}))])
    forecast_id = forecast_agent(run, ["bilans_seniors_chat"], 8)["prevision_id"]
    assert "erreur" in drafter_agent(run, forecast_id)                           # pas encore critiquée
    assert critic_agent(run, forecast_id)["verdict"] == "demander_humain"        # la demande dépasse les créneaux
    result = drafter_agent(run, forecast_id)
    assert result["statut"] == "arret" and result["question_au_veterinaire"]
    assert [event["event"] for event in run.db.log] == ["question"]


def test_drafter_keeps_the_numbers_of_the_plan_when_the_model_gets_them_wrong():
    run = make_run(replies=[reply(json.dumps({"verdict": "ok", "raisons": []})),
                            reply(json.dumps({"recommandation": "Rappeler 500 propriétaires.", "compromis": "x",
                                              "message_proprietaire": "Bonjour"}))])
    forecast_id = forecast_agent(run, ["bilans_seniors_chat"], 8)["prevision_id"]
    critic_agent(run, forecast_id)
    result = drafter_agent(run, forecast_id)
    payload = json.loads(run.db.log[0]["payload"])
    assert payload["texte_corrige_par_le_garde_fou"] is True
    assert "82" in result["recommandation"] and "500" not in result["recommandation"]
    assert len(payload["chats_a_rappeler_d_abord"]) == 82


def test_drafter_does_not_match_safe_count_as_substring_of_another_number():
    # recall_safe=2, recall_at_median=20 : "2" ne doit pas matcher dans "20"
    run = make_run(db=FakeDb(weekly=10.0, slots=11.0), replies=[
        reply(json.dumps({"verdict": "ok", "raisons": []})),
        reply(json.dumps({"recommandation": "Rappeler 20 propriétaires à la médiane.", "compromis": "x", "message_proprietaire": "y"})),
    ])
    forecast_id = forecast_agent(run, ["bilans_seniors_chat"], 8)["prevision_id"]
    critic_agent(run, forecast_id)
    result = drafter_agent(run, forecast_id)
    payload = json.loads(run.db.log[0]["payload"])
    assert payload["plan"]["recall_safe"] == 2 and payload["plan"]["recall_at_median"] == 20
    assert payload["texte_corrige_par_le_garde_fou"] is True
    assert "2 propriétaires" in result["recommandation"]


def full_run():
    forecast_id = {}

    def ask_critic(messages):
        forecast_id["id"] = json.loads(messages[-1]["content"])["prevision_id"]
        return reply("", ("agent_critique", {"prevision_id": forecast_id["id"]}))

    replies = [
        reply("1. agent_prevision 2. agent_critique 3. agent_redacteur",
              ("agent_prevision", {"series": ["bilans_seniors_chat"], "horizon_semaines": 8})),
        ask_critic,
        reply(json.dumps({"verdict": "ok", "raisons": ["intervalle étroit"]})),
        lambda messages: reply("", ("agent_redacteur", {"prevision_id": forecast_id["id"]})),
        reply(json.dumps({"recommandation": "Rappeler 82 propriétaires maintenant, jusqu'à 100 à la médiane.",
                          "compromis": "Plus on rappelle, plus on risque de saturer.", "message_proprietaire": "Bonjour"})),
        reply("Rappeler 82 propriétaires pour couvrir le q90, ou 100 à la médiane. Rien n'est envoyé sans validation."),
    ]
    run = make_run(replies=replies)
    return run, orchestrate(run)


def test_orchestrator_hands_off_in_order_and_everything_is_recorded():
    run, summary = full_run()
    assert [step for step in run.db.outputs] == [
        ("utilisateur", "demande"), ("orchestrateur", "plan"), ("agent_prevision", "prevision"), ("agent_critique", "critique"),
        ("agent_redacteur", "proposition"), ("orchestrateur", "decision"), ("orchestrateur", "bilan")]
    assert "82" in summary["decision"] and summary["proposition_id"]
    assert summary["cout_usd"] == pytest.approx(0.006) and summary["jetons_entree"] == 600
    assert [event["event"] for event in run.db.log] == ["proposed"]


def test_nothing_leaves_without_a_human_approval():
    run, summary = full_run()
    proposal = summary["proposition_id"]
    with pytest.raises(approval.Refused):
        approval.send_to_sandbox(run.db, proposal)                               # en attente : rien ne part

    run.db.add_event(proposal, run.run_id, datetime.now(timezone.utc), "approved", "agent_redacteur", "{}")
    with pytest.raises(approval.Refused):
        approval.send_to_sandbox(run.db, proposal)                               # une « validation » écrite par un agent ne compte pas
    run.db.log.pop()

    with pytest.raises(approval.Refused):
        approval.reject(run.db, proposal, "Dr Martin", "")                       # écarter demande un motif
    approval.approve(run.db, proposal, "Dr Martin")
    messages = approval.send_to_sandbox(run.db, proposal)
    assert len(messages) == 82 and all(message["etat"] == "bac à sable" for message in messages)
    assert json.loads(run.db.log[-1]["payload"])["envoi_reel"] is False
    with pytest.raises(approval.Refused):
        approval.approve(run.db, proposal, "Dr Martin")                          # déjà traitée


def test_when_agents_stop_the_final_text_cannot_invent_a_campaign():
    forecast_id = {}

    def ask_critic(messages):
        forecast_id["id"] = json.loads(messages[-1]["content"])["prevision_id"]
        return reply("", ("agent_critique", {"prevision_id": forecast_id["id"]}))

    replies = [
        reply("plan", ("agent_prevision", {"series": ["bilans_seniors_chat"], "horizon_semaines": 8})),
        ask_critic,
        reply(json.dumps({"verdict": "ok", "raisons": []})),
        lambda messages: reply("", ("agent_redacteur", {"prevision_id": forecast_id["id"]})),
        reply("Plafonner la campagne à 96 propriétaires rappelés."),             # le modèle invente une campagne
    ]
    run = make_run(db=FakeDb(weekly=20.0, slots=15.0), replies=replies)
    summary = orchestrate(run)
    assert "96" not in summary["decision"] and "aucune campagne" in summary["decision"]
    assert "Question au vétérinaire" in summary["decision"]
    assert [event["event"] for event in run.db.log] == ["question"]


def test_final_text_always_carries_the_priority_number_of_the_plan():
    forecast_id = {}

    def ask_critic(messages):
        forecast_id["id"] = json.loads(messages[-1]["content"])["prevision_id"]
        return reply("", ("agent_critique", {"prevision_id": forecast_id["id"]}))

    replies = [
        reply("plan", ("agent_prevision", {"series": ["bilans_seniors_chat"], "horizon_semaines": 8})),
        ask_critic,
        reply(json.dumps({"verdict": "ok", "raisons": []})),
        lambda messages: reply("", ("agent_redacteur", {"prevision_id": forecast_id["id"]})),
        reply(json.dumps({"recommandation": "Rappeler 82 propriétaires, jusqu'à 100.", "compromis": "x", "message_proprietaire": "y"})),
        reply("Il faut rappeler quelques propriétaires."),                       # décision sans chiffres
    ]
    run = make_run(replies=replies)
    summary = orchestrate(run)
    assert "82" in summary["decision"]


def test_orchestrator_is_pushed_back_when_it_describes_calls_instead_of_making_them():
    forecast_id = {}

    def ask_critic(messages):
        forecast_id["id"] = json.loads(messages[-1]["content"])["prevision_id"]
        return reply("", ("agent_critique", {"prevision_id": forecast_id["id"]}))

    replies = [
        reply('Plan… ```json {"tool_calls": [{"name": "agent_prevision"}]}```'),   # des appels écrits, pas faits
        reply("", ("agent_prevision", {"series": ["bilans_seniors_chat"], "horizon_semaines": 8})),
        ask_critic,
        reply(json.dumps({"verdict": "ok", "raisons": []})),
        lambda messages: reply("", ("agent_redacteur", {"prevision_id": forecast_id["id"]})),
        reply(json.dumps({"recommandation": "Rappeler 82 propriétaires, jusqu'à 100.", "compromis": "x", "message_proprietaire": "y"})),
        reply("Rappeler 82 propriétaires pour couvrir le q90, ou 100 à la médiane."),
    ]
    run = make_run(replies=replies)
    summary = orchestrate(run)
    assert ("orchestrateur", "relance") in run.db.outputs
    assert summary["proposition_id"] and "82" in summary["decision"]


def test_a_run_that_produces_nothing_says_so():
    run = make_run(replies=[reply("Je ne sais pas."), reply("Toujours pas."), reply("Voici 42 rappels.")])
    summary = orchestrate(run)
    assert summary["decision"].startswith("Exécution incomplète") and summary["proposition_id"] is None


def test_the_stop_does_not_depend_on_what_the_orchestrator_does_next():
    replies = [
        reply("plan", ("agent_prevision", {"series": ["bilans_seniors_chat"], "horizon_semaines": 8})),
        lambda messages: reply("", ("agent_critique", {"prevision_id": json.loads(messages[-1]["content"])["prevision_id"]})),
        reply(json.dumps({"verdict": "ok", "raisons": []})),
        reply("Je continue quand même et je propose 96 rappels."),               # ne doit jamais être demandé au modèle
    ]
    run = make_run(db=FakeDb(weekly=20.0, slots=15.0), replies=replies)
    summary = orchestrate(run)
    assert len(run.llm.replies) == 1                                             # arrêt net : le modèle n'est plus consulté
    assert [event["event"] for event in run.db.log] == ["question"]
    assert "aucune campagne" in summary["decision"] and "96" not in summary["decision"]
    assert ("orchestrateur", "relance") not in run.db.outputs


def test_a_dog_run_decides_on_the_dog_series_and_recalls_dogs():
    run = make_run(replies=[reply(json.dumps({"verdict": "ok", "raisons": []})),
                            reply(json.dumps({"recommandation": "Rappeler 82 propriétaires, jusqu'à 100.", "compromis": "x",
                                              "message_proprietaire": "y"}))])
    run.species = "chien"
    forecast_id = forecast_agent(run, ["bilans_seniors_chat", "bilans_seniors_chien"], 8)["prevision_id"]
    assert critic_agent(run, forecast_id)["serie"] == "bilans_seniors_chien"
    drafter_agent(run, forecast_id)
    payload = json.loads(run.db.log[0]["payload"])
    assert payload["espece"] == "chien" and payload["serie"] == "bilans_seniors_chien"
    assert run.db.asked_species == "chien"


def test_dog_disease_narrows_the_programme():
    from flair.agents import program_of
    from flair.server import disease_of

    assert program_of("chien")["signaux"] is None
    assert program_of("chien", "diabete")["signaux"] == ["GLYCEMIE_SANS_CONTROLE", "SOIF_SANS_BILAN"]
    assert "Cushing" in program_of("chien", "cushing")["mission"]
    assert program_of("chat", "diabete")["signaux"] is None          # la maladie ne joue que chez le chien
    assert disease_of("Combien de chiens à risque de diabète rappeler ?", "chien") == "diabete"
    assert disease_of("Et la maladie de Cushing ?", "chien") == "cushing"
    assert disease_of("Diabète ou Cushing ?", "chien") is None       # les deux : tout le programme chien
    assert disease_of("Diabète du chat ?", "chat") is None


def test_final_answer_drops_the_plan_recap():
    from flair.agents import _without_plan

    text = "Plan suivi :\n1. agent_prevision : prévoir.\n2. agent_critique : vérifier.\n\n44 animaux à risque sont détectés. Rappelez-en 37."
    assert _without_plan(text) == "44 animaux à risque sont détectés. Rappelez-en 37."
    assert _without_plan("1. a\n2. b\n\nLa réponse.") == "La réponse."
    assert _without_plan("La réponse, seule.") == "La réponse, seule."
    assert _without_plan("1. une liste seule") == "1. une liste seule"        # jamais de réponse vide
