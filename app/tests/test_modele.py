"""Choix du modèle depuis les réglages : liste, changement, téléchargement suivi, écriture dans config.toml (faux Ollama, rien de réel)."""
import json
import threading

import pytest


class _Rep:
    def __init__(self, data=None, lines=(), fail_after=None):
        self._data, self._lines, self._fail_after, self.closed = data, list(lines), fail_after, False
    def raise_for_status(self): pass
    def json(self): return self._data
    def iter_lines(self):
        for i, l in enumerate(self._lines):
            if self._fail_after is not None and i == self._fail_after: raise ConnectionError("coupé")
            yield l.encode() if isinstance(l, str) else l
    def close(self): self.closed = True


@pytest.fixture
def modele(engine, monkeypatch):
    """Le modèle utilisé revient à sa valeur après chaque test (engine ET config)."""
    import config
    monkeypatch.setattr(engine, "MODEL_NAME", "qwen3.5:9b")
    monkeypatch.setattr(config, "MODEL_NAME", "qwen3.5:9b")
    return engine


def _tags(monkeypatch, engine, noms):
    monkeypatch.setattr(engine.requests, "get", lambda *a, **k: _Rep({"models": [{"name": n, "size": 6_600_000_000} for n in noms]}))


def test_liste_des_modeles(modele, monkeypatch):
    e = modele
    _tags(monkeypatch, e, ["qwen3.5:9b", "llama3:8b"])
    info = e.models_info()
    assert info["ollama"] and info["current"] == "qwen3.5:9b"
    par_nom = {m["name"]: m for m in info["models"]}
    assert list(par_nom) == ["qwen3.5:9b", "qwen3.5:4b"]               # seulement les modèles testés avec Athena
    assert par_nom["qwen3.5:9b"]["installed"] and par_nom["qwen3.5:9b"]["current"] and par_nom["qwen3.5:9b"]["size"] == 6_600_000_000
    assert not par_nom["qwen3.5:4b"]["installed"] and not par_nom["qwen3.5:4b"]["current"]


def test_liste_ollama_arrete_et_modele_maison(modele, monkeypatch):
    e = modele
    def panne(*a, **k): raise ConnectionError("x")
    monkeypatch.setattr(e.requests, "get", panne)
    monkeypatch.setattr(e, "MODEL_NAME", "mistral:7b")
    info = e.models_info()
    assert not info["ollama"]
    assert info["models"][0]["name"] == "mistral:7b" and info["models"][0]["current"] and info["models"][0].get("custom")
    assert not any(m["installed"] for m in info["models"])


def test_nom_latest_reconnu(modele, monkeypatch):
    _tags(monkeypatch, modele, ["qwen3.5:4b:latest"])
    assert {m["name"]: m["installed"] for m in modele.models_info()["models"]}["qwen3.5:4b"]


def test_ecriture_config(modele, monkeypatch, tmp_path):
    e = modele
    cfg = tmp_path / "config.toml"
    monkeypatch.setattr(e, "CONFIG_PATH", str(cfg))
    assert e.save_model_choice("qwen3.5:4b")                            # fichier absent : créé
    assert 'modele = "qwen3.5:4b"' in cfg.read_text(encoding="utf-8")
    cfg.write_bytes("\ufeff# mes réglages\r\n[llm]\r\nmodele = \"qwen3.5:9b\"   # le modèle\r\nnum_ctx = 4096\r\n\r\n[voix]\r\nvitesse = 1.1\r\n".encode("utf-8"))
    assert e.save_model_choice("qwen3.5:4b")
    brut = cfg.read_bytes()
    assert not brut.startswith(b"\xef\xbb\xbf")                         # sans BOM : Python refuserait le fichier
    texte = brut.decode("utf-8")
    assert 'modele = "qwen3.5:4b"   # le modèle\r\n' in texte and "# mes réglages\r\n" in texte and "vitesse = 1.1" in texte and "num_ctx = 4096" in texte


def test_ecriture_config_abimee_refusee(modele, monkeypatch, tmp_path):
    cfg = tmp_path / "config.toml"; cfg.write_text("[llm\nmodele = ", encoding="utf-8")
    monkeypatch.setattr(modele, "CONFIG_PATH", str(cfg))
    assert modele.save_model_choice("qwen3.5:4b") is False
    assert cfg.read_text(encoding="utf-8") == "[llm\nmodele = "          # rien n'est écrit dans un fichier abîmé


def _pull(monkeypatch, engine, rep, vus):
    def post(url, json=None, **k):
        vus.append((url, json)); return rep
    monkeypatch.setattr(engine.requests, "post", post)


def test_telechargement_suivi(modele, monkeypatch):
    e = modele
    lignes = [json.dumps(x) for x in ({"status": "pulling manifest"},
                                      {"status": "pulling a", "digest": "a", "total": 3000, "completed": 1000},
                                      {"status": "pulling b", "digest": "b", "total": 1000, "completed": 0},
                                      {"status": "verifying sha256 digest"}, {"status": "success"})]
    rep, vus, prog = _Rep(lines=lignes), [], []
    _pull(monkeypatch, e, rep, vus)
    monkeypatch.setattr(e.time, "monotonic", iter(range(0, 1000, 1)).__next__)      # chaque étape est envoyée
    assert e.pull_model("qwen3.5:4b", lambda d, t, s: prog.append((d, t))) is True
    assert vus[0][0].endswith("/api/pull") and vus[0][1] == {"model": "qwen3.5:4b", "stream": True}
    assert (1000, 4000) in prog and prog[-1] == (4000, 4000) and rep.closed


def test_telechargement_erreurs(modele, monkeypatch):
    e = modele
    with pytest.raises(e.ModelError): e.pull_model("n-importe-quoi:70b")              # seulement les modèles proposés
    _pull(monkeypatch, e, _Rep(lines=['{"error": "pull model manifest: file does not exist"}']), [])
    with pytest.raises(e.ModelError, match="refusé"): e.pull_model("qwen3.5:4b")
    _pull(monkeypatch, e, _Rep(lines=['{"status": "pulling a"}'] * 3, fail_after=2), [])
    with pytest.raises(e.ModelError, match="interrompu"): e.pull_model("qwen3.5:4b")
    _pull(monkeypatch, e, _Rep(lines=['{"status": "pulling a"}']), [])
    with pytest.raises(e.ModelError, match="avant la fin"): e.pull_model("qwen3.5:4b")
    def panne(*a, **k): raise ConnectionError("x")
    monkeypatch.setattr(e.requests, "post", panne)
    with pytest.raises(e.ModelError, match="Ollama ne répond pas"): e.pull_model("qwen3.5:4b")


def test_telechargement_annule(modele, monkeypatch):
    e = modele
    stop = threading.Event(); stop.set()
    rep = _Rep(lines=['{"status": "pulling a"}'] * 5)
    _pull(monkeypatch, e, rep, [])
    assert e.pull_model("qwen3.5:4b", cancel=stop) is False and rep.closed


def test_changement_de_modele(modele, monkeypatch, tmp_path):
    e = modele
    import config
    monkeypatch.setattr(e, "CONFIG_PATH", str(tmp_path / "config.toml"))
    _tags(monkeypatch, e, ["qwen3.5:9b", "qwen3.5:4b"])
    posts, recus = [], []
    monkeypatch.setattr(e.requests, "post", lambda url, json=None, **k: posts.append(json) or _Rep())
    m = e.AssistantEngine({"on_loaded": recus.append, "on_status": lambda s: None}); m._log = lambda t: None
    m.running = True
    ok, msg = m.switch_model("qwen3.5:4b")
    assert ok and "qwen3.5:4b" in msg
    assert posts[0] == {"model": "qwen3.5:9b", "messages": [], "keep_alive": 0}            # l'ancien quitte d'abord la carte graphique
    assert posts[1]["model"] == "qwen3.5:4b" and posts[1]["keep_alive"] != 0             # puis le nouveau est chargé
    assert e.MODEL_NAME == "qwen3.5:4b" and config.MODEL_NAME == "qwen3.5:4b" and recus == ["modele"]
    assert 'modele = "qwen3.5:4b"' in (tmp_path / "config.toml").read_text(encoding="utf-8")
    assert m.switch_model("qwen3.5:4b")[0] and len(posts) == 2                            # déjà utilisé : rien à faire


def test_changement_refuse(modele, monkeypatch):
    e = modele
    _tags(monkeypatch, e, ["qwen3.5:9b"])
    monkeypatch.setattr(e.requests, "post", lambda *a, **k: pytest.fail("rien ne doit être envoyé à Ollama"))
    m = e.AssistantEngine({}); m._log = lambda t: None
    ok, msg = m.switch_model("qwen3.5:4b")
    assert not ok and "pas installé" in msg and e.MODEL_NAME == "qwen3.5:9b"
    m.llm_lock.acquire()                                                                  # une réponse est en cours
    try:
        ok, msg = m.switch_model("qwen3.5:4b")
        assert not ok and "Attends" in msg
    finally:
        m.llm_lock.release()
