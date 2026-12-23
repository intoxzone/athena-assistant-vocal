"""Rappel qui sonne : le message part vers l'écran AVANT le carillon, avec le type et l'heure (fenêtre de rappel de l'interface)."""
import time

import engine


def _engine(events, sound):
    e = engine.AssistantEngine.__new__(engine.AssistantEngine)
    e.mode, e.speech = "écrit", None
    e.callbacks = {"on_reminder": lambda d: events.append(("ecran", d))}
    e._alert_sound = sound
    e._log = lambda m: events.append(("journal", m))
    return e


def test_message_avant_le_son():
    events = []
    e = _engine(events, lambda: events.append(("son", None)))
    due = time.time() - 5
    e._fire_reminder({"id": "a", "kind": "minuteur", "text": "minuteur de 5 minutes", "due": due}, 5)
    kinds = [k for k, _ in events]
    assert kinds.index("ecran") < kinds.index("son")
    data = next(d for k, d in events if k == "ecran")
    assert data["kind"] == "minuteur" and data["label"] == "minuteur de 5 minutes"
    assert data["due"] == due and data["late"] is False
    assert data["text"].startswith("⏰ Minuteur de 5 minutes : terminé")


def test_rappel_manque_et_son_en_panne():
    events = []
    def broken(): raise RuntimeError("carte son")
    e = _engine(events, broken)
    try:
        e._fire_reminder({"id": "b", "kind": "rappel", "text": "appeler le garage", "due": time.time() - 600}, 600)
    except RuntimeError:
        pass                                     # la boucle des rappels attrape l'erreur ; le message est déjà parti
    data = next(d for k, d in events if k == "ecran")
    assert data["late"] is True and "manqué" in data["text"]
    assert not any("garage" in m for k, m in events if k == "journal")      # jamais le texte d'un rappel dans le journal
