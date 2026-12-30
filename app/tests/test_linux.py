"""Chemins Linux du code (simulés sous Windows) : plateforme.py, coffre (clé principale), messagerie, mise à jour, diagnostic, micros.

Le chiffrement lui-même (AES-GCM) a besoin de la bibliothèque cryptography, installée seulement sous Linux : ce test-là est sauté
ailleurs. Aucun vrai trousseau, aucun vrai programme n'est utilisé.
"""
import os
import sys
import types

import pytest

import audio
import coffre
import diagnostic
import maj
import mails
import plateforme


@pytest.fixture
def linux(monkeypatch):
    monkeypatch.setattr(plateforme, "WINDOWS", False)
    monkeypatch.setattr(plateforme, "LINUX", True)


def test_noms_et_chemins_sous_linux(linux, tmp_path, monkeypatch):
    assert plateforme.exe("whisper-server") == "whisper-server"
    assert plateforme.venv_python(str(tmp_path)) == os.path.join(str(tmp_path), "venv", "bin", "python")
    assert plateforme.venv_python(str(tmp_path), gui=True) == os.path.join(str(tmp_path), "venv", "bin", "python")
    assert plateforme.detached_kwargs() == {"start_new_session": True}
    monkeypatch.setenv("ATHENA_ESSAI_LINUX", "valeur")
    assert plateforme.user_variable("ATHENA_ESSAI_LINUX") == "valeur"
    monkeypatch.delenv("ATHENA_ESSAI_LINUX")
    assert plateforme.user_variable("ATHENA_ESSAI_LINUX") is None          # jamais le registre de Windows


def test_noms_sous_windows_inchanges():
    if not sys.platform == "win32": pytest.skip("Windows seulement")
    assert plateforme.exe("whisper-server") == "whisper-server.exe" and plateforme.exe("a.exe") == "a.exe"
    assert plateforme.venv_python("C:\\A", gui=True).endswith(os.path.join("venv", "Scripts", "pythonw.exe"))


def test_ouvrir_sous_linux_passe_par_xdg_open(linux, monkeypatch):
    lances = []
    monkeypatch.setattr(plateforme.shutil, "which", lambda n: "/usr/bin/xdg-open" if n == "xdg-open" else None)
    monkeypatch.setattr(plateforme.subprocess, "Popen", lambda args, **kw: lances.append((args, kw)))
    plateforme.open_target("https://example.org/")
    assert lances[0][0] == ["/usr/bin/xdg-open", "https://example.org/"] and lances[0][1]["start_new_session"]
    monkeypatch.setattr(plateforme.shutil, "which", lambda n: None)
    with pytest.raises(OSError):
        plateforme.open_target("https://example.org/")


class FauxTrousseau:
    def __init__(self, panne=False):
        self.valeurs, self.panne = {}, panne

    def get_password(self, service, user):
        if self.panne: raise RuntimeError("pas de trousseau")
        return self.valeurs.get((service, user))

    def set_password(self, service, user, value):
        if self.panne: raise RuntimeError("pas de trousseau")
        self.valeurs[(service, user)] = value


@pytest.fixture
def coffre_linux(monkeypatch, tmp_path):
    monkeypatch.setattr(coffre.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(coffre, "_key_cache", None)
    def poser(trousseau):
        monkeypatch.setitem(sys.modules, "keyring", trousseau)
        monkeypatch.setattr(coffre, "_key_cache", None)
    return poser


def test_cle_dans_le_trousseau(coffre_linux, tmp_path):
    t = FauxTrousseau(); coffre_linux(t)
    assert coffre.etat() == "aucune"
    cle = coffre._linux_key()
    assert len(cle) == 32 and ("Athena", "cle-coffre") in t.valeurs
    assert coffre.etat() == "trousseau" and not os.path.exists(coffre._key_file())      # aucune clé en clair sur le disque
    coffre_linux(t)
    assert coffre._linux_key() == cle                                                     # relue, pas recréée


def test_sans_trousseau_cle_dans_un_fichier_prive(coffre_linux):
    coffre_linux(FauxTrousseau(panne=True))
    cle = coffre._linux_key()
    assert coffre.etat() == "fichier" and os.path.isfile(coffre._key_file())
    coffre_linux(FauxTrousseau())                         # un trousseau qui apparaît plus tard : on garde la même clé (le fichier)
    assert coffre._linux_key() == cle


def test_trousseau_injoignable_jamais_de_nouvelle_cle(coffre_linux):
    t = FauxTrousseau(); coffre_linux(t)
    coffre._linux_key()
    t.panne = True; coffre_linux(t)
    with pytest.raises(coffre.CoffreError):
        coffre._linux_key()
    assert not os.path.exists(coffre._key_file())        # surtout pas une 2e clé, qui rendrait tout l'ancien contenu illisible
    t.panne = False; t.valeurs.clear(); coffre_linux(t)
    with pytest.raises(coffre.CoffreError):               # clé disparue du trousseau : erreur, pas une nouvelle clé
        coffre._linux_key()


def test_chiffrement_linux(coffre_linux):
    pytest.importorskip("cryptography")
    coffre_linux(FauxTrousseau())
    bloc = coffre.protect("Facture EDF 84,20 €".encode("utf-8"))
    assert bloc.startswith(b"ATL1") and b"EDF" not in bloc
    assert coffre.unprotect(bloc).decode("utf-8") == "Facture EDF 84,20 €"
    with pytest.raises(coffre.CoffreError):
        coffre.unprotect(b"\x01\x00\x00\x00" + b"bloc de Windows" * 4)
    abime = bytearray(bloc); abime[-1] ^= 1
    with pytest.raises(coffre.CoffreError):
        coffre.unprotect(bytes(abime))


def test_messagerie_sous_linux(monkeypatch, tmp_path):
    prog = tmp_path / "evolution"; prog.write_text("#!/bin/sh\n"); prog.chmod(0o755)
    apps = {"evolution": {"nom": "Evolution", "exe": "evolution", "args": ["-c", "mail"], "chemins": [str(prog)]}}
    monkeypatch.setattr(plateforme, "WINDOWS", False)
    monkeypatch.setattr(mails, "MAIL_APPS", apps)
    monkeypatch.setattr(mails.shutil, "which", lambda n: None)
    monkeypatch.setattr(mails.os, "access", lambda p, m: os.path.isfile(p))
    monkeypatch.setattr(mails.config, "THUNDERBIRD_EXE", "")
    assert mails.find_mail_app("evolution") == str(prog)
    assert mails.find_mail_app("inconnu") is None
    assert mails.prepare_mail_icons() == []                              # jamais de PowerShell sous Linux
    monkeypatch.setattr(mails.config, "MAIL_APP", str(prog))
    assert mails.mail_targets()[0]["exe"] == str(prog)


def test_mise_a_jour_sous_linux(linux, tmp_path):
    app = tmp_path / "app"; app.mkdir()
    assert maj.install_kind(str(app)) == "linux"
    assert maj.download_dir().endswith("Athena-maj")


def test_diagnostic_conseils_et_bibliotheques(linux):
    assert diagnostic.sous_linux("Relance Installer.bat (il installe ce qui manque).") == "Relance install.sh (il installe ce qui manque)."
    assert "install.sh" in diagnostic.sous_linux("relance Installer.bat ou Configurer.bat pour le créer")
    assert diagnostic.sous_linux("modele dans [llm] de app\\config.toml") == "modele dans [llm] de app/config.toml"
    plateforme.WINDOWS = True
    assert diagnostic.sous_linux("Relance Installer.bat.") == "Relance Installer.bat."
    plateforme.WINDOWS = False
    assert diagnostic.pour_ce_systeme("numpy>=2.0")
    assert diagnostic.pour_ce_systeme('keyring>=25 ; sys_platform == "linux"') == sys.platform.startswith("linux")
    assert diagnostic.pour_ce_systeme('pywin32 ; sys_platform != "linux"') != sys.platform.startswith("linux")


def test_diagnostic_carte_graphique_linux(linux, monkeypatch):
    sortie = ('00:02.0 "VGA compatible controller" "Advanced Micro Devices, Inc. [AMD/ATI]" "Navi 23 [Radeon RX 6650 XT]" -r00 "" ""\n'
              '00:1f.3 "Audio device" "Intel Corporation" "HD Audio" -r00 "" ""\n')
    def faux_run(args, **kw):
        if args[0] == "lspci": return types.SimpleNamespace(stdout=sortie)
        raise OSError("pas de nvidia-smi")
    monkeypatch.setattr(diagnostic.subprocess, "run", faux_run)
    monkeypatch.setattr(diagnostic.glob, "glob", lambda motif: ["/sys/class/drm/card1/device"])
    monkeypatch.setattr(diagnostic, "lire_fichier", lambda chemin: str(8 * 1024 ** 3) if chemin.endswith("mem_info_vram_total") else "")
    cartes = diagnostic.memoire_graphique()
    assert cartes == [("Advanced Micro Devices, Inc. [AMD/ATI] Navi 23 [Radeon RX 6650 XT]", 8.0, "")]


def test_micros_sous_linux_sans_les_entrees_brutes(monkeypatch):
    appareils = [{"name": n, "hostapi": 0, "max_input_channels": 2, "max_output_channels": 2}
                 for n in ("HDA Intel PCH: ALC892 Analog (hw:0,0)", "sysdefault", "pipewire", "pulse", "default", "dmix")]
    monkeypatch.setattr(plateforme, "LINUX", True)
    faux = types.SimpleNamespace(query_devices=lambda kind=None: appareils if kind is None else {"name": "default"},
                                 default=types.SimpleNamespace(hostapi=0))
    monkeypatch.setattr(audio, "sd", faux)
    liste = audio.list_audio_devices()
    assert liste["input"] == ["pipewire", "pulse", "default"] and liste["output"] == ["pipewire", "pulse", "default"]


def _plateforme_pour(platform, monkeypatch):
    """Copie neuve de plateforme.py lue comme sous `platform` (les mots des textes sont choisis à l'import)."""
    import importlib.util
    monkeypatch.setattr(sys, "platform", platform)
    spec = importlib.util.spec_from_file_location("plateforme_essai", plateforme.__file__)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def test_textes_sans_windows_sous_linux(monkeypatch):
    p = _plateforme_pour("linux", monkeypatch)
    mots = [p.DEFAUT, p.COFFRE, p.COMPTE, p.AUTRE_SESSION, p.VARIABLE, p.EXPLORATEUR, p.INSTALLATEUR, p.ANCIENNES_CLES]
    assert not any("Windows" in m or "setx" in m or ".bat" in m for m in mots)
    assert p.INSTALLATEUR == "install.sh" and p.DEFAUT == "du système"
    w = _plateforme_pour("win32", monkeypatch)
    assert w.DEFAUT == "de Windows" and w.INSTALLATEUR == "Installer.bat" and "setx" in w.ANCIENNES_CLES


def test_diagnostic_python_du_systeme_sous_linux(linux):
    niveau, texte, _ = diagnostic.verdict_python((3, 14, 4), True)
    assert niveau == diagnostic.OK and "3.14.4" in texte                 # Python de Linux Mint / Ubuntu 26.04 : accepté
    assert diagnostic.verdict_python((3, 11, 2), True)[0] == diagnostic.OK
    niveau, texte, conseil = diagnostic.verdict_python((3, 10, 12), True)
    assert niveau == diagnostic.FAIL and "3.11" in texte and "install.sh" in conseil and "3.12" not in conseil


def test_diagnostic_python_sous_windows_inchange(monkeypatch):
    monkeypatch.setattr(plateforme, "WINDOWS", True)
    monkeypatch.setattr(plateforme, "LINUX", False)
    assert diagnostic.verdict_python((3, 12, 10), True)[0] == diagnostic.OK
    niveau, texte, conseil = diagnostic.verdict_python((3, 14, 0), True)
    assert niveau == diagnostic.FAIL and "3.12" in texte and "Installer.bat" in conseil
    assert diagnostic.verdict_python((3, 12, 10), False)[0] == diagnostic.WARN


def test_diagnostic_pilote_de_la_carte_amd(linux, tmp_path, monkeypatch):
    carte = tmp_path / "card1" / "device"
    carte.mkdir(parents=True)
    (carte / "mem_info_vram_total").write_text(str(8573157376))
    monkeypatch.setattr(diagnostic.glob, "glob", lambda motif: [str(carte)])
    monkeypatch.setattr(diagnostic.os, "readlink", lambda chemin: "../../../bus/pci/drivers/amdgpu")
    sorties = {"lspci": '00:03.0 "VGA compatible controller" "Advanced Micro Devices, Inc. [AMD/ATI]" "Navi 23 [Radeon RX 6650 XT]"\n'}

    def faux_run(args, **kw):
        if args[0] not in sorties: raise OSError("absent")
        return types.SimpleNamespace(stdout=sorties[args[0]])
    monkeypatch.setattr(diagnostic.subprocess, "run", faux_run)
    (nom, mem, pilote), = diagnostic.memoire_graphique_linux()
    assert "6650" in nom and mem == 8.0 and pilote == "amdgpu"


def test_diagnostic_ignore_l_adresse_searxng_d_exemple():
    with open(os.path.join(os.path.dirname(diagnostic.__file__), "config.exemple.toml"), encoding="utf-8") as f:
        assert diagnostic.URL_EXEMPLE_SEARX in f.read()               # l'adresse fictive est bien celle du fichier d'exemple
    import configurer
    assert diagnostic.URL_EXEMPLE_SEARX == configurer.URL_EXEMPLE


import engine
_VRAI_ENSURE_OLLAMA = engine.ensure_ollama          # capturé avant que conftest.py ne le remplace


def test_service_ollama_attendu_plutot_qu_un_2e_serveur(linux, monkeypatch):
    reponses = iter([False, False, False, True])      # 1re vérification, puis le service répond au 3e essai
    monkeypatch.setattr(engine, "ollama_reachable", lambda *a: next(reponses))
    monkeypatch.setattr(plateforme, "system_service", lambda nom: nom == "ollama")
    monkeypatch.setattr(engine.time, "sleep", lambda s: None)
    monkeypatch.setattr(engine, "find_ollama", lambda: "/usr/local/bin/ollama")
    lances = []
    monkeypatch.setattr(engine.subprocess, "Popen", lambda *a, **k: lances.append(a))
    journal = []
    assert _VRAI_ENSURE_OLLAMA(log=journal.append) is True
    assert lances == [] and any("service du système" in l for l in journal)


def test_sans_service_ollama_lance_son_serveur(linux, monkeypatch, tmp_path):
    exe = tmp_path / "ollama"; exe.write_text("")
    reponses = iter([False, True])
    monkeypatch.setattr(engine, "ollama_reachable", lambda *a: next(reponses))
    monkeypatch.setattr(plateforme, "system_service", lambda nom: False)
    monkeypatch.setattr(engine.time, "sleep", lambda s: None)
    monkeypatch.setattr(engine, "find_ollama", lambda: str(exe))
    lances = []
    monkeypatch.setattr(engine.subprocess, "Popen", lambda args, **k: lances.append(args))
    assert _VRAI_ENSURE_OLLAMA(log=lambda m: None) is True
    assert lances == [[str(exe), "serve"]]


def test_service_systemd_jamais_sous_windows(monkeypatch):
    monkeypatch.setattr(plateforme, "LINUX", False)
    assert plateforme.system_service("ollama") is False
