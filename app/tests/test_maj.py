"""Vérification des mises à jour (maj.py) : faux GitHub, aucune vraie requête ; base redirigée par conftest.py."""
import maj

DL = "https://github.com/intoxzone/athena-assistant-vocal/releases/download/"
PAGE = "https://github.com/intoxzone/athena-assistant-vocal/releases/tag/"
SHA = "a" * 64


class Rep:
    def __init__(self, code=200, data=None, bad_json=False):
        self.status_code, self._data, self._bad = code, data, bad_json

    def json(self):
        if self._bad: raise ValueError("pas du JSON")
        return self._data


class FauxGitHub:
    def __init__(self, rep=None, exc=None):
        self.rep, self.exc, self.calls = rep, exc, []

    def get(self, url, timeout=None, headers=None):
        self.calls.append((url, headers))
        if self.exc: raise self.exc
        return self.rep


def rel(tag, draft=False, pre=True, assets=None, body="", url=None):
    return {"tag_name": tag, "draft": draft, "prerelease": pre, "name": f"Athena {tag}", "body": body,
            "html_url": url or PAGE + tag, "published_at": "2026-12-24T10:00:00Z", "assets": assets or []}


def setup(version, digest=True, url=None):
    a = {"name": f"Athena-Setup-{version}.exe", "browser_download_url": url or f"{DL}v{version}/Athena-Setup-{version}.exe",
         "size": 2800000}
    if digest: a["digest"] = "sha256:" + SHA.upper()
    return a


def test_versions():
    assert maj.parse_version("v0.13.0") == (0, 13, 0)
    assert maj.parse_version("0.12.1 bêta") == (0, 12, 1)
    assert maj.parse_version("v0.12") is None and maj.parse_version("v1.2.3.4") is None
    assert maj.parse_version("nimporte") is None and maj.parse_version(None) is None
    assert maj.parse_version("v0.10.0") > maj.parse_version("v0.9.2")      # comparaison par nombre, pas par texte


def test_plus_recente_par_numero_preversions_comprises_brouillons_ignores():
    lat = maj.latest_release([rel("v0.9.2"), rel("v0.13.0", draft=True), rel("v0.10.0"), rel("essai"),
                              rel("v0.12.1", pre=True, assets=[setup("0.12.1")])])
    assert lat["version"] == "0.12.1" and lat["url"] == PAGE + "v0.12.1"
    assert lat["setup"]["sha256"] == SHA and lat["setup"]["name"] == "Athena-Setup-0.12.1.exe"
    assert maj.latest_release([]) is None and maj.latest_release({"message": "x"}) is None


def test_adresses_venues_d_ailleurs_refusees():
    lat = maj.latest_release([rel("v0.13.0", url="https://exemple.com/piege",
                                  assets=[setup("0.13.0", url="https://exemple.com/Athena-Setup-0.13.0.exe")])])
    assert lat["url"] == maj.RELEASES_PAGE and lat["setup"] is None
    # installateur d'une autre version, ou empreinte absente / abîmée
    lat = maj.latest_release([rel("v0.13.0", assets=[setup("0.12.1")])])
    assert lat["setup"] is None
    lat = maj.latest_release([rel("v0.13.0", assets=[setup("0.13.0", digest=False)])])
    assert lat["setup"]["sha256"] is None
    a = setup("0.13.0"); a["digest"] = "sha256:zz"
    assert maj.latest_release([rel("v0.13.0", assets=[a])])["setup"]["sha256"] is None


def test_verification_disponible_et_gardee():
    gh = FauxGitHub(Rep(200, [rel("v0.12.1"), rel("v0.13.0", body="## Nouveautés\n- **Mise à jour** auto")]))
    res = maj.check("0.12.1 bêta", http=gh, now=1000)
    assert res["available"] and res["latest"]["version"] == "0.13.0" and res["current"] == "0.12.1" and not res["error"]
    url, headers = gh.calls[0]
    assert url == maj.API_URL and headers["User-Agent"] == "Athena"            # rien de personnel envoyé
    st = maj.saved_state()
    assert st["checked"] == 1000 and st["latest"]["version"] == "0.13.0"
    assert maj.describe("0.13.0", st)["available"] is False                      # déjà à jour
    assert maj.describe("0.14.0", st)["available"] is False                      # version de développement plus récente
    assert maj.describe("", st)["available"] is False                            # version inconnue : rien proposé


def test_erreurs_gardent_ce_qu_on_savait():
    maj.check("0.12.1", http=FauxGitHub(Rep(200, [rel("v0.13.0")])), now=1000)
    res = maj.check("0.12.1", http=FauxGitHub(exc=OSError("réseau")), now=2000)
    assert "ne répond pas" in res["error"] and res["available"] and res["latest"]["version"] == "0.13.0"
    assert "limite" in maj.check("0.12.1", http=FauxGitHub(Rep(403)), now=3000)["error"]
    assert "code 500" in maj.check("0.12.1", http=FauxGitHub(Rep(500)), now=3000)["error"]
    assert "illisible" in maj.check("0.12.1", http=FauxGitHub(Rep(200, bad_json=True)), now=3000)["error"]
    assert "illisible" in maj.check("0.12.1", http=FauxGitHub(Rep(200, {"message": "x"})), now=3000)["error"]


def test_une_fois_par_jour_et_trois_heures_apres_un_echec():
    assert maj.due(now=5000)                                                     # jamais vérifié
    maj.check("0.12.1", http=FauxGitHub(Rep(200, [rel("v0.12.1")])), now=10000)
    assert not maj.due(now=10000 + 3600) and maj.due(now=10000 + maj.CHECK_EVERY)
    assert maj.due(now=5000)                                                     # horloge revenue en arrière
    maj.check("0.12.1", http=FauxGitHub(exc=OSError()), now=20000)
    assert not maj.due(now=20000 + 3600) and maj.due(now=20000 + maj.RETRY_AFTER_ERROR)


def test_etat_abime_dans_la_base():
    import db
    db.put(maj.NS, maj.KEY, {"checked": "hier", "error": 3, "latest": {"version": "abc", "url": "https://x"}})
    assert maj.saved_state() == {"checked": 0, "error": "", "latest": None}
    db.put(maj.NS, maj.KEY, {"checked": 5, "latest": {"version": "0.13.0", "url": "https://exemple.com",
                                                       "setup": {"url": "https://exemple.com/x.exe", "name": "x"}}})
    lat = maj.saved_state()["latest"]
    assert lat["url"] == maj.RELEASES_PAGE and lat["setup"] is None and lat["notes"] == ""


def test_texte_des_nouveautes():
    txt = maj.clean_notes("## Nouveautés\n\n\n\n- **Fenêtre** de rappel\n* `maj.py` [lien](https://x) ![img](y.png)")
    assert txt == "Nouveautés\n\n• Fenêtre de rappel\n• maj.py lien img"
    long = maj.clean_notes(("ligne\n" * 400), limit=100)
    assert len(long) <= 103 and long.endswith("…")


def test_installation_git(tmp_path):
    app = tmp_path / "app"; app.mkdir()
    assert not maj.is_git_install(str(app))
    (tmp_path / ".git").mkdir()
    assert maj.is_git_install(str(app))


# ------------------------------------------------------------------ téléchargement vérifié et lancement de l'installateur
import hashlib
import threading

EXE = b"MZ" + b"\x00" * 300000 + b"fin"
GOOD = hashlib.sha256(EXE).hexdigest()


class Flux:
    def __init__(self, code=200, data=b"", text="", length=True, boom_after=None):
        self.status_code, self._data, self.text, self._boom = code, data, text, boom_after
        self.headers = {"Content-Length": str(len(data))} if length else {}

    def iter_content(self, size):
        for i in range(0, len(self._data), size):
            if self._boom is not None and i >= self._boom: raise ConnectionError("coupé")
            yield self._data[i:i + size]


class FauxTelechargement:
    def __init__(self, files):
        self.files, self.calls = files, []

    def get(self, url, stream=False, timeout=None, headers=None):
        self.calls.append(url)
        rep = self.files.get(url)
        if isinstance(rep, Exception): raise rep
        return rep or Flux(404)


def asset(version="0.13.0", sha=GOOD, sha_file=False):
    s = {"name": f"Athena-Setup-{version}.exe", "url": f"{DL}v{version}/Athena-Setup-{version}.exe", "sha256": sha,
         "sha_url": f"{DL}v{version}/Athena-Setup-{version}.exe.sha256" if sha_file else None, "size": len(EXE)}
    return s


def test_telechargement_verifie(tmp_path):
    s = asset(); seen = []
    http = FauxTelechargement({s["url"]: Flux(data=EXE)})
    path = maj.download_setup(s, dest_dir=str(tmp_path), progress=lambda g, t: seen.append((g, t)), http=http)
    assert open(path, "rb").read() == EXE and path.endswith("Athena-Setup-0.13.0.exe")
    assert seen[-1] == (len(EXE), len(EXE)) and len(seen) >= 2
    assert [p.name for p in tmp_path.iterdir()] == ["Athena-Setup-0.13.0.exe"]          # aucun .part restant


def test_empreinte_du_fichier_sha256_en_secours(tmp_path):
    s = asset(sha=None, sha_file=True)
    http = FauxTelechargement({s["sha_url"]: Flux(text=f"{GOOD.upper()}  Athena-Setup-0.13.0.exe\n"), s["url"]: Flux(data=EXE)})
    assert maj.download_setup(s, dest_dir=str(tmp_path), http=http)


def test_rien_garde_si_quelque_chose_cloche(tmp_path):
    import pytest
    def fails(setup, files, msg):
        with pytest.raises(maj.MajError, match=msg):
            maj.download_setup(setup, dest_dir=str(tmp_path), http=FauxTelechargement(files))
        assert list(tmp_path.iterdir()) == []                                          # rien de gardé, rien de lancé
    s = asset()
    fails(asset(sha=None), {}, "Empreinte de l'installateur introuvable")             # ni digest ni .sha256
    fails(asset(sha=None, sha_file=True), {}, "Empreinte")                             # .sha256 absent (404)
    fails(asset(sha="b" * 64), {s["url"]: Flux(data=EXE)}, "ne correspond pas")        # fichier modifié
    bad = b"PK" + EXE[2:]
    fails(asset(sha=hashlib.sha256(bad).hexdigest()), {s["url"]: Flux(data=bad)}, "pas un programme Windows")
    fails(s, {s["url"]: Flux(403)}, "code 403")
    fails(s, {s["url"]: OSError("réseau")}, "ne répond pas")
    fails(s, {s["url"]: Flux(data=EXE, boom_after=262144)}, "interrompu")
    big = Flux(data=EXE); big.headers["Content-Length"] = str(maj.SETUP_MAX + 1)
    fails(s, {s["url"]: big}, "anormalement gros")
    fails({**s, "url": "https://exemple.com/Athena-Setup-0.13.0.exe"}, {}, "introuvable")
    fails({**s, "name": "autre.exe"}, {}, "introuvable")
    ev = threading.Event(); ev.set()
    with pytest.raises(maj.MajError, match="annulé"):
        maj.download_setup(s, dest_dir=str(tmp_path), cancel=ev, http=FauxTelechargement({s["url"]: Flux(data=EXE)}))
    assert list(tmp_path.iterdir()) == []


def test_sha256_et_fichier_sha_dans_la_liste_des_versions():
    r = rel("v0.13.0", assets=[setup("0.13.0", digest=False),
                               {"name": "Athena-Setup-0.13.0.exe.sha256", "browser_download_url": f"{DL}v0.13.0/Athena-Setup-0.13.0.exe.sha256"}])
    st = maj.latest_release([r])["setup"]
    assert st["sha256"] is None and st["sha_url"].endswith(".exe.sha256")
    assert maj._valid_latest(maj.latest_release([r]))["setup"]["sha_url"] == st["sha_url"]


def test_type_d_installation(tmp_path):
    app = tmp_path / "Athena" / "app"; app.mkdir(parents=True)
    assert maj.install_kind(str(app)) == "zip"
    (tmp_path / "Athena" / "unins000.exe").write_bytes(b"MZ")
    assert maj.install_kind(str(app)) == "exe"
    (app / ".git").mkdir()
    assert maj.install_kind(str(app)) == "git"


def test_script_d_installation_sans_injection():
    import base64
    script = maj.install_script(r"C:\Users\Zoé O'Hara\AppData\Local\Temp\Athena-maj\Athena-Setup-0.13.0.exe", r"C:\Athena", 4242, r"C:\x\l.log")
    assert "Wait-Process -Id 4242" in script and "'C:\\Users\\Zoé O''Hara\\" in script          # apostrophe doublée
    assert "'/DIR=\"C:\\Athena\"'" in script and "'/RELANCER=1'" in script and "'/SILENT'" in script
    calls = []
    maj.launch_installer(r"C:\t\Athena-Setup-0.13.0.exe", root=r"C:\Athena", pid=7, popen=lambda args, **k: calls.append((args, k)))
    args, kw = calls[0]
    assert args[0].lower().endswith(r"windowspowershell\v1.0\powershell.exe") and "-EncodedCommand" in args
    decoded = base64.b64decode(args[-1]).decode("utf-16-le")
    assert "Wait-Process -Id 7" in decoded and "Athena-Setup-0.13.0.exe" in decoded
    assert kw["creationflags"] & 0x08000000                                                   # CREATE_NO_WINDOW : aucune fenêtre


def test_nettoyage_des_installateurs_telecharges(tmp_path):
    for n in ("Athena-Setup-0.12.0.exe", "Athena-Setup-0.12.1.exe", "Athena-Setup-0.13.0.exe", "Athena-Setup-0.13.0.exe.part",
              "installation-maj.log", "autre.txt"):
        (tmp_path / n).write_bytes(b"x")
    assert maj.clean_downloads("0.12.1 bêta", dest_dir=str(tmp_path)) == 4
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Athena-Setup-0.13.0.exe", "autre.txt"]    # pas encore installée : gardée
    assert maj.clean_downloads("0.12.1", dest_dir=str(tmp_path / "absent")) == 0
