"""Historique des discussions dans athena.db (migration SQLite, étape 4) : import de l'ancien history.json,
échanges privés chiffrés par le coffre de Windows, conservation, base illisible."""
import json

import pytest

import coffre
import db
import history

pytestmark = pytest.mark.skipif(not coffre.available(), reason="coffre de Windows (DPAPI) seulement sous Windows")

MAILS = {"boxes": [{"name": "Perso", "unread": 2, "mails": [{"time": "08:12", "subject": "Facture EDF 84,20 €", "sender": "EDF"}]}]}


def rows():
    with db._lock:
        return db.connection().execute("SELECT conv, pos, enc, data FROM turns ORDER BY conv, pos").fetchall()


def raw_bytes():
    """Tout ce qui est écrit dans les tables de l'historique, en octets (pour chercher du texte en clair)."""
    with db._lock:
        c = db.connection()
        out = b""
        for (v,) in c.execute("SELECT data FROM turns"):
            out += v if isinstance(v, bytes) else v.encode("utf-8")
        for t, te in c.execute("SELECT title, title_enc FROM conversations"):
            out += t.encode("utf-8") + (te or b"")
    return out


def test_import_de_l_ancien_fichier(tmp_path):
    path = tmp_path / "history.json"
    old = {"version": 1, "conversations": [
        {"id": "a1", "title": "Météo de Paris", "created": 1.0, "updated": 9e12, "pinned": True, "tokens": 420,
         "turns": [{"q": "quel temps à Paris ?", "a": "Soleil.", "sources": [{"title": "Open-Meteo", "url": "https://open-meteo.com"}],
                    "extra": {"note": "memoire"}}]},
        {"id": "b2", "title": "Charlemagne", "created": 2.0, "updated": 9e12, "pinned": False,
         "turns": [{"q": "exposé sur Charlemagne", "a": "Texte.", "sources": []}, {"q": "développe", "a": "Plus long.", "sources": []}]}]}
    path.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    s = history.HistoryStore(str(path))
    assert not path.exists() and (tmp_path / "history.json.migre").exists()
    a, b = s.get("a1"), s.get("b2")
    assert a["pinned"] and a["tokens"] == 420 and a["turns"][0]["extra"] == {"note": "memoire"}
    assert a["turns"][0]["sources"][0]["url"] == "https://open-meteo.com"
    assert [t["q"] for t in b["turns"]] == ["exposé sur Charlemagne", "développe"]
    relu = history.HistoryStore(str(path))
    assert relu.items() == s.items()
    path.write_text(json.dumps(old), encoding="utf-8")            # un vieux fichier qui réapparaît n'est plus importé
    s.delete("a1"); s.delete("b2")
    assert history.HistoryStore(str(path)).items() == []


def test_ancien_fichier_abime(tmp_path):
    path = tmp_path / "history.json"
    path.write_text("{ pas du json", encoding="utf-8")
    assert history.HistoryStore(str(path)).items() == []
    assert (tmp_path / "history.json.bad").exists()


def test_prive_garde_est_chiffre(tmp_path):
    s = history.HistoryStore(str(tmp_path / "h.json"))
    cid = s.add_turn(None, "résume mes mails", "Tu as une facture EDF de 84,20 €.", private=True, keep_private=True,
                     extra={"mails": MAILS, "actions": ["mail"]})
    s.add_turn(cid, "et la météo ?", "Il fait beau à Paris.")
    r = rows()
    assert [x[2] for x in r] == [1, 0]                             # le privé chiffré, l'ordinaire en clair
    blob = raw_bytes()
    for secret in ("EDF", "84,20", "facture", "résume mes mails", "Perso"):
        assert secret.encode("utf-8") not in blob, secret          # rien de privé en clair, titre compris
    assert "Il fait beau à Paris.".encode("utf-8") in blob
    relu = history.HistoryStore(str(tmp_path / "h.json"))
    c = relu.get(cid)
    assert c["title"] == "résume mes mails"
    assert c["turns"][0]["a"] == "Tu as une facture EDF de 84,20 €." and c["turns"][0]["extra"]["mails"] == MAILS
    assert history.is_private(c["turns"][0]) and not history.is_private(c["turns"][1])


def test_prive_non_garde_reste_une_note(tmp_path):
    s = history.HistoryStore(str(tmp_path / "h.json"))
    cid = s.add_turn(None, "résume mes mails", "facture EDF", private=True, keep_private=False, extra={"mails": MAILS})
    assert rows()[0][2] == 0 and b"EDF" not in raw_bytes()
    assert history.HistoryStore(str(tmp_path / "h.json")).get(cid)["turns"][0]["a"] == history.PRIVATE_NOTE


def test_illisible_sur_un_autre_pc(tmp_path, monkeypatch):
    s = history.HistoryStore(str(tmp_path / "h.json"))
    cid = s.add_turn(None, "mon agenda", "Dentiste lundi 9 h.", private=True, keep_private=True)
    s.add_turn(cid, "merci", "De rien.")
    def refuse(data): raise coffre.CoffreError("refusé par Windows (erreur 13)")
    monkeypatch.setattr(coffre, "unprotect", refuse)
    c = history.HistoryStore(str(tmp_path / "h.json")).get(cid)
    assert c is not None and c["title"] == history.LOCKED_TITLE
    assert c["turns"][0]["a"] == history.LOCKED_NOTE and history.is_private(c["turns"][0])   # jamais redonné au modèle
    assert c["turns"][1]["a"] == "De rien."                        # le reste de la discussion reste lisible


def test_coffre_en_panne_rien_en_clair(tmp_path, monkeypatch):
    def refuse(data): raise coffre.CoffreError("indisponible")
    monkeypatch.setattr(coffre, "protect", refuse)
    s = history.HistoryStore(str(tmp_path / "h.json"))
    cid = s.add_turn(None, "mon agenda", "Dentiste lundi 9 h.", private=True, keep_private=True)
    assert b"Dentiste" not in raw_bytes()
    assert history.HistoryStore(str(tmp_path / "h.json")).get(cid)["turns"][0]["a"] == history.PRIVATE_NOTE


def test_effacer_le_prive(tmp_path):
    s = history.HistoryStore(str(tmp_path / "h.json"))
    cid = s.add_turn(None, "résume mes mails", "facture EDF", private=True, keep_private=True, extra={"mails": MAILS})
    assert s.scrub_private() == 1
    relu = history.HistoryStore(str(tmp_path / "h.json"))
    assert relu.get(cid)["turns"][0]["a"] == history.PRIVATE_NOTE and [x[2] for x in rows()] == [0]


def test_conservation_epinglage_suppression(tmp_path):
    now = [1_000_000.0]
    s = history.HistoryStore(str(tmp_path / "h.json"), clock=lambda: now[0])
    vieille = s.add_turn(None, "vieille", "r")
    gardee = s.add_turn(None, "épinglée", "r")
    s.pin(gardee)
    a_jeter = s.add_turn(None, "à supprimer", "r")
    s.delete(a_jeter)
    now[0] += 4 * 86400                                            # 4 jours sans activité
    relu = history.HistoryStore(str(tmp_path / "h.json"), clock=lambda: now[0])
    assert [c["id"] for c in relu.items()] == [gardee]
    assert history.HistoryStore(str(tmp_path / "h.json"), clock=lambda: now[0]).get(vieille) is None


def test_base_illisible_rien_efface(tmp_path, monkeypatch):
    s = history.HistoryStore(str(tmp_path / "h.json"))
    cid = s.add_turn(None, "q", "r")
    vraie = db.connection
    def panne(): raise db.Error("disque plein")
    monkeypatch.setattr(db, "connection", panne)
    broken = history.HistoryStore(str(tmp_path / "h.json"))
    assert broken.items() == []
    monkeypatch.setattr(db, "connection", vraie)                   # jamais monkeypatch.undo() : il défait aussi conftest
    assert broken.save() is False                                  # rien n'est écrit : l'historique n'est pas effacé
    broken.add_turn(None, "nouvelle", "r")
    assert history.HistoryStore(str(tmp_path / "h.json")).get(cid) is not None
