"""Réglages d'Athena : valeurs par défaut et lecture de config.toml.

Ce fichier est lu UNE fois, au démarrage (par engine.py). Les autres fichiers lisent les réglages ici
(`config.MODEL_NAME`, `config.ROOT`...). engine.py les redonne aussi sous leur nom habituel (`engine.MODEL_NAME`).
Pour changer un réglage, modifie config.toml (à côté de ce fichier), pas ce code.
"""
import os, re, tempfile, tomllib, unicodedata
import agenda                                   # ses délais viennent de [agenda] (appliqués après la lecture)
import veille                                   # ses réglages viennent de [veille] (appliqués après la lecture)

# Les valeurs ci-dessous sont les valeurs PAR DÉFAUT. Le fichier config.toml (à côté de ce fichier)
# les remplace au démarrage : pour changer un réglage, modifie config.toml plutôt que ce code.

# --- CHEMINS ---
# Tout Athena vit dans un seul dossier (ex. D:\Athena) : le code est dans « app » et les composants sont à côté (whisper, kokoro, vosk, silero, venv, ollama).
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WHISPER_BIN       = os.path.join(ROOT, "whisper", "whisper-cli.exe")     # repli si le serveur ne démarre pas
WHISPER_SERVER_BIN = os.path.join(ROOT, "whisper-cpu", "whisper-server.exe")  # ÉTAPE 2 : livré avec whisper.cpp
WHISPER_MODEL = os.path.join(ROOT, "whisper", "ggml-small-q5_1.bin")   # compromis : base = 0,5 s mais approximatif ; large-v3-turbo-q5_0 = ~8 s sur CPU
KOKORO_MODEL  = os.path.join(ROOT, "kokoro", "kokoro-v1.0.onnx")
KOKORO_VOICES = os.path.join(ROOT, "kokoro", "voices-v1.0.bin")
VOSK_MODEL    = os.path.join(ROOT, "vosk", "vosk-model-small-fr-0.22")

SAMPLE_RATE = 16000
OLLAMA_URL  = "http://localhost:11434/api/chat"
MODEL_NAME  = "qwen3.5:9b"
NUM_CTX     = 4096
KOKORO_VOICE = "ff_siwis"
KOKORO_SPEED = 1.1
KOKORO_LANG  = "fr-fr"
PRONUNCIATIONS = ["web=ouèb", "news=niouze", "e-mails=i-mèl", "e-mail=i-mèl", "emails=i-mèl", "email=i-mèl",
                  "mails=mèl", "mail=mèl", "football=foutbol"]   # « e-mail » AVANT « mail » : les règles s'appliquent dans l'ordre   # mots que la voix prononce mal : "mot=comme ça se prononce" (la voix seulement, jamais l'écran)
WAKE_WORD   = "athena"
USER_NAME   = ""                  # prénom dit dans la salutation vocale (« Salut <prénom> ») ; "" = simple « Salut » (réglage [ecoute] prenom)
HISTORY_KEEP_PRIVATE = False      # historique : garder en entier les échanges privés (mails, agenda) pour les rouvrir à l'identique ? Non par défaut (réglage [historique] garder_prive)
CHUNK_MS    = 80
CHUNK_SIZE  = int(SAMPLE_RATE * CHUNK_MS / 1000)
DEFAULT_MIC_GAIN     = 4.0        # volume du micro pour un appareil qu'aucun profil ne reconnaît
DEFAULT_VOSK_GAIN    = 1.0
FOLLOWUP_TIMEOUT     = 10.0
VAD_SILENCE_DURATION = 1.5        # pause (en secondes) tolérée au milieu d'une phrase avant de la considérer finie
VAD_MAX_DURATION     = 15.0

# --- ÉTAPE 3 : détection de parole Silero (remplace le simple seuil de volume) ---
SILERO_MODEL      = os.path.join(ROOT, "silero", "silero_vad.onnx")
VAD_WINDOW        = 512           # échantillons analysés à la fois (32 ms à 16 kHz, imposé par Silero)
VAD_CONTEXT       = 64            # échantillons de contexte repris du morceau précédent (imposé par Silero)
VAD_SPEECH_PROB   = 0.5           # au-dessus : ça parle
VAD_SILENCE_PROB  = 0.35          # en dessous : silence (entre les deux, on ne change rien)
VAD_START_WINDOWS = 3             # morceaux consécutifs de parole pour déclencher (~100 ms)
VAD_PRE_ROLL      = 10            # morceaux gardés avant le déclenchement (~320 ms, pour ne pas couper le début)
VAD_MIN_SPEECH    = 0.4           # en dessous (secondes de parole), c'est un bruit : on ignore
VAD_KEEP_TAIL     = 10            # morceaux de silence gardés à la fin de la phrase (~320 ms)

# --- ÉTAPE 2 : serveur Whisper ---
WHISPER_HOST = "127.0.0.1"
WHISPER_PORT = 8178
WHISPER_THREADS = 8               # cœurs utilisés par Whisper (Ryzen 7 5700X : 8 cœurs physiques)
WHISPER_STARTUP_TIMEOUT = 90      # secondes max pour charger le modèle
WHISPER_REQUEST_TIMEOUT = 60
WHISPER_LOG = os.path.join(tempfile.gettempdir(), "athena_whisper_server.log")
# Amorce : quelques mots et un contexte pour orienter Whisper (noms propres, mots que tu emploies souvent).
# Mesuré : « nombre Pi » compris à chaque fois au lieu de « nombre de murs ». Ajoute tes propres mots ici
# (garde un texte court, une ou deux phrases). Mettre "" pour désactiver.
WHISPER_PROMPT = "Athena, assistante vocale. Questions du quotidien : la météo à Paris, l'actualité, le football, les sciences, l'espace, Mars, le nombre Pi. Emploi : cherche un job, du travail, des offres d'emploi. Minuteurs : mets un minuteur de dix minutes, rappelle-moi dans une heure."

# --- ÉTAPE 2 : divers réglages de latence ---
OLLAMA_EXE = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")   # lancé en `serve` si Ollama ne répond pas ("" = jamais)
OLLAMA_KEEP_ALIVE = "30m"        # le modèle reste en mémoire 30 min (Ollama le décharge après 5 min par défaut)
SOFT_SPLIT_CHARS  = 140           # phrase très longue sans point : on coupe à la dernière virgule
SEARCH_SNIPPET_CHARS = 300
SOURCES_DEFAULT = 3               # nombre de liens « Sources » affichés sous une réponse (on peut en demander plus à l'oral ou à l'écrit)
SOURCES_MAX = 10
PAGE_MAX_CHARS = 3000             # outil « lire une page » : texte gardé pour le modèle (contexte limité)
PAGE_TIMEOUT = 10.0               # secondes max pour joindre une page
PAGE_MAX_KB = 1500                # taille maximale téléchargée par page (Ko)
SOURCES_READ = 3                  # « résume les articles » : nombre maximal de sources lues après une recherche (0 = désactivé)
SOURCES_READ_CHARS = 1800         # texte gardé de chaque source lue (le total reste sous SOURCES_READ_TOTAL : le contexte est limité)
SOURCES_READ_TOTAL = 5400         # texte total des sources transmis au modèle
DOC_ACTIVE = True                 # mode « documentaire » : exposé / biographie / « qui est… » rédigés d'après un article Wikipédia lu en direct
DOC_MAX_CHARS = 5500              # texte de l'article transmis au modèle (le contexte est limité à NUM_CTX)
DOC_WIKI_HOST = "fr.wikipedia.org"   # Wikipédia interrogée (seul un site *.wikipedia.org est accepté)
DOC_SENTENCES = 18                # longueur d'un exposé quand l'utilisateur n'en demande aucune (en phrases)
DOC_FULL_MAX_CHARS = 90000
DOC_WIKIDATA = True                # fiche de faits Wikidata (dates, lieux, noms) donnée au modèle avec l'article        # exposé « complet » (plan, longueur, « détaillé ») : l'article entier est lu par morceaux, jusqu'à ce nombre de caractères
NOTE_MEMORY = True                # mention « réponse de mémoire, non vérifiée » sous les réponses de connaissance faites sans recherche
NOTE_MEMORY_MIN_WORDS = 25        # ... seulement si la réponse compte au moins ce nombre de mots (pas pour « bonjour », « merci »...)
WINDOW_MAXIMIZED = True          # la fenêtre s'ouvre agrandie (réglage [affichage] agrandie ; false = taille_fenetre % de l'écran)
WINDOW_PERCENT = 73               # taille de la fenêtre, en % de la largeur et de la hauteur de l'écran (réglage [affichage] taille_fenetre)
BRAVE_COUNTER = True              # compter les recherches faites avec l'API Brave et les afficher en haut (réglage [affichage] compteur_brave)
BRAVE_QUOTA = 1000                # quota gratuit mensuel de Brave (environ 1 000 recherches ; réglage [recherche] quota_brave)
BRAVE_QUOTA_ENGINE = "braveapi"   # nom, dans SearXNG, du moteur qui consomme ce quota (réglage [recherche] moteur_quota)
BRAVE_WARN = 900                  # à partir de ce nombre de requêtes ce mois-ci : liseré orange autour de l'encart Brave (réglage [recherche] alerte_brave ; 0 = jamais)
BRAVE_BLOCK = 995                 # à partir de ce nombre : plus aucune recherche envoyée à Brave (marge pour le retard de ses chiffres ; réglage [recherche] blocage_brave ; 0 = jamais)
BRAVE_BLOCK_ENGINES = ["google cse"]   # moteurs SearXNG utilisés à la place quand Brave est bloqué (réglage [recherche] moteurs_si_bloque)
PDF_ACTIVE = True                 # lecture de PDF joints (bouton « Joindre un PDF » de l'interface ; réglage [pdf] actif)
PDF_MAX_MB = 20                   # taille maximale d'un PDF, en Mo (réglage [pdf] taille_max_mo)
PDF_MAX_PAGES = 200               # nombre maximal de pages lues (réglage [pdf] pages_max)
PDF_CHUNK_CHARS = 7000            # taille d'un morceau lu d'un coup par le modèle (~2 000 tokens : la fenêtre n'est que de NUM_CTX ; réglage [pdf] taille_morceau)
PDF_PASSAGES = 4                  # nombre de passages donnés au modèle pour répondre à une question (réglage [pdf] nb_passages)
PDF_PASSAGE_CHARS = 1400          # taille d'un passage (caractères)
PDF_PART_CHARS = 3000                # taille d'une « partie » d'un texte ou d'un Word (réglage [document] taille_partie)
PDF_NOTES_MAX_CHARS = 6000        # au-delà, les notes de lecture sont condensées avant la synthèse finale
TAVILY_ACTIVE = True              # utiliser Tavily en secours (Brave en pause, SearXNG en panne) si la clé existe (réglage [recherche] tavily)
SEARCH_PROVIDER = "auto"          # fournisseur de la recherche web : auto | mixte | brave | searxng | tavily (réglage [recherche] fournisseur)
MIX_SEARX_ENGINES = ["google cse", "bing"]   # mode « mixte » : moteurs demandés à SearXNG, SANS Brave, déjà interrogé en direct (réglage [recherche] moteurs_mixte)
MIX_TIMEOUT = 15.0                # mode « mixte » : secondes d'attente maximum ; un fournisseur plus lent est ignoré pour cette recherche
TAVILY_WARN = 900                 # à partir de ce nombre de crédits ce cycle : l'encart Tavily passe à l'orange (réglage [recherche] alerte_tavily ; 0 = jamais)
TAVILY_BLOCK = 990                # à partir de ce nombre : plus aucune recherche envoyée à Tavily (réglage [recherche] blocage_tavily ; 0 = seulement la réserve)
BRAVE_KEY_ENV = "ATHENA_BRAVE_KEY"   # variable d'environnement avec ta clé de RECHERCHE Brave (≠ clé d'administration ATHENA_BRAVE_ADMIN_KEY)
BRAVE_COUNTRY = "FR"             # pays des résultats demandés à Brave en direct (réglage [recherche] brave_pays)
BRAVE_LANG = "fr"                # langue des résultats demandés à Brave en direct (réglage [recherche] brave_langue)
TAVILY_RESERVE = 5                # crédits Tavily gardés en réserve : au-delà de (plafond - réserve) on n'appelle plus Tavily (réglage [recherche] tavily_reserve)
TAVILY_KEY_ENV = "ATHENA_TAVILY_KEY"       # variable d'environnement qui contient la clé Tavily, jamais dans un fichier
BRAVE_OFFICIAL = True             # lire l'usage chez Brave lui-même (API d'administration) si la clé existe (réglage [recherche] compteur_officiel)
BRAVE_OFFICIAL_EVERY = 600        # secondes entre deux lectures chez Brave (réglage [recherche] intervalle_compteur ; Brave a 5 à 10 min de retard)
BRAVE_ADMIN_KEY_ENV = "ATHENA_BRAVE_ADMIN_KEY"     # variable d'environnement qui contient la clé d'administration Brave (droit usage:read), jamais dans un fichier
REMINDERS_ACTIVE = True           # rappels, minuteurs et réveils (réglage [rappels] actif)
REMINDER_SOUND = True             # bip quand un rappel sonne (réglage [rappels] son)
METEO_DIRECT = True               # météo à la demande, écrite par le code d'après Open-Meteo, sans modèle (réglage [outils] meteo_directe)
CALC_ACTIVE = True                # calculs, conversions d'unités et de devises faits par le code, sans modèle (réglage [outils] calculs)
MAX_SENTENCES_ORAL = 5            # longueur maximale d'une réponse lue à voix haute (en phrases)
MAX_SENTENCES_WRITTEN = 8         # longueur maximale d'une réponse écrite (en phrases)
MAIL_HOURS = 48                  # outil « mails » : on regarde les mails non lus des dernières heures
MAIL_MAX = 10                     # nombre maximal de mails lus par boîte (les plus récents)
MAIL_BATCH = 5                    # mails résumés à la fois (contexte limité du modèle)
MAIL_SNIPPET_CHARS = 500          # début du texte gardé pour chaque mail
MAIL_TIMEOUT = 15.0               # secondes max pour joindre un serveur de mails
JOB_CITY = "Paris"               # outil « offres d'emploi » : ville par défaut
JOOBLE_ACTIVE = True              # ... interroger Jooble d'abord si la clé ATHENA_JOOBLE_KEY existe (sinon : recherche web)
JOOBLE_KEY_ENV = "ATHENA_JOOBLE_KEY"     # ... nom de la variable d'environnement de la clé Jooble (pas un réglage de config.toml)
JOB_RADIUS = 0                    # ... rayon autour de la ville en km (Jooble : 0, 4, 8, 16, 26, 40 ou 80 ; arrondi au plus proche) ; 0 = la ville et ses voisines
JOB_MAX = 5                       # ... nombre d'offres affichées
JOB_TIMEOUT = 15.0                # ... secondes max pour joindre Jooble
JOB_SITES = ["francetravail.fr", "indeed.fr", "indeed.com","hellowork.com", "jobijoba.com", "meteojob.com", "apec.fr", "welcometothejungle.com",
             "jooble.org", "optioncarriere.com", "cadremploi.fr", "monster.fr", "emploi-territorial.fr"]   # recherche web des offres : sites d'emploi mis en premier
MAIL_APP = "auto"                 # bouton sous un résumé de mails : auto, thunderbird, outlook, emclient, mailbird, web, aucun, ou chemin d'un .exe
THUNDERBIRD_EXE = ""              # chemin de thunderbird.exe ("" = recherche automatique)
# --- Routine du matin ([routine] dans config.toml) ---
ROUTINE_PHRASES = ["routine du matin", "routine matinale", "lance la routine"]      # phrases qui la déclenchent (comparées sans accent)
ROUTINE_PARTS = ["meteo", "agenda", "mails", "emploi", "politique", "monde"]        # parties, dans l'ordre (retire-en pour les sauter)
AGENDA_EXCLUDE = []               # agendas Google à ignorer, par nom (ex. ["Jours fériés en France"]) ; vide = tous ceux du compte
AGENDA_TIMEOUT = 15.0             # secondes max pour joindre Google Agenda
AGENDA_MAX = 80                   # événements listés au maximum à l'écran
VEILLE_ACTIVE = True              # veille des modèles IA (pastille « Veille » + « fais ma veille »)
VEILLE_CHECK_AT_START = True      # vérification discrète au démarrage : met à jour le compteur de la pastille
VEILLE_DAYS = 30                  # modèles des N derniers jours
VEILLE_ARTICLE_DAYS = 7           # articles des N derniers jours
VEILLE_SIZE_OK = 6.0              # taille du fichier Q4 (Go) : ✅ jusqu'ici
VEILLE_SIZE_LIMIT = 6.5           # ⚠️ jusqu'ici, ❌ au-delà
VEILLE_MAX_MODELS = 8             # modèles affichés au maximum
VEILLE_MAX_ARTICLES = 6           # articles affichés au maximum
VEILLE_TIMEOUT = 10.0             # secondes max par source
VEILLE_HIDE_TOO_BIG = True        # ne pas afficher les modèles trop gros (sauf un petit Qwen récent)
VEILLE_PUBLISHERS = list(veille.PUBLISHERS)             # éditeurs suivis sur Hugging Face
VEILLE_SOURCES = list(veille.ARTICLE_SOURCES)           # flux d'articles en français : "Nom=adresse du flux"
VEILLE_QWEN_MIN = 3.6             # surveillance spéciale : génération Qwen minimale...
VEILLE_QWEN_MAX = 10.0            # ... et taille maximale (milliards de paramètres) d'un « petit Qwen récent »
ROUTINE_LAT, ROUTINE_LON = 48.8566, 2.3522                                          # Paris par défaut (service météo Open-Meteo) : mets les tiennes dans config.toml
ROUTINE_QUERY_POLITICS = "actualité politique France aujourd'hui"
ROUTINE_QUERY_WORLD = "actualité internationale monde aujourd'hui"
ROUTINE_NEWS_SENTENCES = 4                                                          # phrases maximum par résumé d'actualité (à l'écran)
ROUTINE_TIMEOUT = 10.0                                                              # secondes max pour joindre la météo / la recherche
ROUTINE_GAP = 2.5                                                                   # oral : silence (s) entre deux parties, où « stop » est entendu
MAIL_ACCOUNTS = {}                # boîtes déclarées dans config.toml ([mails.comptes.N]) ; jamais de mot de passe ici

# Si la question contient un de ces mots (écrits sans accent, en minuscules), la recherche web est lancée
# directement par le programme, sans demander au modèle (il oubliait parfois ou refusait). Complète la liste si besoin.
SEARCH_KEYWORDS = (
    "meteo", "temperature", "temperatures", "pleuvoir", "quel temps", "demain", "hier", "s est passe",
    "actualite", "actualites", "actu", "actus", "infos", "dernier", "derniere", "derniers", "dernieres",
    "prochain", "prochaine", "prochains", "prochaines", "recent", "recente", "recents", "recentes", "recemment",
    "resultat", "resultats", "score", "scores", "match", "matchs", "classement",
    "prix", "combien coute", "combien ca coute", "bourse", "cette semaine", "ce week end",
)


# --- RECHERCHE WEB ---
# Le mot de passe est lu dans des variables d'environnement :
#   ATHENA_SEARX_PASSWORD (obligatoire) et ATHENA_SEARX_USER (facultatif : sinon le réglage [recherche] utilisateur de config.toml).
# L'adresse de ton SearXNG (réglage [recherche] url) et ton nom d'utilisateur sont à mettre dans config.toml : vides par défaut,
# la recherche web est alors désactivée avec un message clair.
SEARX_URL  = ""
SEARX_USER = ""

# --- LLM ---
MAX_HISTORY_MESSAGES = 12
LLM_CONNECT_TIMEOUT  = 5
LLM_READ_TIMEOUT     = 120

PROFILES = {
    "1": {"nom": "Casque", "vad_threshold": 700, "mic_gain": 7.0, "vosk_gain": 2.0, "speech_chunks": 2, "input_kw": "casque", "output_kw": "casque"},
    "2": {"nom": "Webcam / Haut-parleurs PC", "vad_threshold": 1300, "mic_gain": 4.0, "vosk_gain": 1.0, "speech_chunks": 3, "input_kw": "webcam", "output_kw": "realtek"}
}


FILLERS = {"hmm", "hum", "mm", "ah", "oh", "euh", "pff"}
HALLUCINATION_PHRASES = ["sous titres", "amara", "merci d avoir", "abonnez"]


def normalize_text(text):
    text = ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')
    text = re.sub(r'[^\w\s]', ' ', text)
    return text.lower()


def get_secret(name, default=None):
    """Valeur d'une variable d'environnement (mot de passe, clé...). Si le processus ne la voit pas (Athena lancée depuis un raccourci
    ou l'Explorateur, dont l'environnement date de l'ouverture de session Windows), on la relit dans le registre de Windows :
    les variables « utilisateur » créées avec `setx` y sont enregistrées. Rien n'est affiché ni copié ailleurs."""
    value = os.environ.get(name)
    if value: return value
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, kind = winreg.QueryValueEx(key, name)
        if kind == winreg.REG_EXPAND_SZ: value = os.path.expandvars(value)
        return value if isinstance(value, str) and value else default
    except (ImportError, OSError):
        return default


# =====================================================================================
#  ÉTAPE 3 : configuration (config.toml)
# =====================================================================================
CONFIG_PATH = os.environ.get("ATHENA_CONFIG") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.toml")   # ATHENA_CONFIG : autre fichier (les tests s'en servent pour ne pas lire le tien)

# (section du fichier, clé, constante remplacée, type attendu, (min, max) pour les nombres)
_CONFIG_MAP = [
    ("chemins", "whisper_cli",       "WHISPER_BIN",        str,   None),
    ("chemins", "whisper_server",    "WHISPER_SERVER_BIN", str,   None),
    ("chemins", "whisper_modele",    "WHISPER_MODEL",      str,   None),
    ("chemins", "kokoro_modele",     "KOKORO_MODEL",       str,   None),
    ("chemins", "kokoro_voix",       "KOKORO_VOICES",      str,   None),
    ("chemins", "vosk_modele",       "VOSK_MODEL",         str,   None),
    ("chemins", "silero_modele",     "SILERO_MODEL",       str,   None),
    ("whisper", "hote",              "WHISPER_HOST",       str,   None),
    ("whisper", "port",              "WHISPER_PORT",       int,   (1024, 65535)),
    ("whisper", "threads",           "WHISPER_THREADS",    int,   (1, 64)),
    ("whisper", "delai_demarrage",   "WHISPER_STARTUP_TIMEOUT", float, (5, 600)),
    ("whisper", "delai_requete",     "WHISPER_REQUEST_TIMEOUT", float, (5, 600)),
    ("whisper", "amorce",            "WHISPER_PROMPT",     str,   None),
    ("llm",     "url",               "OLLAMA_URL",         str,   None),
    ("llm",     "modele",            "MODEL_NAME",         str,   None),
    ("llm",     "taille_contexte",   "NUM_CTX",            int,   (512, 131072)),
    ("llm",     "garder_en_memoire", "OLLAMA_KEEP_ALIVE",  str,   None),
    ("llm",     "ollama_exe",        "OLLAMA_EXE",         str,   None),
    ("llm",     "historique_max",    "MAX_HISTORY_MESSAGES", int, (2, 100)),
    ("llm",     "phrases_oral",      "MAX_SENTENCES_ORAL", int,   (1, 30)),
    ("llm",     "phrases_ecrit",     "MAX_SENTENCES_WRITTEN", int, (1, 40)),
    ("llm",     "delai_connexion",   "LLM_CONNECT_TIMEOUT", float, (1, 120)),
    ("llm",     "delai_lecture",     "LLM_READ_TIMEOUT",   float, (5, 1200)),
    ("voix",    "voix",              "KOKORO_VOICE",       str,   None),
    ("voix",    "vitesse",           "KOKORO_SPEED",       float, (0.5, 2.0)),
    ("voix",    "langue",            "KOKORO_LANG",        str,   None),
    ("voix",    "coupe_phrase_longue", "SOFT_SPLIT_CHARS", int,   (60, 1000)),
    ("ecoute",  "mot_reveil",        "WAKE_WORD",          str,   None),
    ("ecoute",  "prenom",            "USER_NAME",          str,   None),
    ("historique", "garder_prive",   "HISTORY_KEEP_PRIVATE", bool, None),
    ("ecoute",  "gain_micro_defaut", "DEFAULT_MIC_GAIN",   float, (0.1, 50)),
    ("ecoute",  "gain_vosk_defaut",  "DEFAULT_VOSK_GAIN",  float, (0.1, 50)),
    ("ecoute",  "delai_veille",      "FOLLOWUP_TIMEOUT",   float, (3, 300)),
    ("ecoute",  "pause_fin_phrase",  "VAD_SILENCE_DURATION", float, (0.3, 5)),
    ("ecoute",  "duree_max_phrase",  "VAD_MAX_DURATION",   float, (3, 60)),
    ("ecoute",  "seuil_parole",      "VAD_SPEECH_PROB",    float, (0.05, 0.95)),
    ("ecoute",  "seuil_silence",     "VAD_SILENCE_PROB",   float, (0.01, 0.95)),
    ("ecoute",  "min_parole",        "VAD_MIN_SPEECH",     float, (0.1, 3)),
    ("recherche", "url",             "SEARX_URL",          str,   None),
    ("recherche", "utilisateur",     "SEARX_USER",         str,   None),
    ("recherche", "extrait_max",     "SEARCH_SNIPPET_CHARS", int, (50, 2000)),
    ("recherche", "nb_sources",      "SOURCES_DEFAULT",    int,   (1, 10)),
    ("recherche", "mots_cles",       "SEARCH_KEYWORDS",    list,  None),
    ("outils", "page_max_caracteres", "PAGE_MAX_CHARS",    int,   (500, 12000)),
    ("outils", "page_delai",         "PAGE_TIMEOUT",       float, (2, 60)),
    ("outils", "page_taille_max_ko", "PAGE_MAX_KB",        int,   (50, 10000)),
    ("outils", "lire_sources",      "SOURCES_READ",       int,   (0, 5)),
    ("outils", "lire_sources_caracteres", "SOURCES_READ_CHARS", int, (500, 3000)),
    ("documentaire", "actif",        "DOC_ACTIVE",         bool,  None),
    ("documentaire", "max_caracteres", "DOC_MAX_CHARS",    int,   (1000, 12000)),
    ("documentaire", "wikipedia",    "DOC_WIKI_HOST",      str,   None),
    ("documentaire", "phrases",      "DOC_SENTENCES",      int,   (5, 80)),
    ("documentaire", "max_caracteres_complet", "DOC_FULL_MAX_CHARS", int, (10000, 300000)),
    ("documentaire", "wikidata", "DOC_WIKIDATA", bool, None),
    ("affichage", "taille_fenetre",  "WINDOW_PERCENT",     int,   (40, 100)),
    ("affichage", "agrandie",        "WINDOW_MAXIMIZED",   bool,  None),
    ("affichage", "compteur_brave",  "BRAVE_COUNTER",      bool,  None),
    ("recherche", "quota_brave",     "BRAVE_QUOTA",        int,   (1, 10000000)),
    ("recherche", "moteur_quota",    "BRAVE_QUOTA_ENGINE", str,   None),
    ("pdf",       "actif",           "PDF_ACTIVE",         bool,  None),
    ("pdf",       "taille_max_mo",   "PDF_MAX_MB",         int,   (1, 500)),
    ("pdf",       "pages_max",       "PDF_MAX_PAGES",      int,   (1, 5000)),
    ("pdf",       "taille_morceau",  "PDF_CHUNK_CHARS",    int,   (2000, 12000)),
    ("pdf",       "nb_passages",     "PDF_PASSAGES",       int,   (1, 8)),
    ("document",  "actif",           "PDF_ACTIVE",         bool,  None),
    ("document",  "taille_max_mo",   "PDF_MAX_MB",         int,   (1, 500)),
    ("document",  "pages_max",       "PDF_MAX_PAGES",      int,   (1, 5000)),
    ("document",  "taille_morceau",  "PDF_CHUNK_CHARS",    int,   (2000, 12000)),
    ("document",  "nb_passages",     "PDF_PASSAGES",       int,   (1, 8)),
    ("document",  "taille_partie",   "PDF_PART_CHARS",     int,   (500, 8000)),
    ("recherche", "tavily",          "TAVILY_ACTIVE",      bool,  None),
    ("recherche", "tavily_reserve",  "TAVILY_RESERVE",     int,   (0, 100000)),
    ("recherche", "fournisseur",     "SEARCH_PROVIDER",    str,   None),
    ("recherche", "brave_pays",      "BRAVE_COUNTRY",      str,   None),
    ("recherche", "brave_langue",    "BRAVE_LANG",         str,   None),
    ("recherche", "moteurs_mixte",   "MIX_SEARX_ENGINES",  list,  None),
    ("recherche", "blocage_tavily",  "TAVILY_BLOCK",       int,   (0, 10000000)),
    ("recherche", "alerte_tavily",   "TAVILY_WARN",        int,   (0, 10000000)),
    ("recherche", "alerte_brave",    "BRAVE_WARN",         int,   (0, 10000000)),
    ("recherche", "blocage_brave",   "BRAVE_BLOCK",        int,   (0, 10000000)),
    ("recherche", "moteurs_si_bloque", "BRAVE_BLOCK_ENGINES", list, None),
    ("recherche", "compteur_officiel", "BRAVE_OFFICIAL",    bool,  None),
    ("recherche", "intervalle_compteur", "BRAVE_OFFICIAL_EVERY", int, (300, 86400)),
    ("rappels", "actif",             "REMINDERS_ACTIVE",   bool,  None),
    ("rappels", "son",               "REMINDER_SOUND",     bool,  None),
    ("outils", "meteo_directe",      "METEO_DIRECT",       bool,  None),
    ("outils", "calculs",            "CALC_ACTIVE",        bool,  None),
    ("affichage", "mention_memoire", "NOTE_MEMORY",        bool,  None),
    ("affichage", "mention_memoire_mots", "NOTE_MEMORY_MIN_WORDS", int, (1, 500)),
    ("mails",  "heures",            "MAIL_HOURS",         int,   (1, 720)),
    ("mails",  "max_par_boite",     "MAIL_MAX",           int,   (1, 50)),
    ("mails",  "lot",               "MAIL_BATCH",         int,   (1, 10)),
    ("mails",  "extrait_max",       "MAIL_SNIPPET_CHARS", int,   (100, 2000)),
    ("mails",  "delai",             "MAIL_TIMEOUT",       float, (3, 120)),
    ("mails",  "messagerie",        "MAIL_APP",           str,   None),
    ("mails",  "thunderbird_exe",   "THUNDERBIRD_EXE",    str,   None),
    ("routine", "phrases",          "ROUTINE_PHRASES",    list,  None),
    ("routine", "parties",          "ROUTINE_PARTS",      list,  None),
    ("routine", "latitude",         "ROUTINE_LAT",        float, (-90, 90)),
    ("routine", "longitude",        "ROUTINE_LON",        float, (-180, 180)),
    ("routine", "recherche_politique", "ROUTINE_QUERY_POLITICS", str, None),
    ("routine", "recherche_monde",  "ROUTINE_QUERY_WORLD", str,  None),
    ("routine", "phrases_actu",     "ROUTINE_NEWS_SENTENCES", int, (1, 10)),
    ("routine", "delai",            "ROUTINE_TIMEOUT",    float, (3, 60)),
    ("routine", "pause_stop",       "ROUTINE_GAP",        float, (0.5, 10)),
    ("agenda",  "exclure",          "AGENDA_EXCLUDE",     list,  None),
    ("agenda",  "delai",            "AGENDA_TIMEOUT",     float, (3, 120)),
    ("agenda",  "max_evenements",   "AGENDA_MAX",         int,   (5, 300)),
    ("veille", "actif",              "VEILLE_ACTIVE",      bool,  None),
    ("veille", "verif_demarrage",    "VEILLE_CHECK_AT_START", bool, None),
    ("veille", "jours",              "VEILLE_DAYS",        int,   (1, 365)),
    ("veille", "jours_articles",     "VEILLE_ARTICLE_DAYS", int,  (1, 60)),
    ("veille", "taille_ok_go",       "VEILLE_SIZE_OK",     float, (0.5, 100)),
    ("veille", "taille_limite_go",   "VEILLE_SIZE_LIMIT",  float, (0.5, 100)),
    ("veille", "max_modeles",        "VEILLE_MAX_MODELS",  int,   (1, 30)),
    ("veille", "max_articles",       "VEILLE_MAX_ARTICLES", int,  (1, 30)),
    ("veille", "delai",              "VEILLE_TIMEOUT",     float, (3, 60)),
    ("veille", "cacher_trop_gros",   "VEILLE_HIDE_TOO_BIG", bool, None),
    ("veille", "editeurs",           "VEILLE_PUBLISHERS",  list,  None),
    ("veille", "sources_articles",   "VEILLE_SOURCES",     list,  None),
    ("veille", "qwen_min",           "VEILLE_QWEN_MIN",    float, (1, 20)),
    ("veille", "qwen_taille_max",    "VEILLE_QWEN_MAX",    float, (0.1, 1000)),
    ("emploi", "ville",              "JOB_CITY",           str,   None),
    ("emploi", "jooble",             "JOOBLE_ACTIVE",      bool,  None),
    ("emploi", "rayon_km",           "JOB_RADIUS",         int,   (0, 200)),
    ("emploi", "max_offres",         "JOB_MAX",            int,   (1, 15)),
    ("emploi", "delai",              "JOB_TIMEOUT",        float, (3, 120)),
    ("emploi", "sites",              "JOB_SITES",          list,  None),
    ("voix",   "prononciations",    "PRONUNCIATIONS",     list,  None),
    ("filtres", "mots_parasites",    "FILLERS",            list,  None),
    ("filtres", "phrases_hallucination", "HALLUCINATION_PHRASES", list, None),
]

# Champs d'un profil audio ([profils.1], [profils.2]...)
_PROFILE_FIELDS = {"nom": str, "vad_threshold": float, "mic_gain": float, "vosk_gain": float,
                   "speech_chunks": int, "input_kw": str, "output_kw": str}


def _check(val, typ, bounds):
    """Retourne None si la valeur convient, sinon une explication en français."""
    if typ is bool:
        return None if isinstance(val, bool) else "true ou false est attendu"
    if typ is str:
        return None if isinstance(val, str) else "du texte entre guillemets est attendu"
    if typ is list:
        return None if isinstance(val, list) and all(isinstance(x, str) for x in val) \
            else 'une liste de textes est attendue, par exemple ["un", "deux"]'
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return "un nombre est attendu"
    if typ is int and not isinstance(val, int):
        return "un nombre entier est attendu"
    if bounds and not (bounds[0] <= val <= bounds[1]):
        return f"la valeur doit être comprise entre {bounds[0]} et {bounds[1]}"
    return None


# Réglages retirés d'Athena : encore présents dans d'anciens config.toml, ils sont ignorés SANS message (pas de « clé inconnue »)
_OBSOLETE = {("emploi", "source"), ("emploi", "commune_insee")}        # API France Travail (fermée aux particuliers), retirée le 19/12/2026


def _load_config():
    """Lit config.toml et remplace les valeurs par défaut ci-dessus.
    Un problème (fichier absent ou illisible, réglage invalide) n'arrête jamais Athena :
    on affiche un message clair et on garde la valeur par défaut."""
    if not os.path.isfile(CONFIG_PATH):
        print("[Config] config.toml absent : valeurs par défaut du code utilisées.")
        return
    try:
        with open(CONFIG_PATH, "rb") as f:
            cfg = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        print(f"[Config] config.toml illisible ({e}) : valeurs par défaut du code utilisées.")
        return

    g = globals()
    known = {}
    for section, key, *_ in _CONFIG_MAP:
        known.setdefault(section, set()).add(key)
    for section, content in cfg.items():             # repère les fautes de frappe
        if section == "profils": continue
        if section not in known or not isinstance(content, dict):
            print(f"[Config] section inconnue ignorée : [{section}]")
            continue
        for key in content:
            if section == "mails" and key == "comptes": continue      # sous-tableaux [mails.comptes.N], lus plus bas
            if key not in known[section] and (section, key) not in _OBSOLETE:
                print(f"[Config] [{section}] clé inconnue ignorée : {key}")

    changed = 0
    for section, key, name, typ, bounds in _CONFIG_MAP:
        content = cfg.get(section)
        if not isinstance(content, dict) or key not in content: continue
        val = content[key]
        problem = _check(val, typ, bounds)
        if problem:
            shown = val if not isinstance(val, list) else "[...]"
            print(f"[Config] [{section}] {key} = {shown!r} : {problem}. Valeur par défaut gardée.")
            continue
        g[name] = float(val) if typ is float else val
        changed += 1

    for pid, p in (cfg.get("profils") or {}).items():
        if not isinstance(p, dict):
            print(f"[Config] [profils] {pid} : un bloc [profils.{pid}] est attendu. Ignoré.")
            continue
        profil = dict(PROFILES.get(pid, {}))          # on part du profil existant, le fichier ne change que ce qu'il précise
        for k, v in p.items():
            if k not in _PROFILE_FIELDS:
                print(f"[Config] [profils.{pid}] clé inconnue ignorée : {k}")
                continue
            problem = _check(v, _PROFILE_FIELDS[k], None)
            if problem:
                print(f"[Config] [profils.{pid}] {k} = {v!r} : {problem}. Valeur par défaut gardée.")
                continue
            profil[k] = float(v) if _PROFILE_FIELDS[k] is float else v
        missing = [k for k in _PROFILE_FIELDS if k not in profil]
        if missing:
            print(f"[Config] [profils.{pid}] incomplet (il manque : {', '.join(missing)}) : profil ignoré.")
            continue
        PROFILES[pid] = profil
        changed += 1
    # Boîtes mail : [mails.comptes.1], [mails.comptes.2]... (le mot de passe n'est JAMAIS dans ce fichier : seulement le nom
    # de la variable d'environnement qui le contient)
    comptes = (cfg.get("mails") or {}).get("comptes") or {}
    if isinstance(comptes, dict):
        for cid, c in comptes.items():
            if not isinstance(c, dict):
                print(f"[Config] [mails.comptes] {cid} : un bloc [mails.comptes.{cid}] est attendu. Ignoré.")
                continue
            acc, bad = {"port": 993, "securite": "ssl"}, False
            for k, v in c.items():
                typ = _MAIL_FIELDS.get(k)
                problem = f"clé inconnue" if typ is None else _check(v, typ, None)
                if problem:
                    print(f"[Config] [mails.comptes.{cid}] {k} : {problem}. Boîte ignorée.")
                    bad = True
                else:
                    acc[k] = v
            missing = [k for k in ("nom", "serveur", "utilisateur", "mot_de_passe_env") if k not in acc]
            if bad: continue
            if missing:
                print(f"[Config] [mails.comptes.{cid}] incomplet (il manque : {', '.join(missing)}) : boîte ignorée.")
                continue
            if acc["securite"] not in ("ssl", "starttls") or not re.fullmatch(r"[A-Za-z0-9_]+", acc["mot_de_passe_env"]):
                print(f"[Config] [mails.comptes.{cid}] securite doit valoir \"ssl\" ou \"starttls\", et mot_de_passe_env un nom de variable (lettres, chiffres, _). Boîte ignorée.")
                continue
            MAIL_ACCOUNTS[str(cid)] = acc
            changed += 1
    print(f"[Config] config.toml chargé ({changed} réglage(s) appliqué(s)).")


_MAIL_FIELDS = {"nom": str, "serveur": str, "port": int, "securite": str, "utilisateur": str, "mot_de_passe_env": str, "webmail": str}
_load_config()

# Mise en forme après lecture : les listes de mots sont comparées sans accent ni majuscule, on le fait ici
# pour que tu puisses les écrire naturellement dans config.toml.
def _norm_words(words): return [w for w in (" ".join(normalize_text(w).split()) for w in words) if w]
WAKE_WORD = WAKE_WORD.lower().strip()
SEARCH_KEYWORDS = tuple(_norm_words(SEARCH_KEYWORDS))
FILLERS = set(_norm_words(FILLERS))
HALLUCINATION_PHRASES = _norm_words(HALLUCINATION_PHRASES)
ROUTINE_PHRASES = _norm_words(ROUTINE_PHRASES)
agenda.TIMEOUT, agenda.MAX_EVENTS = AGENDA_TIMEOUT, AGENDA_MAX
(veille.ACTIVE, veille.CHECK_AT_START, veille.DAYS, veille.ARTICLE_DAYS, veille.SIZE_OK_GB, veille.SIZE_LIMIT_GB, veille.MAX_MODELS, veille.MAX_ARTICLES,
 veille.TIMEOUT, veille.HIDE_TOO_BIG, veille.PUBLISHERS, veille.ARTICLE_SOURCES, veille.QWEN_MIN, veille.QWEN_MAX_PARAMS) = (
    VEILLE_ACTIVE, VEILLE_CHECK_AT_START, VEILLE_DAYS, VEILLE_ARTICLE_DAYS, VEILLE_SIZE_OK, VEILLE_SIZE_LIMIT, VEILLE_MAX_MODELS, VEILLE_MAX_ARTICLES,
    VEILLE_TIMEOUT, VEILLE_HIDE_TOO_BIG, VEILLE_PUBLISHERS, VEILLE_SOURCES, VEILLE_QWEN_MIN, VEILLE_QWEN_MAX)
if veille.SIZE_LIMIT_GB < veille.SIZE_OK_GB:
    print("[Config] veille.taille_limite_go est plus petite que taille_ok_go : elles sont alignées.")
    veille.SIZE_LIMIT_GB = veille.SIZE_OK_GB
_ROUTINE_KNOWN_PARTS = ("meteo", "agenda", "mails", "emploi", "politique", "monde")
_parts = _norm_words(ROUTINE_PARTS)
for _p in _parts:
    if _p not in _ROUTINE_KNOWN_PARTS:
        print(f"[Config] routine.parties : « {_p} » inconnu (choix : {', '.join(_ROUTINE_KNOWN_PARTS)}). Ignoré.")
ROUTINE_PARTS = [p for p in _parts if p in _ROUTINE_KNOWN_PARTS]


if VAD_SILENCE_PROB >= VAD_SPEECH_PROB:               # le seuil de silence doit rester sous le seuil de parole
    print("[Config] ecoute : seuil_silence doit être inférieur à seuil_parole. Valeurs par défaut rétablies.")
    VAD_SPEECH_PROB, VAD_SILENCE_PROB = 0.5, 0.35
