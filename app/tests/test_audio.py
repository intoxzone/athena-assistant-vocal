"""Partie audio (audio.py) testée sans micro, sans haut-parleur et sans modèle : détection de fin de phrase,
carillons, liste des appareils, chargement de Vosk, adresse du serveur Whisper."""
import io
import wave

import numpy as np
import pytest

import audio
import config


class FauxVAD:
    """Remplace Silero : renvoie les probabilités de parole qu'on lui donne, une par morceau."""
    def __init__(self, probs): self.probs, self.resets = list(probs), 0
    def reset(self): self.resets += 1
    def prob(self, x): return self.probs.pop(0) if self.probs else 0.0


def morceau(valeur=100):
    return np.full(config.VAD_WINDOW, valeur, dtype=np.int16)


def ecouter(probs, timeout=10.0):
    """Donne autant de morceaux que de probabilités ; renvoie (résultat, détecteur, nombre de morceaux donnés)."""
    det = audio.UtteranceDetector(FauxVAD(probs), gain=1.0, timeout=timeout)
    for i in range(len(probs)):
        r = det.feed(morceau())
        if r is not None: return r, det, i + 1
    return None, det, len(probs)


def test_phrase_puis_silence():
    silence = audio.UtteranceDetector.SILENCE_WINDOWS
    parole = audio.UtteranceDetector.MIN_SPEECH_WINDOWS + 5
    r, det, donnes = ecouter([0.9] * parole + [0.0] * silence)
    assert r[0] == "audio" and "fin après" in det.reason
    assert donnes == parole + silence                     # coupé pile après la pause tolérée
    assert len(r[1]) % config.VAD_WINDOW == 0 and len(r[1]) < donnes * config.VAD_WINDOW   # silence final rogné


def test_hesitation_entre_les_seuils_ne_coupe_pas():
    silence = audio.UtteranceDetector.SILENCE_WINDOWS
    milieu = (config.VAD_SPEECH_PROB + config.VAD_SILENCE_PROB) / 2
    r, _, _ = ecouter([0.9] * 20 + [milieu] * (silence * 2))
    assert r is None                                       # ni parole ni silence franc : on attend


def test_bruit_trop_court_ignore():
    debut = config.VAD_START_WINDOWS
    r, det, _ = ecouter([0.9] * debut + [0.0] * audio.UtteranceDetector.SILENCE_WINDOWS)
    assert r is None and not det.speaking                  # on continue d'écouter


def test_personne_ne_parle():
    r, _, _ = ecouter([0.0] * 200, timeout=1.0)
    assert r == ("timeout", None)


def test_duree_maximale():
    r, det, _ = ecouter([0.9] * (audio.UtteranceDetector.MAX_WINDOWS + 10))
    assert r[0] == "audio" and det.reason == "durée maximale atteinte"


def test_carillon():
    sr = 24000
    son = audio.make_chime(audio.WAKE_CHIME_NOTES, sr)
    assert son.dtype == np.int16
    assert len(son) == int(sr * (0.10 + 0.6)) + 1
    assert abs(int(np.max(np.abs(son))) - int(0.35 * 32767)) <= 1    # volume voulu, sans saturation
    wav = audio.chime_wav_bytes(son, sr)
    with wave.open(io.BytesIO(wav)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, sr, len(son))


class FauxSD:
    class default: hostapi = 0
    def __init__(self, panne=False): self.panne = panne
    def query_devices(self, kind=None):
        if self.panne: raise OSError("pilote absent")
        if kind == "input": return {"name": "Micro casque"}
        if kind == "output": return {"name": "Haut-parleurs"}
        return [
            {"name": "Mappeur de sons Microsoft - Input", "hostapi": 0, "max_input_channels": 2, "max_output_channels": 0},
            {"name": "Micro casque", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0},
            {"name": "Micro casque", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0},
            {"name": "Micro casque (WASAPI)", "hostapi": 1, "max_input_channels": 1, "max_output_channels": 0},
            {"name": "Haut-parleurs", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2},
        ]


def test_liste_des_appareils(monkeypatch):
    monkeypatch.setattr(audio, "sd", FauxSD())
    assert audio.list_audio_devices() == {"input": ["Micro casque"], "output": ["Haut-parleurs"],
                                          "default_input": "Micro casque", "default_output": "Haut-parleurs"}


def test_liste_des_appareils_en_panne(monkeypatch, capsys):
    monkeypatch.setattr(audio, "sd", FauxSD(panne=True))
    assert audio.list_audio_devices() == {"input": [], "output": [], "default_input": "", "default_output": ""}
    assert "liste des appareils impossible" in capsys.readouterr().out


def test_vosk_incomplet(tmp_path):
    (tmp_path / "am").mkdir()
    with pytest.raises(RuntimeError, match="absent ou incomplet"):
        audio.load_vosk(str(tmp_path))


def test_whisper_lit_les_reglages_a_l_appel(monkeypatch):
    monkeypatch.setattr(config, "WHISPER_HOST", "127.0.0.1")
    monkeypatch.setattr(config, "WHISPER_PORT", 9999)
    assert audio.WhisperService(print).url == "http://127.0.0.1:9999"


def test_moteur_redonne_les_noms(engine):
    # ui_qt.py et les anciens scripts écrivent engine.make_chime, engine.list_audio_devices...
    for nom in ("make_chime", "list_audio_devices", "WhisperService", "SpeechPipeline", "UtteranceDetector", "REMINDER_CHIME_NOTES"):
        assert getattr(engine, nom) is getattr(audio, nom)


class FauxFlux:
    def __init__(self, duree): self.fin = __import__("time").monotonic() + duree
    @property
    def active(self): return __import__("time").monotonic() < self.fin


class FausseSortie:
    """Remplace sounddevice : note dans quel fil chaque play / stop est appelé (jamais de vraie carte son)."""
    class PortAudioError(Exception): pass
    def __init__(self, duree=0.3): self.duree, self.appels = duree, []
    def play(self, samples, sr, device=None):
        import threading
        if device == "absente": raise self.PortAudioError("sortie introuvable")
        self.appels.append(("play", threading.get_ident())); self.flux = FauxFlux(self.duree)
    def get_stream(self): return self.flux
    def stop(self):
        import threading
        self.appels.append(("stop", threading.get_ident()))


def test_stop_ne_touche_jamais_au_flux_depuis_un_autre_fil(monkeypatch):
    # Bug du 19/12/2026 : sd.stop() appelé par le bouton Stop pendant que la voix jouait fermait Athena d'un coup.
    import threading, time
    faux = FausseSortie(duree=5.0)
    monkeypatch.setattr(audio, "sd", faux)
    fil = threading.Thread(target=audio.play_sound, args=(np.zeros(10, dtype=np.float32), 24000))
    debut = time.monotonic(); fil.start(); time.sleep(0.1)
    audio.stop_sound()                                    # depuis CE fil (comme le bouton Stop)
    fil.join(2)
    assert not fil.is_alive() and time.monotonic() - debut < 1.0       # coupé tout de suite, pas après 5 s
    assert [a for a, _ in faux.appels] == ["play", "stop"]
    assert len({fil_id for _, fil_id in faux.appels}) == 1             # play et stop dans le même fil (celui qui joue)
    assert threading.get_ident() not in {fil_id for _, fil_id in faux.appels}


def test_son_joue_jusqu_au_bout_et_sortie_absente(monkeypatch):
    import time
    faux = FausseSortie(duree=0.2)
    monkeypatch.setattr(audio, "sd", faux)
    debut = time.monotonic(); audio.play_sound(np.zeros(10, dtype=np.float32), 24000)
    assert 0.15 < time.monotonic() - debut < 1.0
    with pytest.raises(faux.PortAudioError):              # l'appelant bascule alors sur la sortie par défaut
        audio.play_sound(np.zeros(10, dtype=np.float32), 24000, device="absente")
    audio.play_sound(np.zeros(10, dtype=np.float32), 24000)          # le verrou a bien été rendu après l'erreur
