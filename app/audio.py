"""Audio d'Athena : appareils, mot de réveil (Vosk), voix (Kokoro), transcription (Whisper), lecture des phrases,
détection de la parole (Silero) et carillons.

Les réglages viennent de config.py (`config.WHISPER_PORT`...), lus au moment de l'appel.
"""
import atexit, collections, io, os, queue, shutil, subprocess, tempfile, threading, time
import numpy as np
import requests
import sounddevice as sd
import soundfile as sf
from kokoro_onnx import Kokoro, EspeakConfig
from vosk import Model as VoskModel
import config
import plateforme

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)          # masque la console des sous-programmes sous Windows

_DEFAULT_DEVICE_NAMES = ("sound mapper", "mappeur de sons", "pilote de capture audio principal", "pilote audio principal",
                         "primary sound")   # entrées « virtuelles » de Windows : on propose à la place « Par défaut de Windows »
# Linux (ALSA, derrière PipeWire ou PulseAudio) : les entrées « hw: » ouvrent la carte son en direct, en concurrence avec PipeWire
# (souvent « occupée ») ; « default », « pipewire », « pulse » passent par le serveur de son : on garde seulement celles-là et
# les appareils nommés par le serveur de son. Le choix fin du micro se fait alors dans les Paramètres du bureau (à affiner en essai réel).
_LINUX_HIDDEN = ("(hw:", "(plughw:", "sysdefault", "dmix", "dsnoop", "front:", "surround", "iec958", "spdif", "hdmi:", "lavrate",
                 "samplerate", "speexrate", "upmix", "vdownmix", "jack", "oss", "null")


def _hidden(name):
    low = name.lower()
    if any(k in low for k in _DEFAULT_DEVICE_NAMES): return True
    return plateforme.LINUX and any(k in low for k in _LINUX_HIDDEN)


def list_audio_devices():
    """Micros et sorties du pilote audio principal de Windows (les autres pilotes montrent les mêmes appareils en double).
    Retourne {"input": [noms], "output": [noms], "default_input": nom, "default_output": nom}."""
    out = {"input": [], "output": [], "default_input": "", "default_output": ""}
    try:
        api = sd.default.hostapi
        for d in sd.query_devices():
            if d["hostapi"] != api or _hidden(d["name"]): continue
            if d["max_input_channels"] > 0 and d["name"] not in out["input"]: out["input"].append(d["name"])
            if d["max_output_channels"] > 0 and d["name"] not in out["output"]: out["output"].append(d["name"])
        for kind, key in (("input", "default_input"), ("output", "default_output")):
            try: out[key] = sd.query_devices(kind=kind)["name"]
            except Exception: pass
    except Exception as e:
        print(f"[Audio] liste des appareils impossible : {e}")
    return out


def find_device(name, channels_key):
    """Numéro de l'appareil portant ce nom (None = défaut de Windows) ; channels_key = "max_input_channels" ou "max_output_channels"."""
    if not name: return None
    try:
        devices = sd.query_devices(); api = sd.default.hostapi
    except Exception:
        return None
    candidates = [(i, d) for i, d in enumerate(devices) if d[channels_key] > 0]
    for test in (lambda d: d["name"] == name and d["hostapi"] == api, lambda d: d["name"] == name,
                 lambda d: name.lower() in d["name"].lower()):
        for i, d in candidates:
            if test(d): return i
    return None


# =====================================================================================
#  ÉTAPE 2 : Whisper en serveur permanent
# =====================================================================================
def load_vosk(path):
    """Charge le modèle Vosk. Sous Windows, Vosk ne sait pas ouvrir un chemin qui contient un accent (ex. C:\\Users\\André) : il dit seulement
    « Failed to create a model ». Dans ce cas on se place un instant dans le dossier du modèle et on lui donne un chemin sans accent (« . »)."""
    missing = [f for f in ("am/final.mdl", "conf/model.conf", "graph/Gr.fst", "ivector/final.ie") if not os.path.isfile(os.path.join(path, f))]
    if missing:
        raise RuntimeError(f"le modèle Vosk est absent ou incomplet dans {path} : relance {plateforme.INSTALLATEUR}")
    if path.isascii(): return VoskModel(path)
    before = os.getcwd()
    os.chdir(path)
    try: return VoskModel(".")
    finally: os.chdir(before)


ESPEAK_COPY_DIR = os.path.join(os.environ.get("ProgramData") or r"C:\ProgramData", "Athena")     # effacé par desinstaller.ps1

def load_kokoro():
    """Charge Kokoro. Son composant espeak (la prononciation) ne sait pas lire un chemin avec un accent, ou très long, et il ARRÊTE alors
    tout le programme. Dans ce cas ses données (18 Mo) sont copiées une fois dans un dossier au nom simple."""
    import espeakng_loader
    from importlib.metadata import version
    data = str(espeakng_loader.get_data_path())
    if plateforme.WINDOWS and not (data.isascii() and len(data) < 200):          # problème propre à Windows (chemins non UTF-8)
        copy = os.path.join(ESPEAK_COPY_DIR, "espeak-" + version("espeakng-loader"))
        if not os.path.isfile(os.path.join(copy, "phontab")):
            try:
                os.makedirs(ESPEAK_COPY_DIR, exist_ok=True)
                tmp = copy + f".tmp{os.getpid()}"
                shutil.copytree(data, os.path.join(tmp, "d"))
                os.rename(os.path.join(tmp, "d"), copy)             # en dernier : jamais de copie à moitié faite
                os.rmdir(tmp)
            except OSError as e:
                raise RuntimeError(f"le dossier d'Athena contient un accent dans son chemin, et je n'ai pas pu copier les données de la voix "
                                   f"dans {ESPEAK_COPY_DIR} ({e}). Installe Athena dans un dossier sans accent, par exemple C:\\Athena") from e
        data = copy
    return Kokoro(config.KOKORO_MODEL, config.KOKORO_VOICES, espeak_config=EspeakConfig(data_path=data))


# --- Lecture des sons -------------------------------------------------------------------------------------------------------------
# sounddevice garde UN flux de lecture commun (sd.play / sd.stop). L'arrêter depuis un autre fil pendant qu'il joue abîme sa mémoire et
# ferme Athena d'un coup, sans message (constaté le 19/12/2026 : bouton Stop pendant une routine ; reproduit : erreur 0xc0000374).
# Tout passe donc par play_sound (un son à la fois) et stop_sound (demande l'arrêt sans toucher au flux) : seul le fil qui joue
# appelle sd.play et sd.stop.
_sound_lock = threading.Lock()
_stop_requests = 0


def play_sound(samples, sr, device=None):
    """Joue des échantillons et attend la fin, ou un stop_sound(). Lève sd.PortAudioError si la sortie ne s'ouvre pas (à l'appelant de
    réessayer avec la sortie par défaut de Windows)."""
    with _sound_lock:
        asked = _stop_requests
        sd.play(samples, sr, device=device)
        try:
            stream = sd.get_stream()
            while stream.active and _stop_requests == asked:
                time.sleep(0.02)
        finally:
            sd.stop()                                    # toujours dans le fil qui a lancé la lecture


def stop_sound():
    """Coupe le son en cours (voix, carillon) depuis n'importe quel fil : le fil qui joue s'arrête dans les 20 ms."""
    global _stop_requests
    _stop_requests += 1


class WhisperService:
    """Garde le modèle Whisper chargé dans un whisper-server local.
    Avant : whisper-cli rechargeait le modèle (~1 Go) à chaque phrase.
    Si le serveur ne démarre pas, on revient automatiquement à whisper-cli."""

    def __init__(self, log):
        self._log = log
        self.url = f"http://{config.WHISPER_HOST}:{config.WHISPER_PORT}"
        self.proc = None
        self.use_server = False
        self._logf = None
        self._atexit_registered = False

    def _alive(self):
        try:
            return requests.get(self.url + "/", timeout=1).status_code < 500
        except requests.RequestException:
            return False

    def launch(self):
        """Démarre le serveur SANS attendre : le modèle charge pendant qu'on charge Kokoro et Vosk."""
        if self._alive():
            # Probablement un serveur resté ouvert d'un lancement précédent : on le réutilise.
            self._log("[Whisper] Serveur déjà actif sur le port, réutilisé.")
            self.use_server = True
            return
        if not os.path.isfile(config.WHISPER_SERVER_BIN):
            self._log(f"[Whisper] {config.WHISPER_SERVER_BIN} introuvable : repli sur whisper-cli (plus lent).")
            return
        try:
            # Sortie redirigée vers un fichier : un PIPE jamais lu finirait par bloquer le serveur.
            self._logf = open(config.WHISPER_LOG, "w", encoding="utf-8", errors="replace")
            # Lancé DANS le dossier du modèle avec un nom court : Whisper plante si le chemin contient un accent (ex. C:\\Users\\André).
            self.proc = subprocess.Popen(
                [config.WHISPER_SERVER_BIN, "-m", os.path.basename(config.WHISPER_MODEL), "-l", "fr", "-t", str(config.WHISPER_THREADS),
                 "--host", config.WHISPER_HOST, "--port", str(config.WHISPER_PORT)],
                stdout=self._logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW,
                cwd=os.path.dirname(config.WHISPER_MODEL) or None)
            if not self._atexit_registered:
                atexit.register(self.shutdown)   # le serveur s'arrête aussi si on ferme la fenêtre
                self._atexit_registered = True
            self._log("[Whisper] Démarrage du serveur...")
        except OSError as e:
            self._log(f"[Whisper] Impossible de lancer le serveur ({e}) : repli sur whisper-cli.")
            self._close_log()
            self.proc = None

    def wait_ready(self, should_continue):
        if self.use_server: return True
        if not self.proc: return False
        deadline = time.time() + config.WHISPER_STARTUP_TIMEOUT
        while time.time() < deadline and should_continue():
            rc = self.proc.poll()
            if rc is not None:
                self._log(f"[Whisper] Le serveur s'est arrêté (code {rc}). Détails : {config.WHISPER_LOG}. Repli sur whisper-cli.")
                self.proc = None
                self._close_log()
                return False
            if self._alive():
                self.use_server = True
                self._log("[Whisper] Serveur prêt.")
                return True
            time.sleep(0.3)
        if should_continue():
            self._log(f"[Whisper] Serveur trop long à démarrer (> {config.WHISPER_STARTUP_TIMEOUT}s). Repli sur whisper-cli.")
        self.shutdown()
        return False

    def transcribe(self, audio):
        if self.use_server:
            try:
                return self._transcribe_server(audio)
            except Exception as e:
                self._log(f"[Whisper] Erreur serveur ({e}), repli sur whisper-cli pour cette phrase.")
                if self.proc is not None and self.proc.poll() is not None:
                    self._log("[Whisper] Le serveur est tombé : whisper-cli sera utilisé jusqu'au prochain démarrage.")
                    self.use_server = False
                    self.proc = None
        return self._transcribe_cli(audio)

    def _transcribe_server(self, audio):
        buf = io.BytesIO()
        sf.write(buf, audio, config.SAMPLE_RATE, format="WAV", subtype="PCM_16")   # en mémoire, plus de fichier temporaire
        r = requests.post(self.url + "/inference",
                          files={"file": ("audio.wav", buf.getvalue(), "audio/wav")},
                          data={"response_format": "json", "temperature": "0.0", "language": "fr", **({"prompt": config.WHISPER_PROMPT} if config.WHISPER_PROMPT else {})},
                          timeout=config.WHISPER_REQUEST_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        if "error" in data: raise RuntimeError(data["error"])
        return " ".join(data.get("text", "").split())

    def _transcribe_cli(self, audio):
        # Fichier temporaire à côté du modèle et noms courts : comme le serveur, whisper-cli ne lit pas un chemin avec un accent.
        folder = os.path.dirname(os.path.abspath(config.WHISPER_MODEL))
        # L'installateur ne met whisper-cli que dans whisper-cpu, à côté du serveur.
        exe = config.WHISPER_BIN if os.path.isfile(config.WHISPER_BIN) else os.path.join(os.path.dirname(config.WHISPER_SERVER_BIN), plateforme.exe("whisper-cli"))
        env = os.environ.copy()
        env.setdefault("VK_LOADER_LAYERS_DISABLE", "~implicit~")        # comme pour Ollama : un module de capture vidéo le ferait planter
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False, dir=folder) as f:
                tmp = f.name
                sf.write(f, audio, config.SAMPLE_RATE, format="WAV", subtype="PCM_16")
            r = subprocess.run([exe, "-m", os.path.basename(config.WHISPER_MODEL), "-f", os.path.basename(tmp), "-l", "fr", "-t", str(config.WHISPER_THREADS), "-nt", "-np"] + (["--prompt", config.WHISPER_PROMPT] if config.WHISPER_PROMPT else []),
                               capture_output=True, text=True, encoding="utf-8", errors="replace", check=True, creationflags=_NO_WINDOW, cwd=folder, env=env)
            return r.stdout.strip()
        except Exception as e:
            self._log(f"[Whisper] {e}")
            return ""
        finally:
            if tmp: os.unlink(tmp)

    def _close_log(self):
        if self._logf:
            try: self._logf.close()
            except Exception: pass
            self._logf = None

    def shutdown(self):
        """Arrête le serveur qu'on a lancé (libère la mémoire GPU). Sans effet s'il a été réutilisé."""
        self.use_server = False
        proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired: proc.kill()
        self._close_log()


# =====================================================================================
#  ÉTAPE 2 : voix en pipeline
# =====================================================================================
class SpeechPipeline:
    """Deux threads : l'un synthétise, l'autre joue.
    La phrase N+1 est générée pendant que la phrase N est lue, et le LLM continue
    à écrire pendant qu'Athena parle (avant, tout se faisait à la suite)."""

    def __init__(self, synth_fn, play_fn, stop_audio_fn, speaking_event, log):
        self._synth, self._play, self._stop_audio = synth_fn, play_fn, stop_audio_fn
        self._speaking, self._log = speaking_event, log
        self._text_q, self._audio_q = queue.Queue(), queue.Queue()
        self._lock = threading.Lock()
        self._pending = 0
        self._gen = 0                       # incrémenté à chaque annulation : les éléments anciens sont ignorés
        self._idle = threading.Event(); self._idle.set()
        self._threads = [threading.Thread(target=self._synth_loop, daemon=True),
                         threading.Thread(target=self._play_loop, daemon=True)]
        for t in self._threads: t.start()

    def say(self, text):
        with self._lock:
            self._pending += 1
            self._idle.clear()
            self._speaking.set()
            gen = self._gen
        self._text_q.put((gen, text))

    def wait(self, timeout=None):
        return self._idle.wait(timeout)

    def is_idle(self):
        return self._idle.is_set()

    def cancel(self):
        with self._lock:
            self._gen += 1
        try: self._stop_audio()
        except Exception: pass

    def shutdown(self):
        self.cancel()
        self._text_q.put(None)

    def _done_one(self):
        with self._lock:
            self._pending -= 1
            if self._pending <= 0:
                self._pending = 0
                self._idle.set()
                self._speaking.clear()

    def _synth_loop(self):
        while True:
            item = self._text_q.get()
            if item is None:
                self._audio_q.put(None)
                return
            gen, text = item
            if gen != self._gen:
                self._done_one(); continue
            try:
                result = self._synth(text)
            except Exception as e:
                self._log(f"[TTS Error] {e}")
                result = None
            if result is None or gen != self._gen:
                self._done_one(); continue
            self._audio_q.put((gen, result))

    def _play_loop(self):
        while True:
            item = self._audio_q.get()
            if item is None: return
            gen, (samples, sr) = item
            try:
                if gen == self._gen:
                    self._play(samples, sr)
            except Exception as e:
                self._log(f"[Audio] {e}")
            finally:
                self._done_one()


# =====================================================================================
#  ÉTAPE 3 : détection de parole Silero
# =====================================================================================
class SileroVAD:
    """Donne, pour chaque morceau de 32 ms, la probabilité (de 0 à 1) que ce soit de la parole.
    Contrairement à l'ancien seuil de volume, il distingue la voix d'un bruit (clavier, ventilateur)
    et ne prend pas une pause de réflexion pour une fin de phrase."""

    def __init__(self, path):
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1      # petit modèle : 1 cœur suffit, le reste est pour Whisper
        opts.inter_op_num_threads = 1
        self._session = ort.InferenceSession(path, sess_options=opts, providers=["CPUExecutionProvider"])
        self._sr = np.array(config.SAMPLE_RATE, dtype=np.int64)
        self.reset()
        self.prob(np.zeros(config.VAD_WINDOW, dtype=np.float32))   # essai à blanc : échoue tout de suite si le modèle est inutilisable
        self.reset()

    def reset(self):
        """Oublie ce qui précède (à appeler au début d'une nouvelle écoute)."""
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, config.VAD_CONTEXT), dtype=np.float32)

    def prob(self, window):
        """window : VAD_WINDOW échantillons float32 compris entre -1 et 1."""
        x = np.concatenate([self._context, window.reshape(1, -1)], axis=1)
        out, self._state = self._session.run(None, {"input": x, "state": self._state, "sr": self._sr})
        self._context = x[:, -config.VAD_CONTEXT:]
        return float(out[0][0])


class UtteranceDetector:
    """Découpe le flux du micro en phrases. On lui donne les morceaux (int16, VAD_WINDOW échantillons)
    un par un avec feed() ; il répond None tant qu'il faut continuer, puis :
      ("audio", son)  quand la phrase est terminée (self.reason dit pourquoi),
      ("timeout", None) si personne n'a parlé pendant `timeout` secondes."""

    WIN_S = config.VAD_WINDOW / config.SAMPLE_RATE
    SILENCE_WINDOWS = int(round(config.VAD_SILENCE_DURATION / WIN_S))
    MAX_WINDOWS = int(round(config.VAD_MAX_DURATION / WIN_S))
    MIN_SPEECH_WINDOWS = int(round(config.VAD_MIN_SPEECH / WIN_S))

    def __init__(self, vad, gain, timeout):
        self.vad, self.gain = vad, gain
        self.timeout_windows = int(round(timeout / self.WIN_S))
        self.waited = 0                      # morceaux sans parole depuis le début de l'écoute
        self.reason = ""
        self.pre_roll = collections.deque(maxlen=config.VAD_PRE_ROLL)
        self.vad.reset()
        self._restart()

    def _restart(self):
        self.speaking = False
        self.voiced_run = 0
        self.recording = []
        self.silence_n = 0                   # morceaux de silence consécutifs depuis la dernière parole
        self.pre_roll.clear()

    def reset_stream(self):
        """Après une coupure du flux (Athena a parlé) : on repart d'un état propre."""
        self.vad.reset()
        self._restart()

    def feed(self, window):
        x = np.clip(window.astype(np.float32) * self.gain, -32768, 32767) / 32768.0
        p = self.vad.prob(x)

        if not self.speaking:
            self.pre_roll.append(window)
            if p >= config.VAD_SPEECH_PROB:
                self.voiced_run += 1
                if self.voiced_run >= config.VAD_START_WINDOWS:
                    self.speaking = True
                    self.recording = list(self.pre_roll)
                    self.silence_n = 0
            else:
                self.voiced_run = 0
                self.waited += 1
                if self.waited >= self.timeout_windows:
                    return ("timeout", None)
            return None

        self.recording.append(window)
        if p >= config.VAD_SPEECH_PROB: self.silence_n = 0
        elif p < config.VAD_SILENCE_PROB: self.silence_n += 1
        # entre les deux seuils : on ne change rien (évite de couper sur une hésitation du détecteur)

        if self.silence_n >= self.SILENCE_WINDOWS:
            if len(self.recording) - self.silence_n < self.MIN_SPEECH_WINDOWS:
                self.vad.reset()
                self._restart()              # simple bruit trop court : on continue d'écouter
                return None
            self.reason = f"fin après {config.VAD_SILENCE_DURATION:.1f}s de silence"
            return ("audio", self._finish())
        if len(self.recording) >= self.MAX_WINDOWS:
            self.reason = "durée maximale atteinte"
            return ("audio", self._finish())
        return None

    def _finish(self):
        """Assemble la phrase en retirant l'essentiel du silence final (Whisper hallucine parfois dessus)."""
        trim = max(0, self.silence_n - config.VAD_KEEP_TAIL)
        rec = self.recording[:len(self.recording) - trim] if trim else self.recording
        return np.concatenate(rec)


# =====================================================================================
#  Moteur
# =====================================================================================
def make_chime(notes, sr, tail=0.6, decay=7.0, volume=0.35):
    """Carillon doux synthétisé : `notes` = [(fréquence en Hz, départ en secondes), ...].
    Chaque note = un son de cloche (fondamentale + 2 harmoniques faibles), attaque de 8 ms puis extinction
    progressive (pas de coupure sèche, donc pas de « clic » ni de timbre agressif). Renvoie des int16 mono."""
    total = max(start for _, start in notes) + tail
    out = np.zeros(int(sr * total) + 1, dtype=np.float64)
    for freq, start in notes:
        n = int(sr * tail)
        t = np.arange(n) / sr
        tone = np.sin(2*np.pi*freq*t) + 0.30*np.sin(2*np.pi*freq*2*t) + 0.12*np.sin(2*np.pi*freq*3.01*t)
        env = np.minimum(t / 0.008, 1.0) * np.exp(-decay * t) * np.minimum((tail - t) / 0.05, 1.0)   # attaque courte, extinction, fondu final
        i = int(sr * start)
        out[i:i + n] += tone * env
    peak = np.max(np.abs(out)) or 1.0
    return (out / peak * volume * 32767).astype(np.int16)


def chime_wav_bytes(samples, sr):
    """Habille des échantillons int16 mono en fichier WAV (en mémoire), pour winsound.PlaySound."""
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(samples.tobytes())
    return buf.getvalue()


WAKE_CHIME_NOTES = [(659.25, 0.0), (880.0, 0.10)]                      # mi5 puis la5 : « je t'écoute » (court, montant)
REMINDER_CHIME_NOTES = [(784.0, 0.0), (1046.5, 0.20), (1318.5, 0.40),  # sol5 do6 mi6, deux fois : arpège doux
                        (784.0, 1.5), (1046.5, 1.70), (1318.5, 1.90)]
