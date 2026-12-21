<div align="center">

<img src="docs/logo.png" alt="Logo d'Athena" width="128">

# Athena — assistant local - vocal et écris

**Ton assistant vocal en français, qui tourne sur ton PC.**
Tu parles ou tu écris, Athena réfléchit sur ta carte graphique et te répond à l'écran et à voix haute.

![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6)
![Python](https://img.shields.io/badge/Python-3.12-3776AB)
![Modèle](https://img.shields.io/badge/mod%C3%A8le-Qwen%203.5%20via%20Ollama-F55A0D)
![Local](https://img.shields.io/badge/IA-100%20%25%20locale-2ea44f)
![Version](https://img.shields.io/badge/version-0.12.1%20b%C3%AAta-F55A0D)
![Licence](https://img.shields.io/badge/licence-MIT-lightgrey)

[Aperçu](#-aperçu) · [Fonctions](#-ce-quathena-sait-faire) · [Installation](#-installation) · [Confidentialité](#-confidentialité) · [Donner ton avis](#-tester-et-donner-son-avis)

</div>

---

Le but : un assistant utile au quotidien **qui garde tes données chez toi**. Le modèle de langage, la reconnaissance vocale et la synthèse vocale tournent tous en local ; seules les recherches web, la météo et les services que tu actives (mails, agenda) sortent de ta machine.

> [!NOTE]
> **Projet personnel, en bêta.** Il est développé avec l'aide d'une IA (Claude) et son auteur s'en sert tous les jours, mais il n'a tourné que sur quelques PC (voir [Matériel](#-matériel-et-système)). Attends-toi à adapter quelques réglages, et [dis-moi comment ça se passe chez toi](#-tester-et-donner-son-avis).

## 🖼 Aperçu

Une interface sombre et sobre : l'historique des discussions à gauche, la conversation au centre, les compteurs de recherche et les menus « Routines » et « Rappels » en haut, le bouton « Aides » en bas à droite.

![L'écran d'accueil](docs/captures/Athena1.png)

<table>
<tr>
<td width="50%" valign="top">

**🔁 Menu « Routines »** — tes routines d'un coup d'œil : un clic pour en lancer une, la modifier ou en créer une nouvelle.

![Le menu « Routines »](docs/captures/Athena3.png)

</td>
<td width="50%" valign="top">

**✏ Mes routines** — chaque routine a son nom, ses phrases de lancement et ses parties : météo, agenda, mails, actualités de tes sites préférés, rappels…

![La fenêtre « Mes routines »](docs/captures/Athena4.png)

</td>
</tr>
<tr>
<td width="50%" valign="top">

**⚙ Réglages** — micro et sortie audio, accès aux routines, **ta ville** (recherche par nom, homonymes distingués), **choix du modèle** (`qwen3.5:9b` ou `qwen3.5:4b`, avec téléchargement suivi de celui qui manque), ouverture en plein écran, affichage des compteurs. Le reste se règle dans `config.toml`.

![Le panneau des réglages](docs/captures/Athena2.png)

</td>
<td width="50%" valign="top">

**❓ Aides** — le bouton en bas à droite ouvre une page pas à pas, lisible sans Internet : créer ses clés API (Brave, Tavily, Jooble), ajouter ses mails et son agenda Google, vérifier son installation, demander de l'aide sur GitHub ou Discord.

![La page d'aide](docs/captures/Athena5.png)

</td>
</tr>
</table>

## ✨ Ce qu'Athena sait faire

### 🎙 Parler avec elle

- 🗣 **Deux modes** — écrit (clavier, par défaut) et oral (micro), basculés par le micro-interrupteur. La voix n'est chargée qu'à la première activation du micro.
- 👋 **Réveil par la voix** — dis « Athena », puis ta question. Commandes « stop », « mets-toi en veille », « déconnecte ».
- 🕘 **Historique des discussions** — dans une barre latérale, 3 jours de conservation, discussions épinglables.

### 🔎 Chercher et lire

- 🌐 **Recherche web avec sources** — par l'API de [Brave](https://brave.com/search/api/) en direct, ou ta propre instance [SearXNG](https://docs.searxng.org). Chaque source indique le moteur qui l'a trouvée. En mode `mixte`, Brave, [Tavily](https://tavily.com) et SearXNG sont interrogés ensemble et les sources alternent. Tavily (facultatif, quota gratuit) prend aussi le relais quand Brave est en pause ou en panne.
- 📊 **Quotas sous contrôle** — les encarts « Brave » et « Tavily » affichent la consommation du mois : orange vers 900, rouge quand Athena met ce fournisseur en pause, un peu avant la limite, et continue avec les autres.
- 📄 **Lecture d'une page web** — colle un lien ou clique sur « Lire » sous une source.
- 📚 **Lecture automatique des sources** — après une recherche, « résume tout » ou « lis les 2 premiers articles ».
- 📎 **Documents joints** — PDF, Word, Excel, PowerPoint, OpenDocument, texte. **Glisse le fichier dans la fenêtre**, clique sur le trombone ou colle-le (Ctrl+V), puis « résume le document », « résume la page 3 » ou « quel est le budget ? ». Athena cite la page, et le contenu reste sur ton PC. Les PDF scannés (images) ne sont pas lus.
- 🏛 **Exposés d'après Wikipédia** — « fais-moi un exposé sur Charlemagne », « qui est Marie Curie ? ». Athena rédige **uniquement d'après l'article**, au lieu de répondre de mémoire. « Développe » juste après reprend le même article.
- ℹ️ **Mention « réponse de mémoire, non vérifiée »** sous les réponses faites sans recherche, pour savoir quand se méfier.

### 🗓 Au quotidien

- 🔁 **Routines** — « routine du matin » enchaîne météo, agenda, mails, offres d'emploi et actualités. Crée les tiennes dans **Mes routines** : phrases, ordre des parties, sujets d'actualité limités à tes sites préférés, résumé court, normal ou long.
- ⏰ **Minuteurs, rappels et réveils** — « minuteur de 10 minutes », « rappelle-moi demain à 9 h de… », « réveille-moi à 7 h 30 ». Le menu « Rappels » permet de les modifier ou de les supprimer.
- 🌦 **Météo** — « va-t-il pleuvoir ce week-end ? », puis « et demain ? », « et les 3 prochains jours ? », « et à Bordeaux ? » ([Open-Meteo](https://open-meteo.com)). Carte avec une icône selon le temps. Réponse écrite par le code : pas d'invention.
- 🧮 **Calculs, conversions et devises exacts** — « 17 % de 240 », « 5 miles en km », « 80 dollars en euros », TVA. Faits par le code : un petit modèle calcule mal.
- ✉️ **Mails (lecture seule)** — « résume mes mails » (le résumé n'est jamais lu à voix haute, seul le nombre de non lus l'est), puis un bouton ouvre ta messagerie (Thunderbird, Outlook, eM Client, Mailbird ou ton navigateur).
- 📅 **Agenda Google (lecture seule)** — « j'ai quoi de prévu demain ? »
- 💼 **Offres d'emploi** — « cherche des offres d'emploi de cariste » : vraies annonces avec l'API gratuite Jooble si tu as une clé, sinon par ta recherche web (qui demande elle aussi une clé ou un SearXNG).
- 🤖 **News IA** — les nouveaux modèles qui tiennent sur ta carte graphique, et des articles en français.

> [!NOTE]
> **Sans aucune clé**, Athena sait déjà discuter, à l'écrit comme à l'oral, gérer minuteurs et rappels, donner la météo, calculer, convertir, répondre sur tes documents et faire des exposés d'après Wikipédia. **La recherche web, les actualités et les offres d'emploi** demandent une clé (Tavily est gratuit sans carte bancaire), **les mails** ton mot de passe, **l'agenda** des identifiants Google. Le bouton « Aides » explique tout pas à pas.

> [!TIP]
> **Pourquoi c'est le code qui déclenche les outils, et pas le modèle ?** Un petit modèle local appelle mal les outils. Et un texte piégé dans un mail ou une page web ne peut pas lui donner d'ordres.

## 🧠 Comment ça marche

```mermaid
flowchart LR
    A["🎙 Micro"] --> B["Vosk<br/>« Athena »"]
    B --> C["Silero VAD<br/>fin de phrase"]
    C --> D["whisper.cpp<br/>voix → texte"]
    K["⌨️ Clavier"] --> E
    D --> E{"Outil du code ?"}
    E -- "météo, rappels, mails…" --> F["🧰 Outils"]
    E -- "sinon" --> G["🧠 Qwen 3.5<br/>via Ollama"]
    F --> H["💬 Écran"]
    G --> H
    G --> I["🔊 Kokoro<br/>texte → voix"]
```

| Rôle | Composant |
|---|---|
| 🧠 Modèle de langage | [Ollama](https://ollama.com) (`qwen3.5:9b` par défaut) |
| 📝 Transcription de la voix | [whisper.cpp](https://github.com/ggml-org/whisper.cpp) (`whisper-server`, sur le processeur) |
| 👋 Mot de réveil | [Vosk](https://alphacephei.com/vosk/) (modèle français léger) |
| ✋ Détection de fin de phrase | [Silero VAD](https://github.com/snakers4/silero-vad) |
| 🔊 Synthèse vocale | [Kokoro-ONNX](https://github.com/thewh1teagle/kokoro-onnx) (voix française `ff_siwis`) |
| 🪟 Interface | [PySide6](https://doc.qt.io/qtforpython-6/) (Qt) |

## 💻 Matériel et système

| | Conseillé | Minimum |
|---|---|---|
| **Système** | Windows 11 | Windows 10 |
| **Carte graphique** | 8 Go de mémoire → `qwen3.5:9b` (~6,4 Go) | moins de 8 Go → `qwen3.5:4b` (~3,6 Go), ou processeur seul (~15 s par réponse courte) |
| **Python** | 3.12 (installé par l'installateur) | |

- **Windows uniquement** : registre Windows, lanceurs `.bat`, démarrage d'Ollama.
- Testé sur Ryzen 7 5700X, 32 Go de RAM, AMD Radeon RX 6650 XT 8 Go, et sur une RX 580 8 Go avec `qwen3.5:4b`.
- Sur une carte de 8 Go, la mémoire graphique est la ressource critique : Whisper tourne donc volontairement sur le processeur, pour la laisser au modèle.
- `qwen3.5:4b` est plus rapide, mais il se trompe plus souvent, surtout en résumant les mails.
- Pour changer de modèle : **⚙ Réglages > Changer de modèle**. Athena télécharge celui qui manque (barre de progression), puis passe de l'un à l'autre en quelques secondes, sans perdre ta discussion. Pratique pour passer au `qwen3.5:4b` pendant un jeu ou un enregistrement, qui prennent eux aussi de la mémoire graphique.

> [!WARNING]
> **Les jeux et les logiciels d'enregistrement** (OBS, par exemple) utilisent aussi la mémoire graphique. S'ils sont ouverts en même temps, Athena peut répondre plus lentement.

## 🚀 Installation

**1.** Télécharge Athena : bouton **Code › Download ZIP**, puis clic droit sur le ZIP et « Extraire tout ». Prévois une dizaine de Go.

**2.** Double-clique sur **`Installer.bat`**. Il installe ce qui manque (Python 3.12, Ollama, Visual C++), télécharge les modèles, te laisse choisir le modèle de langage, puis pose quelques questions : recherche web, micro et sortie audio, messagerie.

**3.** Lance Athena avec le raccourci **« Athena »** du Bureau.

C'est tout. Pour changer d'avis plus tard : **`Configurer.bat`**. Pour tout retirer : **`Desinstaller.bat`**.

> [!TIP]
> Pour créer tes clés API (recherche web, offres d'emploi) et ajouter tes mots de passe de mails ou ton agenda pas à pas, clique sur le bouton **« Aides »** en bas à droite de la fenêtre d'Athena (la page `app/assets/aide.html`, lisible sans Internet).

> [!TIP]
> **Quelque chose ne marche pas ?** Double-clique sur **`Diagnostic.bat`**. Il vérifie l'installation (carte graphique, modèles, Ollama, micro, configuration…), dit quoi faire pour chaque problème et prépare un rapport, `diagnostic.txt`, à coller dans un signalement. Il ne change rien sur ton PC, et le rapport ne contient ni clé, ni mot de passe, ni adresse.

<details>
<summary><b>📁 Ce que contient le dossier</b></summary>

```
Athena/               ← ce dépôt (nom libre)
├─ Installer.bat      ← installe tout
├─ Configurer.bat     ← règle la recherche web, l'audio et la messagerie
├─ Athena.bat         ← lance Athena
├─ Diagnostic.bat     ← vérifie l'installation et prépare un rapport
├─ Desinstaller.bat   ← désinstalle tout
├─ app/               ← le code et tes réglages (config.toml)
│
│  Dossiers créés par l'installateur :
├─ venv/              ← environnement Python
├─ whisper/           ← ggml-small-q5_1.bin (modèle Whisper)
├─ whisper-cpu/       ← build processeur de whisper.cpp, avec whisper-server.exe
├─ kokoro/            ← kokoro-v1.0.onnx et voices-v1.0.bin
├─ vosk/              ← vosk-model-small-fr-0.22/
└─ silero/            ← silero_vad.onnx
```

</details>

<details>
<summary><b>📋 Le détail de l'installation automatique</b></summary>

**1. Télécharge Athena** : bouton « Code › Download ZIP » de GitHub, puis clic droit sur le ZIP et « Extraire tout » (ou `git clone`). Mets le dossier où tu veux, par exemple `D:\Athena` ; prévois une dizaine de Go en comptant le modèle d'Ollama, qui se range dans ton dossier utilisateur.

**2. Double-clique sur `Installer.bat`.** Il installe d'abord, avec `winget` (l'installateur de programmes de Windows), ce qui manque sur ton PC ; accepte si Windows demande une autorisation :
- **Python 3.12** (précisément cette version ; une autre, déjà installée, ne gêne pas) ;
- **Ollama** (plus de 1 Go), réglé pour ne pas s'ouvrir avec Windows : Athena le lance elle-même. Si tu l'avais déjà, l'installateur te demande avant d'y toucher ;
- les **composants Visual C++** de Microsoft, dont Whisper et la voix ont besoin.

Puis, dans le dossier d'Athena :
- Whisper : les programmes (version processeur) et le modèle `small` (~190 Mo) ;
- Kokoro (~340 Mo), Vosk (~40 Mo) et Silero VAD (~2 Mo) ;
- l'environnement Python `venv/` et les dépendances de `requirements.txt` ;
- `app/config.toml`, copié depuis `app/config.exemple.toml` ;
- le modèle de langage, que tu choisis au début : `qwen3.5:9b` (~6,6 Go), conseillé si ta carte graphique a 8 Go de mémoire ou plus, ou `qwen3.5:4b` (~3,3 Go), plus rapide mais moins fiable, conseillé en dessous, ou **les deux** (~9,9 Go) pour passer de l'un à l'autre dans les réglages d'Athena.

Il crée aussi un raccourci « Athena » sur le Bureau et dans le menu Démarrer.

Compte 8 à 9 Go de téléchargement en tout si rien n'est déjà installé : de quelques minutes à une heure, selon ta connexion. Le script peut être **relancé sans risque** : ce qui est déjà installé est sauté, et un `config.toml` existant n'est jamais écrasé. Si le réseau coupe, relance-le. À la fin, un bilan indique ce qui est en place ou manquant, puis la configuration s'ouvre dans la même fenêtre (les mêmes questions que `Configurer.bat`) :

- **Recherche web** : as-tu un serveur SearXNG ? Si oui, il demande l'adresse, l'utilisateur et le mot de passe, et fait un essai. Sinon, Athena utilise seulement Brave et Tavily, dont il demande les clés (Entrée pour passer).
- **Audio** : quel micro et quelle sortie utiliser, avec un essai de chacun.
- **Messagerie** : ce qu'ouvre le bouton affiché après un résumé de mails (un logiciel trouvé sur le PC, un autre logiciel, ta boîte dans le navigateur, ou rien).

Le mot de passe et les clés sont masqués à la saisie et enregistrés dans les variables d'environnement Windows, jamais dans un fichier. **Pour changer d'avis plus tard : double-clic sur `Configurer.bat`.**

</details>

<details>
<summary><b>⚙ Options de l'installateur</b></summary>

Options, à écrire après le nom du script dans un terminal (par exemple `.\Installer.bat -SansOllama`) :

| Option | Effet |
|---|---|
| `-SansOllama` | n'installe pas Ollama et ne télécharge pas le modèle de langage |
| `-SansPython` | n'installe pas Python, ne crée pas le `venv` et n'installe pas les dépendances |
| `-SansQuestions` | ne pose pas les questions (recherche web, audio) |
| `-SansRaccourcis` | ne crée pas les raccourcis du Bureau et du menu Démarrer |
| `-Forcer` | retélécharge tout, même ce qui est déjà présent (sauf `config.toml`) |
| `-ModeleOllama "nom:taille"` | impose un modèle Ollama, sans regarder la carte graphique |
| `-VersionWhisper "v1.9.2"` | autre version de whisper.cpp |

Les versions des composants sont **volontairement figées** sur celles qui ont été testées : whisper.cpp **v1.9.2** (les versions 1.9.3 et suivantes ne publient plus de binaires Windows) et Silero VAD **v6.2.3**. Le détail est dans `app/installer.ps1`.

> **Tu avais installé une version plus ancienne**, où les `.bat` étaient mélangés au code ? Déplace tes fichiers personnels (`config.toml`, `prefs.json`, `history.json`, `reminders.json`, `routines.json`, `agenda_token.json`…) dans `app/`, et les dossiers `venv`, `whisper`, `whisper-cpu`, `kokoro`, `vosk` et `silero` à côté de `app/`. Sinon, l'installateur les retélécharge.

</details>

<details>
<summary><b>🛠 Installation à la main</b></summary>

**1. Télécharge Athena** et crée les dossiers indiqués plus haut, à côté de `app/`.

**2. Récupère les modèles :**

- **Programmes** : `winget install Python.Python.3.12` et `winget install Microsoft.VCRedist.2015+.x64`.
- **Ollama** : installe-le depuis [ollama.com](https://ollama.com), puis `ollama pull qwen3.5:9b` (ou `qwen3.5:4b` avec moins de 8 Go de mémoire graphique, à indiquer aussi dans `config.toml`).
- **Whisper** : binaires Windows `whisper-bin-x64.zip` de la version [v1.9.2](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.2) de whisper.cpp (les versions 1.9.3 et suivantes n'en fournissent plus), à dézipper de façon que `whisper-server.exe` se trouve directement dans `whisper-cpu/` (le zip contient un dossier `Release` : copie son contenu, pas le dossier lui-même) ; modèle `ggml-small-q5_1.bin` sur [Hugging Face](https://huggingface.co/ggerganov/whisper.cpp), à mettre dans `whisper/`.
- **Kokoro** : `kokoro-v1.0.onnx` et `voices-v1.0.bin` dans les versions du dépôt [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx).
- **Vosk** : `vosk-model-small-fr-0.22` sur la [page des modèles Vosk](https://alphacephei.com/vosk/models).
- **Silero VAD** : `silero_vad.onnx` de la version [v6.2.3](https://github.com/snakers4/silero-vad/tree/v6.2.3/src/silero_vad/data) du dépôt silero-vad (la branche principale contient un modèle plus récent, non testé).

**3. Python.** Dans PowerShell, depuis le dossier racine :

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r app\requirements.txt
```

</details>

<details>
<summary><b>🔧 Configuration et lancement</b></summary>

### Configuration

Si tu as utilisé l'installateur, `app/config.toml` existe déjà. Sinon, copie le modèle :

```powershell
cd app
copy config.exemple.toml config.toml
```

Ouvre `config.toml` : le fichier est commenté ligne par ligne. Tout réglage absent garde sa valeur par défaut, et une erreur de saisie n'empêche jamais Athena de démarrer (un message `[Config]` s'affiche).

À régler en priorité :
- ta recherche web : le plus simple est `Configurer.bat`. À la main : une clé Brave dans la variable `ATHENA_BRAVE_KEY` (voir « Secrets »), ou `[recherche] url` et `utilisateur` si tu as un SearXNG ; tant qu'aucun fournisseur n'est configuré (ni une clé Tavily), la recherche web est désactivée et Athena le dit. Le réglage `[recherche] fournisseur` (`auto` par défaut) force un choix : `mixte` (tous à la fois), `brave`, `searxng` ou `tavily` ;
- ta ville et tes coordonnées : plus simple dans **⚙ Réglages > Changer de ville** ; à la main : `[emploi]` et `[routine]` (Paris par défaut) ;
- ton prénom pour la salutation vocale : `[ecoute] prenom` (facultatif) ;
- le nom de ton micro dans les profils `[profils.N]`, pour ajuster le volume (facultatif).

Les chemins des modèles et d'Ollama ont des valeurs par défaut : ne les change que si tes dossiers sont ailleurs.

### Lancer

- **Normalement** : le raccourci « Athena » du Bureau ou du menu Démarrer, ou un double-clic sur `Athena.bat`. Les messages vont dans le fichier `athena.log`, à côté de `Installer.bat`.
- **Avec la console** (pour voir les messages en direct) : double-clic sur `app/Athena-console.bat`.
- **Raccourci perdu ?** Relance `Installer.bat` : il le recrée, sans retélécharger ce qui est déjà là. L'icône est dans `app/assets/athena-qt.ico`.

Si Ollama ne tourne pas, Athena lance son serveur toute seule (`ollama serve`, sans fenêtre). À la fermeture, elle décharge le modèle de la mémoire vidéo ; le serveur, très léger, reste en attente jusqu'à l'arrêt du PC. L'application Ollama (sa fenêtre et son icône près de l'horloge) n'est pas nécessaire. Pour qu'elle s'ouvre à nouveau avec Windows : Gestionnaire des tâches › Applications de démarrage.

</details>

<details>
<summary><b>🗑 Désinstaller</b></summary>

Ferme Athena, puis double-clique sur `Desinstaller.bat`. Il supprime le code, les modèles, l'environnement Python et les raccourcis. Il demande ensuite s'il doit supprimer aussi :
- tes réglages, discussions et rappels ;
- tes clés et mots de passe enregistrés dans Windows ;
- Ollama et les modèles de langage d'Athena ;
- Python 3.12.

Sans réponse de ta part, tout cela est gardé. La liste complète s'affiche avant, et rien n'est supprimé tant que tu n'as pas tapé `SUPPRIMER`. Pour voir la liste sans rien supprimer : `.\Desinstaller.bat -Simulation`. Les autres fichiers rangés dans le même dossier restent en place, et si le code vient d'un `git clone`, il est gardé aussi.

</details>

## 🔐 Secrets

**Aucun mot de passe n'est écrit dans un fichier.** Ils se déclarent comme variables d'environnement Windows, une seule fois :

```powershell
setx ATHENA_SEARX_PASSWORD "ton-mot-de-passe"
```

puis ferme et rouvre ton terminal. `Configurer.bat` enregistre lui-même celles de la recherche web. Variables utilisées :

| Variable | Pour quoi |
|---|---|
| `ATHENA_BRAVE_KEY` | recherche web : ta clé de **recherche** Brave, pour l'appeler en direct sans SearXNG (≠ clé d'administration) |
| `ATHENA_SEARX_PASSWORD` (et `ATHENA_SEARX_USER`, ou `[recherche] utilisateur`) | recherche web, seulement si tu utilises ton propre SearXNG (authentification basique) |
| `ATHENA_MAIL_1_PASSWORD`, `ATHENA_MAIL_2_PASSWORD`… | une variable par boîte mail déclarée dans `config.toml` |
| `ATHENA_GOOGLE_CLIENT_ID`, `ATHENA_GOOGLE_CLIENT_SECRET` | agenda Google (puis `app/Connecter-agenda.bat`, une seule fois) |
| `ATHENA_JOOBLE_KEY` | offres d'emploi par l'API Jooble, clé gratuite à demander sur fr.jooble.org/api/about (facultatif) |
| `ATHENA_BRAVE_ADMIN_KEY` | compteur officiel Brave : clé d'administration avec le seul droit `usage:read` (facultatif) |
| `ATHENA_TAVILY_KEY` | recherche de secours Tavily (facultatif) |

**Clé de recherche Brave :** dans le tableau de bord de l'API Brave Search, crée une clé dans « API keys » (l'abonnement « Search » inclut des crédits gratuits chaque mois, environ 1 000 requêtes : vérifie les conditions actuelles sur le site de Brave). Ne la confonds pas avec la clé d'administration (« Admin keys »), qui ne sait que lire l'usage.

Gmail demande un « mot de passe d'application » ; Proton passe par Proton Mail Bridge. Les détails sont dans `config.exemple.toml`.

<details>
<summary><b>📅 Connecter l'agenda Google (facultatif)</b></summary>

Athena lit tes agendas avec le seul droit `calendar.readonly`. Il faut ta propre application Google :

1. Dans la [console Google Cloud](https://console.cloud.google.com), crée un projet et active l'API **Google Calendar**.
2. Crée un identifiant OAuth de type **application de bureau** et note son identifiant client et son secret.
3. Définis `ATHENA_GOOGLE_CLIENT_ID` et `ATHENA_GOOGLE_CLIENT_SECRET` (commande `setx`, voir plus haut), puis rouvre ton terminal.
4. Lance `app/Connecter-agenda.bat` une seule fois : ton navigateur s'ouvre, tu acceptes l'accès en lecture.
5. Pour que l'autorisation n'expire pas au bout de 7 jours, passe l'application de « Test » à « En production » dans l'écran de consentement OAuth.

L'autorisation est gardée dans `agenda_token.json`, un fichier **secret** que Git ignore.

</details>

## 🛡 Confidentialité

- Le modèle, la voix et la transcription tournent sur ton PC.
- **Mails et agenda** : accès en lecture seule (Athena ne peut ni envoyer, ni supprimer, ni marquer « lu »). Leur contenu n'est jamais écrit dans les logs et, par défaut, pas non plus dans l'historique des discussions. Le réglage `[historique] garder_prive = true` les y enregistre en entier (en texte clair, 3 jours) pour rouvrir une discussion avec la même mise en page ; passer à `false` efface ce qui avait été gardé. Dans tous les cas, ils ne sont jamais redonnés au modèle. L'agenda est fabriqué par le code sans passer par le modèle.
- **Documents joints** : leur contenu ne va qu'au modèle local, jamais à un service sur Internet. Le nom du fichier et son contenu ne sont pas écrits dans les logs.
- **Sorties vers Internet** : l'API Brave (tes recherches en direct, et le compteur officiel), ton instance SearXNG si tu en as une, Tavily si tu l'actives, Open-Meteo (seuls les coordonnées de la météo et le nom de ville que tu cherches sont envoyés), les taux de change de la Banque centrale européenne (Frankfurter), le serveur IMAP de tes boîtes, Google Calendar si tu l'actives, et les listes publiques de modèles et d'articles pour « News IA ».
- **Le journal `athena.log`** (à côté de `Installer.bat`) reste sur ton PC. Il contient les phrases dictées, les réponses lues à voix haute (sauf mails et agenda), tes recherches et l'adresse des pages lues.
- Les fichiers personnels (`config.toml`, `history.json`, `prefs.json`, `agenda_token.json`, `athena.log`) sont ignorés par Git. Ne les publie jamais.

## ⚠️ Limites connues

- **La recherche web demande un fournisseur** : une clé Brave (`ATHENA_BRAVE_KEY`), ou ta propre instance SearXNG (format JSON activé, authentification basique), ou une clé Tavily. Sans aucun des trois, Athena répond sans chercher. Avec Brave en direct, tes questions partent chez Brave (et chez Tavily si le secours s'en mêle) ; tu n'as ni Bing ni Google, seulement Brave, avec Tavily en secours. Ne laisse jamais ton SearXNG ouvert à tous sans mot de passe : n'importe qui pourrait brûler ton quota Brave.
- Un modèle de 9 milliards de paramètres reste faillible : il peut se tromper ou inventer. Une consigne d'honnêteté, les sources affichées, les exposés rédigés d'après Wikipédia et la mention « réponse de mémoire, non vérifiée » limitent le problème sans le supprimer.
- Le mot « stop » n'est pas entendu pendant qu'Athena parle dans des haut-parleurs (sa propre voix le couvre) ; il l'est entre deux phrases, et le bouton Stop marche toujours.
- Offres d'emploi : Jooble permet 100 recherches par jour avec une clé gratuite, qui doit venir du site français (fr.jooble.org). Au-delà, ou sans clé, Athena cherche les offres par ta recherche web, si tu en as une : ce sont alors des liens vers des sites d'emploi, pas toujours des annonces précises. L'API France Travail n'est plus ouverte aux particuliers.
- Whisper `small` se trompe parfois sur les noms propres et sur certains mots (« rappel » devient « appel ») ; l'option `amorce` de la configuration aide à l'orienter, et le code rattrape les erreurs les plus courantes pour les minuteurs et les rappels.
- Documents : les PDF scannés ne sont pas lus (pas de reconnaissance de texte) ; les images, graphiques, commentaires et formules Excel sont ignorés. Un résumé de gros document peut durer plusieurs minutes (le bouton Stop l'interrompt).

## 🤝 Tester et donner son avis

Athena a besoin d'être essayée sur d'autres PC que le mien. Ton retour m'intéresse, **même en deux lignes et même si rien n'a marché** : onglet **Issues**, puis **New issue**. Deux formulaires courts t'y attendent, l'un pour un problème, l'autre pour un avis. Pas besoin d'être développeur. Pour un problème, joins le rapport de **`Diagnostic.bat`** : il donne d'un coup ta carte graphique, ton installation et les dernières erreurs.

Pour discuter, poser une petite question ou demander un coup de main en direct, rejoins aussi le **[Discord d'Athena](https://discord.gg/mXRNDkwxaV)**. Les messages y sont lus par tous les membres : n'y colle jamais de clé, de mot de passe ni `athena.log` en entier.

> [!CAUTION]
> Cet onglet est public. Si tu joins un morceau de `athena.log`, relis-le avant (le rapport de `Diagnostic.bat`, lui, n'en garde que les lignes d'erreur, nettoyées) : il contient les phrases que tu as dictées, des réponses, tes recherches et l'adresse des pages lues.

<details>
<summary><b>🗂 Structure du code</b></summary>

À la racine se trouvent les cinq fichiers à double-cliquer (`Installer.bat`, `Configurer.bat`, `Athena.bat`, `Diagnostic.bat`, `Desinstaller.bat`). Tout le reste est dans `app/` :

| Fichier | Rôle |
|---|---|
| `ui_qt.py`, `qtkit.py` | interface PySide6 (fenêtre, widgets maison) |
| `engine.py` | moteur : écoute, transcription, modèle, voix, outils |
| `config.py` | réglages : valeurs par défaut et lecture de `config.toml` |
| `audio.py` | micros et sorties, mot de réveil (Vosk), voix (Kokoro), transcription (Whisper), détection de la parole (Silero), carillons |
| `recherche.py` | recherche web : Brave, Tavily, SearXNG, mode mixte, compteurs et quotas, nettoyage des résultats |
| `pages.py` | lecture d'une page web (garde-fous : adresses publiques seulement, taille et durée limitées) et articles Wikipédia des exposés |
| `emploi.py` | offres d'emploi : reconnaître la demande (métier, contrat, ville), Jooble ou recherche web, cartes « OFFRES » |
| `jooble.py` | offres d'emploi par l'API Jooble |
| `mails.py` | mails non lus en lecture seule (IMAP), capsules, bouton « Ouvrir ma messagerie » |
| `agenda.py`, `connecter_agenda.py` | Google Agenda (OAuth, lecture seule) |
| `veille.py` | « News IA » |
| `history.py` | historique des discussions |
| `reminders.py` | minuteurs, rappels et réveils |
| `documents.py` | lecture des documents joints (PDF, Word, Excel, PowerPoint, OpenDocument, texte) |
| `tavily.py` | recherche de secours Tavily |
| `usage.py` | compteur mensuel des recherches Brave |
| `meteo.py` | météo à la demande (Open-Meteo) |
| `calcul.py` | calculs, conversions d'unités et de devises |
| `logs.py` | horodatage de la console |
| `installer.ps1` | installateur : modèles, programmes, environnement Python, modèle Ollama |
| `desinstaller.ps1` | désinstallateur |
| `diagnostic.py` | vérification de l'installation et rapport (`Diagnostic.bat`) |
| `tests/` | tests automatiques, pour les développeurs : `app\Tester.bat` les lance (installe `pytest` au besoin, données inventées, ni réseau ni fichiers personnels) |
| `configurer.py` | questions de configuration : recherche web, micro, sortie audio et messagerie |
| `Athena.pyw`, `Athena-console.bat` | lanceurs sans et avec console |
| `assets/` | icônes de la fenêtre, police d'icônes et page « Aides » (`aide.html`) |

</details>

## 📄 Licence

[MIT](LICENSE).
