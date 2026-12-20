"""Écran de chargement : le moteur doit TOUJOURS prévenir l'interface quand un chargement est fini (réussi ou non),
sinon l'interface resterait bloquée sous l'écran de chargement."""


class _Ok:
    def raise_for_status(self): pass


def _moteur(engine, recus):
    m = engine.AssistantEngine({"on_loaded": recus.append, "on_mode": lambda mode: recus.append("mode:" + mode)})
    m._log = lambda texte: None
    return m


def test_modele_charge_ou_non(engine, monkeypatch):
    recus = []
    m = _moteur(engine, recus)
    monkeypatch.setattr(engine.requests, "post", lambda *a, **k: _Ok())
    m._preload_ollama()
    def panne(*a, **k): raise ConnectionError("Ollama injoignable")
    monkeypatch.setattr(engine.requests, "post", panne)
    m._preload_ollama()
    assert recus == ["modele", "modele"]


def test_voix_chargee_ou_non(engine):
    recus = []
    m = _moteur(engine, recus)
    m.running = True
    m.set_audio_devices = lambda *a: None
    m.load_audio = lambda: False
    assert m.enable_oral() is False
    assert recus == ["mode:écrit", "voix"]          # l'interface éteint le micro PUIS retire l'écran
    recus.clear()
    m.load_audio = lambda: True
    assert m.enable_oral() is True and m.mode == "oral"
    assert recus == ["voix"]


def test_sans_interface_pas_d_erreur(engine, monkeypatch):
    m = engine.AssistantEngine({})
    m._log = lambda texte: None
    monkeypatch.setattr(engine.requests, "post", lambda *a, **k: _Ok())
    m._preload_ollama()                              # pas de « on_loaded » : rien ne casse
