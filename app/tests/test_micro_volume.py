"""Volume du micro réglé dans les réglages (onglet Audio) : retenu par micro dans prefs.json, prioritaire sur les profils de config.toml."""
import json


PROFILS = {"1": {"nom": "Casque", "vad_threshold": 700, "mic_gain": 7.0, "vosk_gain": 2.0, "speech_chunks": 2, "input_kw": "casque", "output_kw": ""}}


def test_sans_reglage_profil_ou_defaut(engine, monkeypatch):
    monkeypatch.setattr(engine, "PROFILES", PROFILS)
    assert engine.mic_gains("Micro casque USB") == (7.0, 2.0, "profil:Casque")
    assert engine.mic_gains("Webcam") == (engine.DEFAULT_MIC_GAIN, engine.DEFAULT_VOSK_GAIN, "defaut")
    # micro par défaut de Windows : le profil se reconnaît à son vrai nom
    assert engine.mic_gains("", "Casque gamer")[2] == "profil:Casque"


def test_reglage_retenu_par_micro(engine, monkeypatch):
    monkeypatch.setattr(engine, "PROFILES", PROFILS)
    engine.save_prefs({"audio": {"input": "Micro casque USB", "output": "", "confirmed": True}, "ui": {"sidebar": False}})
    assert engine.save_mic_gain("Micro casque USB", 10.5) is True
    mic, vosk, origin = engine.mic_gains("Micro casque USB")
    assert (mic, origin) == (10.5, "athena") and abs(vosk - 3.0) < 1e-9          # le mot « Athena » suit dans le même rapport (7 → 2)
    assert engine.mic_gains("Webcam")[2] == "defaut"                              # les autres micros ne changent pas
    prefs = engine.load_prefs()
    assert prefs["ui"] == {"sidebar": False} and prefs["audio"]["input"] == "Micro casque USB" and prefs["audio"]["gains"] == {"Micro casque USB": 10.5}
    engine.save_mic_gain("", 3)                                                   # micro par défaut de Windows : clé ""
    assert engine.mic_gains("", "Haut-parleur")[0] == 3.0
    assert engine.save_mic_gain("Micro casque USB", None) is True                # « Par défaut » : oublié
    assert engine.mic_gains("Micro casque USB") == (7.0, 2.0, "profil:Casque")


def test_valeurs_abimees_ignorees(engine):
    for bad in (0, 25, "fort", True, None, [3]):
        engine.save_prefs({"audio": {"gains": {"Micro": bad}}})
        assert engine.mic_gains("Micro")[2] == "defaut", bad
    engine.save_prefs({"audio": {"gains": "n'importe quoi"}}); assert engine.saved_mic_gain("Micro") is None
    engine.save_prefs({"audio": "abimé"}); assert engine.saved_mic_gain("Micro") is None
    assert engine.save_mic_gain("Micro", 4) is True                               # et on peut réécrire par-dessus
    for bad in (0.5, 21):
        try:
            engine.save_mic_gain("Micro", bad); assert False, bad
        except ValueError:
            pass


def test_moteur_prend_le_volume(engine, monkeypatch):
    monkeypatch.setattr(engine, "PROFILES", PROFILS)
    class FauxSd:
        default = type("D", (), {"hostapi": 0})
        @staticmethod
        def query_devices(*a, kind=None):
            devs = [{"name": "Micro casque USB", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0}]
            return devs[0] if kind else devs
    monkeypatch.setattr(engine, "sd", FauxSd)
    a = engine.AssistantEngine({})
    lignes = []; monkeypatch.setattr(a, "_log", lignes.append)
    a.set_audio_devices("Micro casque USB", None)
    assert (a.mic_gain, a.vosk_gain) == (7.0, 2.0) and "profil Casque" in lignes[-1]
    engine.save_mic_gain("Micro casque USB", 14)
    a.set_audio_devices("Micro casque USB", None)
    assert (a.mic_gain, a.vosk_gain) == (14.0, 4.0) and "réglés dans Athena" in lignes[-1]
