#!/usr/bin/env bash
# Désinstallateur d'Athena pour Linux.
#
#   Lancement, dans un terminal ouvert dans ce dossier :   bash desinstaller.sh
#
# Toujours retirés (ils ne servent qu'à Athena) : le code, le Python d'Athena (venv), Whisper, Kokoro, Vosk, Silero,
# le raccourci « Athena » et les journaux. Des questions (réponse par défaut : non) pour tes données, tes clés écrites
# dans ~/.profile, les modèles de langage d'Athena et Ollama. Rien n'est supprimé avant le récapitulatif et le mot SUPPRIMER.
# Seuls des noms connus sont supprimés, jamais le dossier en bloc : un fichier à toi rangé ici est gardé.
# Les composants du système ajoutés par install.sh (apt) sont gardés : d'autres programmes peuvent s'en servir.
#
# Options : --simulation   (montre ce qui serait supprimé, ne supprime rien)
set -u

main() {
SIMULATION=0
while [ $# -gt 0 ]; do
    case "$1" in
        --simulation) SIMULATION=1 ;;
        -h|--help) sed -n '2,12p' "$0"; return 0 ;;
        *) echo "Option inconnue : $1 (voir : bash desinstaller.sh --help)"; return 2 ;;
    esac
    shift
done

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$RACINE/app"
NOTE="$RACINE/installe-par-athena.txt"
SYS="${ATHENA_SYS_PREFIX:-}"            # vide en vrai ; un dossier d'essai pour les tests (jamais le vrai système)
OLLAMA_URL="http://127.0.0.1:11434"
DONNEES_COFFRE="${XDG_DATA_HOME:-$HOME/.local/share}/athena"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
PROFIL="$HOME/.profile"
RESTES=()

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
    C_ORANGE=$'\e[38;5;208m'; C_VERT=$'\e[32m'; C_ROUGE=$'\e[31m'; C_JAUNE=$'\e[33m'; C_GRIS=$'\e[90m'; C_GRAS=$'\e[1m'; C_FIN=$'\e[0m'
else
    C_ORANGE=""; C_VERT=""; C_ROUGE=""; C_JAUNE=""; C_GRIS=""; C_GRAS=""; C_FIN=""
fi
etape() { printf '\n%s== %s%s\n' "$C_ORANGE$C_GRAS" "$1" "$C_FIN"; }
ok()    { printf '   %s[OK]%s %s\n' "$C_VERT" "$C_FIN" "$1"; }
info()  { printf '    %s\n' "$1"; }
gris()  { printf '    %s%s%s\n' "$C_GRIS" "$1" "$C_FIN"; }
avert() { printf '    %s%s%s\n' "$C_JAUNE" "$1" "$C_FIN"; }
echec() { printf '   %s[ERREUR]%s %s\n' "$C_ROUGE" "$C_FIN" "$1"; RESTES+=("$1"); }

# Question au clavier ; Entrée (ou pas de clavier) = non.
oui() {
    local r=""
    printf '   %s (o/N) ' "$1"
    IFS= read -r r || r=""
    case "$r" in o|O|oui|Oui|OUI|y|Y|yes) return 0 ;; *) return 1 ;; esac
}

# existants DOSSIER motif... : chemins qui existent (les motifs avec * sont développés, rien si aucun ne correspond)
existants() {
    local d="$1" m f; shift
    [ -d "$d" ] || return 0
    for m in "$@"; do
        for f in "$d"/$m; do [ -e "$f" ] || [ -L "$f" ] && printf '%s\n' "$f"; done
    done
}
supprimer() {   # supprimer CHEMIN : un lien est retiré sans suivre sa cible
    if rm -rf -- "$1" 2>/dev/null && [ ! -e "$1" ] && [ ! -L "$1" ]; then ok "$(basename "$1")"; else echec "$1"; fi
}
retirer_si_vide() { [ -d "$1" ] && rmdir -- "$1" 2>/dev/null; return 0; }
taille() { du -sch -- "$@" 2>/dev/null | tail -n 1 | cut -f1; }

athena_ouverte() {
    local verrou="${XDG_RUNTIME_DIR:-/tmp}/Athena-assistant-local.lock"
    if [ -f "$verrou" ] && command -v flock > /dev/null 2>&1; then
        flock -n "$verrou" true 2>/dev/null || return 0
    fi
    # Athena lancée par le raccourci ou par Athena.sh : le Python de son venv, avec Athena.pyw ou ui_qt.py
    command -v pgrep > /dev/null 2>&1 && pgrep -af -- '(Athena\.pyw|ui_qt\.py)' 2>/dev/null | grep -qF -- "$RACINE/" && return 0
    return 1
}

ollama_repond() { curl -s --max-time 2 "$OLLAMA_URL/api/version" > /dev/null 2>&1; }
PID_SERVEUR=""
demarrer_ollama() {   # serveur d'Ollama lancé le temps de lister ou retirer les modèles (arrêté par arreter_ollama)
    local i
    ollama_repond && return 0
    [ -z "$PID_SERVEUR" ] && { nohup "$OLLAMA_EXE" serve > /dev/null 2>&1 & PID_SERVEUR=$!; }
    for i in $(seq 1 15); do ollama_repond && return 0; sleep 1; done
    return 1
}
arreter_ollama() { [ -n "$PID_SERVEUR" ] && kill "$PID_SERVEUR" 2>/dev/null; PID_SERVEUR=""; return 0; }
modele_config() {
    local m=""
    [ -f "$APP/config.toml" ] && m="$(sed -n '/^\[llm\]/,/^\[/ s/^modele[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' "$APP/config.toml" | head -n 1)"
    echo "${m:-qwen3.5:9b}"
}

# --- Vérifications -----------------------------------------------------------------------------------------------------
echo
printf '%sDésinstallation d'"'"'Athena%s%s\n' "$C_GRAS" "$([ "$SIMULATION" -eq 1 ] && echo ' (SIMULATION : rien ne sera supprimé)')" "$C_FIN"
echo "Dossier : $RACINE"
if [ "$(id -u)" -eq 0 ]; then
    echo "${C_ROUGE}Ne lance pas ce script en administrateur (sudo ou root) : lance « bash desinstaller.sh » avec ton compte habituel.${C_FIN}"
    return 1
fi
if [ ! -f "$APP/engine.py" ] || [ ! -f "$RACINE/install.sh" ]; then
    echo "${C_ROUGE}Ce dossier n'est pas celui d'Athena : rien n'a été supprimé.${C_FIN}"
    return 1
fi
if [ "$SIMULATION" -eq 0 ]; then
    local essai
    for essai in 1 2 3; do
        athena_ouverte || break
        echo; avert "Athena est encore ouverte."
        printf '   Ferme-la, puis appuie sur Entrée '; read -r _ || break
    done
    if athena_ouverte; then echo "${C_ROUGE}Athena est toujours ouverte : rien n'a été supprimé.${C_FIN}"; return 1; fi
fi

# --- Ce qui existe -----------------------------------------------------------------------------------------------------
local DEPOT=0
{ [ -e "$APP/.git" ] || [ -e "$RACINE/.git" ]; } && DEPOT=1
mapfile -t DOSSIERS < <(existants "$RACINE" venv whisper whisper-cpu kokoro vosk silero)
mapfile -t DONNEES < <(existants "$APP" config.toml 'config.toml.*' 'prefs.json*' 'history.json*' 'reminders.json*' 'routines.json*' \
                                        'usage.json*' 'veille_vue.json*' 'agenda_token.json*' 'athena.db*')
mapfile -t COFFRE < <(existants "$DONNEES_COFFRE" cle-coffre coffre-trousseau)
CODE=()
if [ "$DEPOT" -eq 0 ]; then
    mapfile -t CODE < <(
        existants "$APP" '*.py' '*.pyw' '*.ps1' '*.bat' requirements.txt requirements-dev.txt pytest.ini tests .pytest_cache \
                         config.exemple.toml .gitignore .gitattributes assets installateur 'athena.log*' 'mail_icon_*.png'
        existants "$RACINE/docs/captures" 'Athena*.png'
        existants "$RACINE/docs" logo.png
        existants "$RACINE" install.sh Athena.sh Diagnostic.sh desinstaller.sh LISEZMOI-LINUX.txt \
                            Installer.bat Configurer.bat Athena.bat Desinstaller.bat Diagnostic.bat
        if [ -f "$RACINE/README.md" ] && grep -qE '^# Athena( |$)' "$RACINE/README.md"; then   # sinon ce README n'est pas le nôtre
            existants "$RACINE" README.md LICENSE NOTICE .gitignore .gitattributes .github
        fi
    )
fi
mapfile -t JOURNAUX < <(existants "$RACINE" 'athena.log*' installation.log whisper-compilation.log diagnostic.txt; existants "$APP" __pycache__)
mapfile -t TEMPS < <(existants "${TMPDIR:-/tmp}" athena_whisper_server.log Athena-maj)
RACCOURCI=""
if [ -f "$APPS/athena.desktop" ] && grep -qF -- "$APP/Athena.pyw" "$APPS/athena.desktop"; then RACCOURCI="$APPS/athena.desktop"; fi
mapfile -t VARIABLES < <([ -f "$PROFIL" ] && sed -n 's/^[[:space:]]*export[[:space:]]\{1,\}\(ATHENA_[A-Z0-9_]*\)=.*/\1/p' "$PROFIL" | sort -u)

local OLLAMA_EXE OLLAMA_NOTRE=0 NOTE_LUE=0
OLLAMA_EXE="$(command -v ollama 2>/dev/null || true)"
[ -f "$NOTE" ] && NOTE_LUE=1
grep -qx 'ollama=installe' "$NOTE" 2>/dev/null && OLLAMA_NOTRE=1
# Seuls ces composants peuvent être proposés au retrait : les autres (python3, curl, bibliothèques graphiques...) font partie du
# système ou du bureau, les retirer pourrait casser Ubuntu.
local RETIRABLES=" python3-venv build-essential cmake unzip pciutils libportaudio2 libsndfile1 libxcb-cursor0 libxkbcommon-x11-0 " p
PAQUETS=()
while IFS= read -r p; do case "$RETIRABLES" in *" $p "*) PAQUETS+=("$p") ;; esac; done < <(sed -n 's/^paquet=\([a-z0-9.+-]*\)$/\1/p' "$NOTE" 2>/dev/null)
MODELES=()
if [ -n "$OLLAMA_EXE" ]; then
    local installes m
    demarrer_ollama || true
    installes="$("$OLLAMA_EXE" list 2>/dev/null | awk 'NR > 1 {print $1}')"
    for m in $(printf '%s\n' "$(modele_config)" qwen3.5:9b qwen3.5:4b | awk '!vu[$0]++'); do
        printf '%s\n' "$installes" | grep -qxF -- "$m" && MODELES+=("$m")
        printf '%s\n' "$installes" | grep -qxF -- "$m:latest" && MODELES+=("$m:latest")
    done
fi

# --- Questions ---------------------------------------------------------------------------------------------------------
etape "Que veux-tu supprimer en plus d'Athena ?"
gris "Entrée = non, on garde."
echo
local O_DONNEES=0 O_VARIABLES=0 O_MODELES=0 O_OLLAMA=0
if [ ${#DONNEES[@]} -gt 0 ] || [ ${#COFFRE[@]} -gt 0 ]; then
    oui "Tes réglages, discussions, rappels, routines, et les clés enregistrées dans Athena ?" && O_DONNEES=1
fi
if [ ${#VARIABLES[@]} -gt 0 ]; then
    oui "Tes ${#VARIABLES[@]} clé(s) écrite(s) dans ~/.profile (${VARIABLES[*]}) ?" && O_VARIABLES=1
fi
if [ -n "$OLLAMA_EXE" ]; then
    if [ "$OLLAMA_NOTRE" -eq 1 ]; then
        oui "Ollama, avec tous ses modèles ? (installé par install.sh ; non si un autre programme s'en sert)" && O_OLLAMA=1
    elif [ "$NOTE_LUE" -eq 1 ]; then
        gris "Ollama était déjà installé avant Athena : je n'y touche pas."
    else
        oui "Ollama, avec tous ses modèles ? (je ne sais pas s'il était là avant Athena ; non si un autre programme s'en sert)" && O_OLLAMA=1
    fi
    if [ "$O_OLLAMA" -eq 1 ]; then O_MODELES=1
    elif [ ${#MODELES[@]} -gt 0 ]; then
        oui "Seulement les modèles de langage d'Athena (${MODELES[*]}, plusieurs Go) ?" && O_MODELES=1
    fi
fi

# --- Récapitulatif -----------------------------------------------------------------------------------------------------
etape "Ce qui va être supprimé"
[ ${#DOSSIERS[@]} -gt 0 ] && info "Dossiers   : $(for d in "${DOSSIERS[@]}"; do printf '%s ' "$(basename "$d")"; done)($(taille "${DOSSIERS[@]}"))"
[ ${#CODE[@]} -gt 0 ]     && info "Code       : le contenu de app et les fichiers de lancement (${#CODE[@]} éléments)"
[ ${#JOURNAUX[@]} -gt 0 ] && info "Journaux   : $(for d in "${JOURNAUX[@]}"; do printf '%s ' "$(basename "$d")"; done)"
[ -n "$RACCOURCI" ]       && info "Raccourci  : $RACCOURCI"
[ "$O_DONNEES" -eq 1 ]    && info "Données    : $(for d in "${DONNEES[@]}"; do printf '%s ' "$(basename "$d")"; done)+ la clé du coffre (trousseau)"
[ "$O_VARIABLES" -eq 1 ]  && info "Clés       : ${VARIABLES[*]} (lignes retirées de ~/.profile, copie gardée)"
[ "$O_MODELES" -eq 1 ] && [ ${#MODELES[@]} -gt 0 ] && info "Modèles    : ${MODELES[*]}"
[ "$O_OLLAMA" -eq 1 ]     && info "Programme  : Ollama (service, programme, bibliothèques, tous ses modèles)"
etape "Ce qui est gardé"
[ "$DEPOT" -eq 1 ] && avert "Le code : c'est un dépôt Git, il peut contenir du travail non envoyé. Supprime-le à la main si tu veux."
if [ "$O_DONNEES" -eq 0 ] && { [ ${#DONNEES[@]} -gt 0 ] || [ ${#COFFRE[@]} -gt 0 ]; }; then info "Tes données, dans $APP (et la clé du coffre)"; fi
[ ${#VARIABLES[@]} -gt 0 ] && [ "$O_VARIABLES" -eq 0 ] && info "Tes clés écrites dans ~/.profile"
if [ -n "$OLLAMA_EXE" ] && [ "$O_OLLAMA" -eq 0 ]; then info "Ollama$([ "$O_MODELES" -eq 0 ] && [ ${#MODELES[@]} -gt 0 ] && echo " et les modèles d'Athena")"; fi
if [ ${#PAQUETS[@]} -gt 0 ]; then
    info "Les composants du système ajoutés par install.sh (d'autres programmes peuvent s'en servir) :"
    gris "${PAQUETS[*]}"
    gris "Pour les retirer quand même : sudo apt-get remove ${PAQUETS[*]}  (apt montre ce qui partira et demande confirmation)"
else
    info "Les composants du système (apt) : d'autres programmes peuvent s'en servir"
fi
info "Tout autre fichier que tu aurais rangé dans ce dossier"

echo
if [ "$SIMULATION" -eq 1 ]; then arreter_ollama; echo "${C_VERT}Simulation terminée : rien n'a été supprimé.${C_FIN}"; return 0; fi
avert "Cette suppression est définitive (pas de passage par la corbeille)."
local confirme=""
printf '   Tape SUPPRIMER pour confirmer, ou Entrée pour annuler : '; IFS= read -r confirme || confirme=""
if [ "$(printf '%s' "$confirme" | tr -d '[:space:]')" != "SUPPRIMER" ]; then arreter_ollama; echo "${C_VERT}Annulé : rien n'a été supprimé.${C_FIN}"; return 0; fi

# --- Suppression -------------------------------------------------------------------------------------------------------
etape "Suppression"
cd "$HOME" 2>/dev/null || cd /
if [ "$O_DONNEES" -eq 1 ]; then          # la clé du coffre d'abord : il faut encore le Python d'Athena pour parler au trousseau
    local py="$RACINE/venv/bin/python"
    if [ -x "$py" ] && "$py" -c 'import keyring, sys
try: keyring.delete_password("Athena", "cle-coffre")
except keyring.errors.PasswordDeleteError: pass
sys.exit(0)' > /dev/null 2>&1; then
        ok "clé du coffre (trousseau)"
    elif command -v secret-tool > /dev/null 2>&1 && secret-tool clear service Athena username cle-coffre > /dev/null 2>&1; then
        ok "clé du coffre (trousseau)"
    elif [ -f "$DONNEES_COFFRE/coffre-trousseau" ]; then
        echec "clé du coffre : retire l'entrée « Athena » à la main dans l'application Mots de passe et clés (Seahorse)"
    fi
fi
if [ "$O_MODELES" -eq 1 ] && [ ${#MODELES[@]} -gt 0 ] && [ -n "$OLLAMA_EXE" ]; then
    demarrer_ollama || true
    for m in "${MODELES[@]}"; do
        if "$OLLAMA_EXE" rm "$m" > /dev/null 2>&1; then ok "modèle $m"; else echec "modèle $m : plus tard, tape  ollama rm $m"; fi
    done
fi
arreter_ollama
if [ "$O_OLLAMA" -eq 1 ]; then          # marche à suivre de la documentation d'Ollama pour Linux (partie « Uninstall »)
    info "Ton mot de passe (celui de ta session) va être demandé pour retirer Ollama."
    if sudo -v; then
        local service="$SYS/etc/systemd/system/ollama.service" bin lib trouve=0
        if [ -f "$service" ]; then
            sudo systemctl stop ollama > /dev/null 2>&1; sudo systemctl disable ollama > /dev/null 2>&1
            if sudo rm -f -- "$service"; then ok "service d'Ollama"; else echec "service d'Ollama ($service)"; fi
            sudo systemctl daemon-reload > /dev/null 2>&1
        fi
        for bin in "$SYS/usr/local/bin/ollama" "$SYS/usr/bin/ollama" "$SYS/bin/ollama"; do
            [ -e "$bin" ] || continue
            trouve=1
            lib="$(dirname "$(dirname "$bin")")/lib/ollama"
            if [ -d "$lib" ]; then if sudo rm -rf -- "$lib"; then ok "bibliothèques d'Ollama ($lib)"; else echec "$lib"; fi; fi
            if sudo rm -f -- "$bin"; then ok "programme Ollama ($bin)"; else echec "$bin"; fi
        done
        [ "$trouve" -eq 0 ] && echec "programme Ollama ($OLLAMA_EXE) : emplacement inattendu, retire-le à la main"
        if getent passwd ollama > /dev/null 2>&1; then sudo userdel ollama > /dev/null 2>&1 && ok "utilisateur ollama"; fi
        if getent group ollama > /dev/null 2>&1; then sudo groupdel ollama > /dev/null 2>&1 && ok "groupe ollama"; fi
        if [ -d "$SYS/usr/share/ollama" ]; then
            if sudo rm -rf -- "$SYS/usr/share/ollama"; then ok "modèles d'Ollama ($SYS/usr/share/ollama)"; else echec "$SYS/usr/share/ollama"; fi
        fi
    else
        echec "Ollama : mot de passe refusé, Ollama est gardé"
    fi
fi
for d in "${DOSSIERS[@]}"; do supprimer "$d"; done
[ -n "$RACCOURCI" ] && { supprimer "$RACCOURCI"; command -v update-desktop-database > /dev/null 2>&1 && update-desktop-database "$APPS" > /dev/null 2>&1; }
if [ "$O_VARIABLES" -eq 1 ]; then
    if cp -p -- "$PROFIL" "$PROFIL.avant-desinstallation-athena" && sed -i '/^[[:space:]]*export[[:space:]]\{1,\}ATHENA_[A-Z0-9_]*=/d' "$PROFIL"; then
        ok "clés retirées de ~/.profile (copie : ~/.profile.avant-desinstallation-athena ; elles restent actives jusqu'à la fin de ta session)"
    else
        echec "~/.profile : retire à la main les lignes export ATHENA_..."
    fi
fi
if [ "$O_DONNEES" -eq 1 ]; then
    for d in "${DONNEES[@]}" "${COFFRE[@]}"; do supprimer "$d"; done
    retirer_si_vide "$DONNEES_COFFRE"
fi
for d in "${TEMPS[@]}"; do rm -rf -- "$d" 2>/dev/null; done
for d in "${JOURNAUX[@]}"; do supprimer "$d"; done
[ -f "$NOTE" ] && { [ "$O_OLLAMA" -eq 1 ] || [ "$DEPOT" -eq 0 ]; } && supprimer "$NOTE"
for d in "${CODE[@]}"; do supprimer "$d"; done           # le code en dernier : si on s'arrête avant, on peut relancer
if [ "$DEPOT" -eq 0 ]; then
    retirer_si_vide "$RACINE/docs/captures"; retirer_si_vide "$RACINE/docs"; retirer_si_vide "$APP"; retirer_si_vide "$RACINE"
fi

echo
if [ ${#RESTES[@]} -eq 0 ]; then echo "${C_VERT}Athena est désinstallée.${C_FIN}"
else
    echo "${C_JAUNE}Athena est désinstallée, sauf ${#RESTES[@]} élément(s) :${C_FIN}"
    for d in "${RESTES[@]}"; do echo "  - $d"; done
fi
if [ "$O_DONNEES" -eq 1 ]; then echo "Si tu avais connecté ton agenda Google, retire aussi l'accès côté Google : https://myaccount.google.com/permissions"; fi
[ -d "$RACINE" ] && echo "Il reste des fichiers dans $RACINE."
[ ${#RESTES[@]} -eq 0 ]
}

main "$@"
exit $?
