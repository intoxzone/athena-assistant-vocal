#!/usr/bin/env bash
# Installateur d'Athena pour Linux (Ubuntu, Linux Mint, Debian et leurs dérivées).
#
#   Lancement, dans un terminal ouvert dans ce dossier :   bash install.sh
#
# Il installe ce qui manque, dans CE dossier (à côté du dossier « app ») : composants du système (apt), Ollama,
# Whisper (compilé ici : il n'existe pas de version Linux toute prête), les modèles de la voix, le Python d'Athena (venv),
# le modèle de langage, puis le raccourci « Athena » dans la liste des applications.
# Relance sans risque : ce qui est déjà installé est sauté. Le journal complet est écrit dans installation.log.
#
# Options : --modele NOM   (qwen3.5:4b ou qwen3.5:9b ; sinon la question est posée)
#           --sans-ollama  (ni Ollama ni modèle de langage)
#           --sans-raccourci
#           --oui          (aucune question : réponses conseillées)
set -u

# --- Ce qu'on télécharge (mêmes fichiers et mêmes empreintes que l'installateur Windows) ----------------------------------
VERSION_WHISPER="v1.9.2"
URL_WHISPER_SRC="https://github.com/ggml-org/whisper.cpp/archive/refs/tags/${VERSION_WHISPER}.tar.gz"
URL_WHISPER_MODELE="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small-q5_1.bin"
SHA_WHISPER_MODELE="ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb"
URL_KOKORO_MODELE="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
SHA_KOKORO_MODELE="7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5"
URL_KOKORO_VOIX="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
SHA_KOKORO_VOIX="bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"
URL_VOSK_MIROIR="https://huggingface.co/rhasspy/vosk-models/resolve/main/fr/vosk-model-small-fr-0.22.zip"
URL_VOSK="https://alphacephei.com/vosk/models/vosk-model-small-fr-0.22.zip"
SHA_VOSK="cabf6180e177eb9b3a9a9d43a437bd5e549f3a7d09525e5d69a3fed787be12ad"
URL_SILERO="https://github.com/snakers4/silero-vad/raw/v6.2.3/src/silero_vad/data/silero_vad.onnx"
SHA_SILERO="1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"
URL_OLLAMA_SCRIPT="https://ollama.com/install.sh"
OLLAMA_URL="http://127.0.0.1:11434"
MODELE_PETIT="qwen3.5:4b"
MODELE_GRAND="qwen3.5:9b"

# Composants du système : Python et son venv, outils pour compiler Whisper, son (PortAudio, libsndfile), bibliothèques de la fenêtre Qt.
PAQUETS=(python3 python3-venv build-essential cmake curl ca-certificates unzip zstd pciutils
         libportaudio2 libsndfile1 libxcb-cursor0 libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3)

# --- Options -------------------------------------------------------------------------------------------------------------
MODELE_DEMANDE=""; SANS_OLLAMA=0; SANS_RACCOURCI=0; OUI=0
while [ $# -gt 0 ]; do
    case "$1" in
        --modele) MODELE_DEMANDE="${2:-}"; shift ;;
        --modele=*) MODELE_DEMANDE="${1#*=}" ;;
        --sans-ollama) SANS_OLLAMA=1 ;;
        --sans-raccourci) SANS_RACCOURCI=1 ;;
        --oui) OUI=1 ;;
        -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
        *) echo "Option inconnue : $1 (voir : bash install.sh --help)"; exit 2 ;;
    esac
    shift
done

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$RACINE/app"
LOG="$RACINE/installation.log"
# Ce que ce script ajoute au système (paquets, Ollama, modèles) : desinstaller.sh s'en sert pour ne retirer que cela.
NOTE="$RACINE/installe-par-athena.txt"
NB_ERREURS=0
TMPD="$(mktemp -d)"
trap 'rm -rf "$TMPD"' EXIT

# --- Affichage -----------------------------------------------------------------------------------------------------------
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
    C_ORANGE=$'\e[38;5;208m'; C_VERT=$'\e[32m'; C_ROUGE=$'\e[31m'; C_GRIS=$'\e[90m'; C_GRAS=$'\e[1m'; C_FIN=$'\e[0m'
else
    C_ORANGE=""; C_VERT=""; C_ROUGE=""; C_GRIS=""; C_GRAS=""; C_FIN=""
fi
etape() { printf '\n%s== %s%s\n' "$C_ORANGE$C_GRAS" "$1" "$C_FIN"; }
ok()    { printf '   %s[OK]%s %s\n' "$C_VERT" "$C_FIN" "$1"; }
passe() { printf '   %s[--]%s %s\n' "$C_GRIS" "$C_FIN" "$1"; }
info()  { printf '   %s%s%s\n' "$C_GRIS" "$1" "$C_FIN"; }
echec() { printf '   %s[ERREUR]%s %s\n' "$C_ROUGE" "$C_FIN" "$1"; NB_ERREURS=$((NB_ERREURS + 1)); }

noter() {   # noter "cle=valeur" : ajouté une seule fois à installe-par-athena.txt (les anciennes lignes sont gardées)
    if [ ! -f "$NOTE" ]; then
        printf '%s\n' "# Ce qu'install.sh a ajouté à ce PC. Lu par desinstaller.sh : ne pas modifier." > "$NOTE" 2>/dev/null || return 0
    fi
    grep -qxF -- "$1" "$NOTE" 2>/dev/null || printf '%s\n' "$1" >> "$NOTE"
}

# Question posée au clavier (le terminal, même si la sortie va aussi dans le journal). Sans clavier ou avec --oui : la réponse par défaut.
demander() {   # demander "question" "défaut" -> REPONSE
    REPONSE="$2"
    if [ "$OUI" -eq 1 ] || [ ! -r /dev/tty ]; then return 0; fi
    local r=""
    printf '   %s ' "$1" > /dev/tty
    IFS= read -r r < /dev/tty || r=""
    [ -n "$r" ] && REPONSE="$r"
    return 0
}

# Tout ce qui s'affiche va aussi dans installation.log (à joindre si on demande de l'aide). Le journal est nettoyé au passage :
# sans les codes de couleur, et une barre de progression (redessinée par des retours chariot) n'y laisse que son dernier état.
CR=$'\r'; ESC=$'\033'
nettoyer_journal() { sed -u -e "s/.*$CR//" -e "s/$ESC\[[0-9;?]*[A-Za-z]//g" -e "s/$ESC[()][A-Za-z0-9]//g"; }
: > "$LOG" 2>/dev/null && exec > >(tee >(nettoyer_journal >> "$LOG")) 2>&1
# Les programmes qui redessinent tout l'écran (ollama pull) écrivent directement dans le terminal, sans passer par le journal.
if [ -w /dev/tty ] && { : > /dev/tty; } 2>/dev/null; then ECRAN=/dev/tty; else ECRAN=/dev/null; fi
# ollama pull demande au terminal sa couleur de fond et la position du curseur ; une réponse arrivée trop tard s'écrirait
# toute seule dans la ligne de commande (« 11;rgb:1e1e/1e1e/1e1e ») : on lit et on jette ce qui attend au clavier.
vider_clavier() {
    [ "$ECRAN" = /dev/tty ] || return 0
    local jete
    IFS= read -r -s -t 0.5 -n 10000 -d '' jete < /dev/tty 2>/dev/null
    return 0
}

printf '%s' "$C_ORANGE$C_GRAS"
echo "+----------------------------------------------------------+"
echo "|  Installation d'Athena pour Linux                        |"
echo "+----------------------------------------------------------+"
printf '%s' "$C_FIN"
echo "   Dossier : $RACINE"
echo "   Journal : $LOG"
echo "   Début   : $(date '+%d/%m/%Y %H:%M:%S')"

# --- 1. Vérifications ----------------------------------------------------------------------------------------------------
etape "1. Vérifications"
if [ "$(id -u)" -eq 0 ]; then
    echec "Ne lance pas ce script en administrateur (sudo ou root) : lance « bash install.sh » avec ton compte habituel. Le mot de passe sera demandé seulement quand il le faut."
    exit 1
fi
if [ ! -f "$APP/engine.py" ] || [ ! -f "$APP/requirements.txt" ]; then
    echec "Le dossier « app » d'Athena est introuvable à côté de ce script ($APP). Décompresse toute l'archive, puis relance."
    exit 1
fi
if ! command -v apt-get > /dev/null 2>&1; then
    echec "Ce script est fait pour Ubuntu, Debian et leurs dérivées (apt-get introuvable)."
    exit 1
fi
SYSTEME="$( . /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-Linux}" )"
ok "Système : $SYSTEME"
info "Bureau : ${XDG_CURRENT_DESKTOP:-inconnu}, affichage : ${XDG_SESSION_TYPE:-inconnu}"
if ! curl -sS --max-time 10 -o /dev/null https://huggingface.co 2>/dev/null && ! wget -q --spider --timeout=10 https://huggingface.co 2>/dev/null; then
    info "Internet ne semble pas joignable (ou curl n'est pas encore installé) : on essaie quand même."
fi

# --- 2. Composants du système --------------------------------------------------------------------------------------------
etape "2. Composants du système (apt)"
installe() { dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q "install ok installed"; }
MANQUANTS=()
for p in "${PAQUETS[@]}"; do installe "$p" || MANQUANTS+=("$p"); done
if [ ${#MANQUANTS[@]} -eq 0 ]; then
    passe "Tous déjà présents"
else
    info "À installer : ${MANQUANTS[*]}"
    info "Ton mot de passe (celui de ta session) va être demandé (installation de logiciels du système)."
    if sudo apt-get update && sudo apt-get install -y "${MANQUANTS[@]}"; then
        ok "Composants installés"
    else
        info "Installation groupée impossible : j'essaie un par un."
        for p in "${MANQUANTS[@]}"; do
            if sudo apt-get install -y "$p" > /dev/null 2>&1; then ok "$p installé"; else echec "$p n'a pas pu être installé (sudo apt-get install $p)"; fi
        done
    fi
    for p in "${MANQUANTS[@]}"; do installe "$p" && noter "paquet=$p"; done
fi

# --- 3. Python -----------------------------------------------------------------------------------------------------------
etape "3. Python"
PY=""
for c in python3 python3.14 python3.13 python3.12 python3.11; do
    if command -v "$c" > /dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then PY="$(command -v "$c")"; break; fi
done
if [ -z "$PY" ]; then
    echec "Python 3.11 ou plus récent est introuvable (sudo apt-get install python3 python3-venv)."
else
    ok "$("$PY" --version 2>&1) ($PY)"
fi

# --- 4. Ollama -----------------------------------------------------------------------------------------------------------
ollama_repond() { curl -s --max-time 2 "$OLLAMA_URL/api/version" > /dev/null 2>&1; }
attendre_ollama() {
    local i
    for i in $(seq 1 30); do ollama_repond && return 0; sleep 1; done
    return 1
}
# Service du système créé par le script officiel d'Ollama : il démarre seul, avec ses modèles dans son propre dossier. Un 2e serveur
# lancé par nous les rangerait ailleurs (~/.ollama) et, après un redémarrage, le modèle paraîtrait absent : on attend le service.
service_ollama() {
    local d
    for d in /etc/systemd/system /lib/systemd/system /usr/lib/systemd/system; do [ -f "$d/ollama.service" ] && return 0; done
    return 1
}
OLLAMA_EXE=""
if [ "$SANS_OLLAMA" -eq 1 ]; then
    etape "4. Ollama : sauté (--sans-ollama)"
else
    etape "4. Ollama (fait tourner le modèle de langage)"
    OLLAMA_EXE="$(command -v ollama 2>/dev/null || true)"
    if [ -n "$OLLAMA_EXE" ]; then
        passe "Déjà installé ($OLLAMA_EXE)"
    else
        info "Installation par le script officiel d'Ollama (ollama.com) : ton mot de passe peut être redemandé."
        if curl -fsSL "$URL_OLLAMA_SCRIPT" -o "$TMPD/ollama-install.sh" && sh "$TMPD/ollama-install.sh"; then
            OLLAMA_EXE="$(command -v ollama 2>/dev/null || true)"
        fi
        if [ -n "$OLLAMA_EXE" ]; then ok "Ollama installé ($OLLAMA_EXE)"; noter "ollama=installe"; else echec "Ollama n'a pas pu être installé : voir https://ollama.com/download/linux, puis relance ce script."; fi
    fi
    if [ -n "$OLLAMA_EXE" ] && ! ollama_repond && service_ollama; then
        info "Le service d'Ollama démarre : j'attends qu'il réponde..."
        attendre_ollama || true
    fi
    if [ -n "$OLLAMA_EXE" ] && ! ollama_repond; then
        info "Le serveur d'Ollama ne répond pas : je le démarre."
        (nohup "$OLLAMA_EXE" serve > /dev/null 2>&1 &)
        if attendre_ollama; then ok "Serveur d'Ollama démarré"; else echec "Le serveur d'Ollama ne répond pas (essaie : ollama serve, dans un autre terminal)."; fi
    elif [ -n "$OLLAMA_EXE" ]; then
        ok "Le serveur d'Ollama répond"
    fi
fi

# --- 5. Choix du modèle de langage (seulement à la création de config.toml) -----------------------------------------------
CONFIG="$APP/config.toml"
modele_lu() { sed -n '/^\[llm\]/,/^\[/ s/^modele[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' "$CONFIG" | head -n 1; }
ecrire_modele() {   # ecrire_modele NOM : change seulement la ligne « modele » de [llm] ; 0 si elle est bien écrite
    local nom; nom="$(printf '%s' "$1" | sed 's/[\\&|]/\\&/g')"
    sed -i '/^\[llm\]/,/^\[/ s|^\(modele[[:space:]]*=[[:space:]]*\)"[^"]*"|\1"'"$nom"'"|' "$CONFIG"
    [ "$(modele_lu)" = "$1" ]
}
CONFIG_NEUF=0; [ -f "$CONFIG" ] || CONFIG_NEUF=1
memoire_graphique_mo() {   # mémoire de la plus grosse carte graphique, en Mo (0 si aucune trouvée)
    local max=0 v
    if command -v nvidia-smi > /dev/null 2>&1; then
        for v in $(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null); do
            case "$v" in ''|*[!0-9]*) continue ;; esac
            [ "$v" -gt "$max" ] && max=$v
        done
    fi
    for f in /sys/class/drm/card*/device/mem_info_vram_total; do
        [ -r "$f" ] || continue
        v=$(cat "$f" 2>/dev/null); case "$v" in ''|*[!0-9]*) continue ;; esac
        v=$(( v / 1024 / 1024 )); [ "$v" -gt "$max" ] && max=$v
    done
    echo "$max"
}
SEUIL_GRAND_MO=7680   # 7,5 Go : une carte « 8 Go » annonce un peu moins (7,98 Go chez une RX 6650 XT)
MEMOIRE_VIVE_GO=$(( $(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0) / 1024 / 1024 ))
MODELES=()
if [ "$SANS_OLLAMA" -eq 0 ]; then
    if [ -n "$MODELE_DEMANDE" ]; then
        MODELE_CONFIG="$MODELE_DEMANDE"; MODELES=("$MODELE_DEMANDE")
    elif [ "$CONFIG_NEUF" -eq 0 ]; then
        MODELE_CONFIG="$(modele_lu)"
        [ -z "$MODELE_CONFIG" ] && MODELE_CONFIG="$MODELE_GRAND"
        MODELES=("$MODELE_CONFIG")
    else
        etape "5. Modèle de langage"
        VRAM_MO=$(memoire_graphique_mo)
        VRAM=$(( (VRAM_MO + 512) / 1024 ))   # en Go, arrondi
        if [ "$VRAM_MO" -ge "$SEUIL_GRAND_MO" ]; then
            CONSEIL=2; info "Ta carte graphique a environ $VRAM Go de mémoire : assez pour le modèle complet."
        elif [ "$VRAM_MO" -ge 1024 ]; then
            CONSEIL=1; info "Ta carte graphique a environ $VRAM Go de mémoire : c'est peu pour le modèle complet, qui en demande 8."
        else
            CONSEIL=1; info "Je n'ai pas trouvé de carte graphique avec sa propre mémoire : le modèle tournera sur le processeur (réponses lentes)."
        fi
        info "Mémoire vive : environ $MEMOIRE_VIVE_GO Go."
        echo "   1 = $MODELE_PETIT : léger (~3,3 Go), plus rapide, se trompe un peu plus souvent"
        echo "   2 = $MODELE_GRAND : complet (~6,6 Go), plus fiable, demande 8 Go de mémoire graphique"
        echo "   3 = les deux (~9,9 Go) : Athena démarre avec le conseillé, l'autre se choisit dans ⚙ > Modèle"
        demander "Ton choix (Entrée = $CONSEIL, conseillé) :" "$CONSEIL"
        case "$REPONSE" in
            2) MODELES=("$MODELE_GRAND"); MODELE_CONFIG="$MODELE_GRAND" ;;
            3) if [ "$CONSEIL" = 2 ]; then MODELES=("$MODELE_GRAND" "$MODELE_PETIT"); MODELE_CONFIG="$MODELE_GRAND"
               else MODELES=("$MODELE_PETIT" "$MODELE_GRAND"); MODELE_CONFIG="$MODELE_PETIT"; fi ;;
            1) MODELES=("$MODELE_PETIT"); MODELE_CONFIG="$MODELE_PETIT" ;;
            *) info "Réponse non comprise : je prends le conseillé ($CONSEIL)."
               if [ "$CONSEIL" = 2 ]; then MODELES=("$MODELE_GRAND"); MODELE_CONFIG="$MODELE_GRAND"; else MODELES=("$MODELE_PETIT"); MODELE_CONFIG="$MODELE_PETIT"; fi ;;
        esac
        if [ "$MODELE_CONFIG" = "$MODELE_GRAND" ] && [ "$VRAM_MO" -lt "$SEUIL_GRAND_MO" ] && [ "$MEMOIRE_VIVE_GO" -lt 12 ]; then
            info "Attention : sans carte graphique de 8 Go, le modèle complet demande au moins 12 Go de mémoire vive. Avec $MEMOIRE_VIVE_GO Go, il risque de ne pas tenir."
        fi
        ok "Modèle choisi : ${MODELES[*]}"
    fi
fi

# --- Téléchargement vérifié -------------------------------------------------------------------------------------------------
empreinte() { sha256sum "$1" | cut -d' ' -f1; }
telecharger() {   # telecharger URL DESTINATION SHA256 -> 0 si le fichier est là et intact
    local url="$1" dest="$2" sha="$3" part="$2.part" essai
    for essai in 1 2 3; do
        rm -f "$part"
        if curl -L --fail --retry 2 --retry-delay 3 --connect-timeout 20 --progress-bar -o "$part" "$url"; then
            if [ -z "$sha" ] || [ "$(empreinte "$part")" = "$sha" ]; then mv -f "$part" "$dest"; return 0; fi
            info "Fichier reçu différent de celui attendu (empreinte SHA-256 incorrecte) : refusé."
            rm -f "$part"; return 1
        fi
        [ "$essai" -lt 3 ] && { info "Téléchargement interrompu : nouvel essai dans 5 s."; sleep 5; }
    done
    rm -f "$part"; return 1
}
modele_fichier() {   # modele_fichier NOM URL DESTINATION SHA256
    local nom="$1" url="$2" dest="$3" sha="$4"
    mkdir -p "$(dirname "$dest")"
    if [ -f "$dest" ]; then
        if [ "$(empreinte "$dest")" = "$sha" ]; then passe "$nom : déjà présent"; return 0; fi
        info "$nom : fichier présent mais différent de celui attendu, je le retélécharge."
    fi
    info "$nom : téléchargement..."
    if telecharger "$url" "$dest" "$sha"; then ok "$nom installé"; else echec "$nom : téléchargement impossible ($url)"; fi
}

# --- 6. Whisper (transcription de la voix) --------------------------------------------------------------------------------
etape "6. Whisper : programme (compilé sur ce PC) et modèle"
WHISPER_CPU="$RACINE/whisper-cpu"
if [ -x "$WHISPER_CPU/whisper-server" ] && [ -x "$WHISPER_CPU/whisper-cli" ]; then
    passe "Programme déjà compilé ($WHISPER_CPU)"
elif ! command -v cmake > /dev/null 2>&1 || ! command -v g++ > /dev/null 2>&1; then
    echec "Whisper ne peut pas être compilé : cmake ou g++ manque (sudo apt-get install build-essential cmake)."
else
    COMPIL_LOG="$RACINE/whisper-compilation.log"
    info "Téléchargement du code de whisper.cpp $VERSION_WHISPER..."
    if curl -L --fail --retry 3 --progress-bar -o "$TMPD/whisper.tar.gz" "$URL_WHISPER_SRC" && tar -xzf "$TMPD/whisper.tar.gz" -C "$TMPD"; then
        SRC="$(find "$TMPD" -maxdepth 1 -type d -name 'whisper.cpp-*' | head -n 1)"
        info "Compilation (quelques minutes, détails dans whisper-compilation.log)..."
        if { cmake -S "$SRC" -B "$TMPD/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
                 -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON -DWHISPER_BUILD_SERVER=ON -DWHISPER_SDL2=OFF -DGGML_NATIVE=ON \
             && cmake --build "$TMPD/build" --config Release -j "$(nproc)" --target whisper-server whisper-cli; } > "$COMPIL_LOG" 2>&1 \
           && [ -x "$TMPD/build/bin/whisper-server" ] && [ -x "$TMPD/build/bin/whisper-cli" ]; then
            mkdir -p "$WHISPER_CPU"
            cp -f "$TMPD/build/bin/whisper-server" "$TMPD/build/bin/whisper-cli" "$WHISPER_CPU/"
            ok "Whisper compilé ($WHISPER_CPU)"
        else
            echec "La compilation de Whisper a échoué. Fin du journal de compilation :"
            tail -n 15 "$COMPIL_LOG" | sed 's/^/      /'
        fi
    else
        echec "Téléchargement du code de whisper.cpp impossible ($URL_WHISPER_SRC)"
    fi
fi
modele_fichier "Modèle Whisper (ggml-small-q5_1.bin, 190 Mo)" "$URL_WHISPER_MODELE" "$RACINE/whisper/ggml-small-q5_1.bin" "$SHA_WHISPER_MODELE"

# --- 7. Voix, mot de réveil, fin de phrase ----------------------------------------------------------------------------------
etape "7. Voix (Kokoro), mot de réveil (Vosk), fin de phrase (Silero)"
modele_fichier "Kokoro : kokoro-v1.0.onnx (310 Mo)" "$URL_KOKORO_MODELE" "$RACINE/kokoro/kokoro-v1.0.onnx" "$SHA_KOKORO_MODELE"
modele_fichier "Kokoro : voices-v1.0.bin (27 Mo)" "$URL_KOKORO_VOIX" "$RACINE/kokoro/voices-v1.0.bin" "$SHA_KOKORO_VOIX"
VOSK_DIR="$RACINE/vosk/vosk-model-small-fr-0.22"
if [ -f "$VOSK_DIR/am/final.mdl" ] && [ -f "$VOSK_DIR/conf/model.conf" ]; then
    passe "Vosk : déjà présent"
else
    VOSK_OK=0
    for source in "miroir Hugging Face (Rhasspy)|$URL_VOSK_MIROIR" "serveur officiel de Vosk|$URL_VOSK"; do
        info "Vosk : téléchargement depuis le ${source%%|*}..."
        if telecharger "${source#*|}" "$TMPD/vosk.zip" "$SHA_VOSK"; then VOSK_OK=1; break; fi
    done
    if [ "$VOSK_OK" -eq 1 ]; then
        rm -rf "$VOSK_DIR"; mkdir -p "$RACINE/vosk"
        if unzip -q -o "$TMPD/vosk.zip" -d "$RACINE/vosk" && [ -f "$VOSK_DIR/am/final.mdl" ]; then ok "Vosk installé"; else echec "Vosk : archive impossible à décompresser"; fi
    else
        echec "Vosk : aucune source n'a donné le bon fichier"
    fi
fi
modele_fichier "Silero (fin de phrase, 2 Mo)" "$URL_SILERO" "$RACINE/silero/silero_vad.onnx" "$SHA_SILERO"

# --- 8. Python d'Athena (venv) et bibliothèques -----------------------------------------------------------------------------
etape "8. Python d'Athena (venv) et bibliothèques"
VENV_PY="$RACINE/venv/bin/python"
if [ -z "$PY" ]; then
    echec "venv non créé : Python manque."
else
    if [ -x "$VENV_PY" ] && "$VENV_PY" -c 'import sys' 2>/dev/null; then
        passe "venv déjà présent"
    else
        rm -rf "$RACINE/venv"
        if "$PY" -m venv "$RACINE/venv"; then ok "venv créé"; else echec "venv impossible à créer (sudo apt-get install python3-venv)"; fi
    fi
    if [ -x "$VENV_PY" ]; then
        export PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONIOENCODING=utf-8
        "$VENV_PY" -m pip --version > /dev/null 2>&1 || "$VENV_PY" -m ensurepip --upgrade --default-pip > /dev/null 2>&1
        PIP_OK=0
        for essai in 1 2; do
            info "Installation des bibliothèques (PySide6, onnxruntime, Kokoro, Vosk...) : quelques minutes la première fois."
            if "$VENV_PY" -m pip install -r "$APP/requirements.txt"; then PIP_OK=1; break; fi
            [ "$essai" -lt 2 ] && { info "Échec : nouvel essai dans 5 s."; sleep 5; }
        done
        if [ "$PIP_OK" -eq 1 ]; then ok "Bibliothèques installées"; else echec "Les bibliothèques n'ont pas pu être installées (voir les messages de pip ci-dessus)."; fi
        if [ "$PIP_OK" -eq 1 ]; then
            if (cd "$APP" && "$VENV_PY" -c "import sys; sys.path.insert(0, '.'); import ui_qt" > "$TMPD/verif.txt" 2>&1); then
                ok "Athena se charge correctement (PySide6, moteur, son)"
            else
                echec "Athena ne se charge pas. Message :"
                tail -n 8 "$TMPD/verif.txt" | sed 's/^/      /'
            fi
        fi
    fi
fi

# --- 9. Configuration ---------------------------------------------------------------------------------------------------------
etape "9. Configuration (config.toml)"
if [ "$CONFIG_NEUF" -eq 0 ]; then
    passe "config.toml existe déjà : tes réglages sont gardés"
elif [ ! -f "$APP/config.exemple.toml" ]; then
    echec "config.exemple.toml introuvable dans $APP"
else
    cp "$APP/config.exemple.toml" "$CONFIG"
    if [ -n "${MODELE_CONFIG:-}" ]; then
        if ecrire_modele "$MODELE_CONFIG"; then ok "config.toml créé (modèle : $MODELE_CONFIG)"
        else echec "config.toml créé, mais le modèle n'a pas pu y être écrit : mets modele = \"$MODELE_CONFIG\" dans la section [llm]."; fi
    else
        ok "config.toml créé"
    fi
    # Whisper utilise un fil par cœur du processeur : pas plus que de cœurs réels (8 par défaut).
    COEURS=$(lscpu -p=core 2>/dev/null | grep -v '^#' | sort -u | wc -l)
    [ "${COEURS:-0}" -lt 1 ] && COEURS=$(nproc)
    [ "$COEURS" -gt 8 ] && COEURS=8
    if [ "$COEURS" -ne 8 ]; then
        sed -i '/^\[whisper\]/,/^\[/ s/^\(threads[[:space:]]*=[[:space:]]*\)[0-9]*/\1'"$COEURS"'/' "$CONFIG"
        info "Whisper utilisera $COEURS cœur(s) du processeur."
    fi
fi

# --- 10. Modèle de langage --------------------------------------------------------------------------------------------------
if [ "$SANS_OLLAMA" -eq 0 ]; then
    etape "10. Modèle de langage (Ollama)"
    if [ -z "$OLLAMA_EXE" ] || ! ollama_repond; then
        echec "Modèle ${MODELES[*]:-} non téléchargé : Ollama manque ou ne répond pas."
    else
        for m in "${MODELES[@]}"; do
            if "$OLLAMA_EXE" list 2>/dev/null | awk 'NR > 1 {print $1}' | grep -qx -- "$m"; then
                passe "$m : déjà présent"
            else
                info "$m : téléchargement (plusieurs Go, patience)..."
                if "$OLLAMA_EXE" pull "$m" > "$ECRAN" 2>&1; then ok "$m installé"; noter "modele=$m"; else echec "$m : téléchargement impossible (relance plus tard : ollama pull $m)"; fi
                vider_clavier
            fi
        done
        # --modele avec un config.toml déjà là : Athena doit utiliser le modèle demandé (seulement s'il est bien installé).
        if [ -n "$MODELE_DEMANDE" ] && [ "$CONFIG_NEUF" -eq 0 ] && [ -f "$CONFIG" ]; then
            ANCIEN="$(modele_lu)"
            if [ "$ANCIEN" = "$MODELE_DEMANDE" ]; then :
            elif ! "$OLLAMA_EXE" list 2>/dev/null | awk 'NR > 1 {print $1}' | grep -qxF -- "$MODELE_DEMANDE"; then
                info "Athena reste réglée sur ${ANCIEN:-son modèle actuel} : $MODELE_DEMANDE n'est pas dans la liste d'Ollama."
            elif ecrire_modele "$MODELE_DEMANDE"; then ok "Athena utilisera $MODELE_DEMANDE (avant : ${ANCIEN:-non réglé}) : config.toml mis à jour"
            else echec "Le modèle n'a pas pu être écrit dans config.toml : mets modele = \"$MODELE_DEMANDE\" dans la section [llm]."; fi
        fi
    fi
fi

# --- 11. Lanceurs et raccourci ---------------------------------------------------------------------------------------------
etape "11. Raccourci « Athena »"
chmod +x "$RACINE/Athena.sh" "$RACINE/Diagnostic.sh" "$RACINE/install.sh" "$RACINE/desinstaller.sh" 2>/dev/null || true
if [ "$SANS_RACCOURCI" -eq 1 ]; then
    passe "Sauté (--sans-raccourci)"
else
    case "$RACINE" in
        *[\"\`\$\\%]*) echec "Raccourci non créé : le chemin du dossier contient un caractère spécial (\" \` \$ \\ ou %). Lance Athena avec : bash Athena.sh" ;;
        *)
            APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
            mkdir -p "$APPS"
            cat > "$APPS/athena.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Athena
Comment=Assistant local, vocal et écrit
Exec="$RACINE/venv/bin/python" "$APP/Athena.pyw"
Path=$APP
Icon=$APP/assets/athena-qt.png
Terminal=false
Categories=Utility;
StartupNotify=true
EOF
            command -v update-desktop-database > /dev/null 2>&1 && update-desktop-database "$APPS" > /dev/null 2>&1
            ok "Athena est dans la liste des applications (touche Super, puis tape « Athena »)"
            ;;
    esac
fi

# --- Bilan -------------------------------------------------------------------------------------------------------------------
etape "Bilan"
verif() { if [ -e "$2" ]; then ok "$1"; else printf '   %s[MANQUE]%s %s\n' "$C_ROUGE" "$C_FIN" "$1"; fi; }
verif "venv (Python d'Athena)"        "$RACINE/venv/bin/python"
verif "Whisper : programme"           "$WHISPER_CPU/whisper-server"
verif "Whisper : modèle"              "$RACINE/whisper/ggml-small-q5_1.bin"
verif "Kokoro : modèle"               "$RACINE/kokoro/kokoro-v1.0.onnx"
verif "Kokoro : voix"                 "$RACINE/kokoro/voices-v1.0.bin"
verif "Vosk"                          "$VOSK_DIR/am/final.mdl"
verif "Silero"                        "$RACINE/silero/silero_vad.onnx"
verif "config.toml"                   "$CONFIG"
if [ "$SANS_OLLAMA" -eq 0 ]; then
    if [ -n "$OLLAMA_EXE" ]; then ok "Ollama"; else printf '   %s[MANQUE]%s %s\n' "$C_ROUGE" "$C_FIN" "Ollama"; fi
fi
echo
if [ "$NB_ERREURS" -eq 0 ]; then
    printf '%s%s%s\n' "$C_VERT$C_GRAS" "   Installation terminée." "$C_FIN"
    echo "   Lance Athena depuis la liste des applications (touche Super, puis « Athena »),"
    echo "   ou dans ce terminal : bash Athena.sh   (bash Athena.sh --console pour voir ses messages en direct)"
    echo "   Pour la retirer un jour : bash desinstaller.sh"
    vider_clavier
    exit 0
else
    printf '%s   Installation incomplète : %s erreur(s).%s\n' "$C_ROUGE$C_GRAS" "$NB_ERREURS" "$C_FIN"
    echo "   Corrige ce qui est indiqué plus haut, puis relance : bash install.sh (ce qui est déjà fait sera sauté)."
    echo "   Pour demander de l'aide, joins le fichier installation.log."
    exit 1
fi
