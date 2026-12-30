<div align="center">

<img src="docs/logo.png" alt="Logo d'Athena" width="128">

# Athena — assistant local, vocal et écrit

**Ton assistant vocal en français, qui tourne sur ton PC.**
Tu parles ou tu écris, Athena réfléchit sur ta carte graphique et te répond à l'écran et à voix haute.

![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6)
![Linux](https://img.shields.io/badge/Linux-version%20d%27essai-FCC624)
![Python](https://img.shields.io/badge/Python-3.12-3776AB)
![Modèle](https://img.shields.io/badge/mod%C3%A8le-Qwen%203.5%20via%20Ollama-F55A0D)
![Local](https://img.shields.io/badge/IA-100%20%25%20locale-2ea44f)
![Version](https://img.shields.io/badge/version-0.14.0%20b%C3%AAta-F55A0D)
![Licence](https://img.shields.io/badge/licence-GPL--3.0-blue)

[Aperçu](#-aperçu) · [Fonctions](#-ce-quathena-sait-faire) · [Installation](#-installation) · [Linux](#-linux-version-dessai) · [Mises à jour](#-mises-à-jour) · [Confidentialité](#-confidentialité) · [Donner ton avis](#-tester-et-donner-son-avis)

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

**⚙ Réglages** — une fenêtre à onglets (Audio, Lieu, Modèle, **Clés et services**, Routines, Affichage, À propos) : **tes clés d'API (Tavily, Brave, Jooble), tes boîtes mail, ton agenda Google et ton SearXNG**, chacun essayé avant d'être enregistré, chiffrés sur ton PC et utilisables tout de suite, sans relancer Athena ; micro et sortie audio (**test de la sortie, test du micro avec une barre de niveau, curseur de volume du micro**, et « s’enregistrer et s’écouter » : 4 secondes gardées en mémoire puis oubliées), liste des routines à lancer ou modifier, **ta ville** (recherche par nom, homonymes distingués), **choix du modèle** (`qwen3.5:9b` ou `qwen3.5:4b`, avec téléchargement suivi de celui qui manque), affichage des compteurs, et **les mises à jour** (onglet « À propos »). Le reste se règle dans `config.toml`.

![La fenêtre des réglages, onglet « Clés et services »](docs/captures/Athena2.png)

</td>
<td width="50%" valign="top">

**❓ Aides** — le bouton en bas à droite ouvre une page pas à pas, lisible sans Internet : créer ses clés API (Tavily, Jooble, Brave), ajouter ses mails et son agenda Google, vérifier son installation, demander de l'aide sur GitHub ou Discord.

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

- 🌐 **Recherche web avec sources** — avec une simple clé [Tavily](https://tavily.com) : gratuite, **sans carte bancaire**, 1 000 recherches par mois, créée en deux minutes. Chaque source indique le moteur qui l'a trouvée. Si tu veux plus : l'API de [Brave](https://brave.com/search/api/) (carte bancaire demandée, même pour la partie gratuite) ou ta propre instance [SearXNG](https://docs.searxng.org) ; en mode `mixte`, tous ceux que tu as sont interrogés ensemble, les sources alternent et chacun prend le relais quand un autre est en pause ou en panne.
- 📊 **Quotas sous contrôle** — les encarts « Tavily » et « Brave » affichent la consommation du mois : orange vers 900, rouge quand Athena met ce fournisseur en pause, un peu avant la limite, et continue avec les autres.
- 📄 **Lecture d'une page web** — colle un lien ou clique sur « Lire » sous une source.
- 📚 **Lecture automatique des sources** — après une recherche, « résume tout » ou « lis les 2 premiers articles ».
- 📎 **Documents joints** — PDF, Word, Excel, PowerPoint, OpenDocument, texte. **Glisse le fichier dans la fenêtre**, clique sur le trombone ou colle-le (Ctrl+V), puis « résume le document », « résume la page 3 » ou « quel est le budget ? ». Athena cite la page, et le contenu reste sur ton PC. Les PDF scannés (images) ne sont pas lus.
- 🏛 **Exposés d'après Wikipédia** — « fais-moi un exposé sur Charlemagne », « qui est Marie Curie ? ». Athena rédige **uniquement d'après l'article**, au lieu de répondre de mémoire. « Développe » juste après reprend le même article.
- ℹ️ **Mention « réponse de mémoire, non vérifiée »** sous les réponses faites sans recherche, pour savoir quand se méfier.

### 🗓 Au quotidien

- 🔁 **Routines** — une phrase enchaîne météo, agenda, mails, rappels, offres d'emploi, actualités ou News IA. Une routine d'exemple, « routine du matin » (météo, actualité politique en France, actualité dans le monde), est fournie : modifie-la, supprime-la ou crée les tiennes dans **Mes routines** (phrases, ordre des parties, sujets d'actualité limités à tes sites préférés, résumé court, normal ou long).
- ⏰ **Minuteurs, rappels et réveils** — « minuteur de 10 minutes », « rappelle-moi demain à 9 h de… », « réveille-moi à 7 h 30 ». Le menu « Rappels » permet de les modifier ou de les supprimer.
- 🌦 **Météo** — « va-t-il pleuvoir ce week-end ? », puis « et demain ? », « et les 3 prochains jours ? », « et à Bordeaux ? » ([Open-Meteo](https://open-meteo.com)). Carte avec une icône selon le temps. Réponse écrite par le code : pas d'invention.
- 🧮 **Calculs, conversions et devises exacts** — « 17 % de 240 », « 5 miles en km », « 80 dollars en euros », TVA. Faits par le code : un petit modèle calcule mal.
- ✉️ **Mails (lecture seule)** — « résume mes mails » (le résumé n'est jamais lu à voix haute, seul le nombre de non lus l'est), puis un bouton ouvre ta messagerie (Thunderbird, Outlook, eM Client, Mailbird ou ton navigateur).
- 📅 **Agenda Google (lecture seule)** — « j'ai quoi de prévu demain ? »
- 💼 **Offres d'emploi** — « cherche des offres d'emploi de cariste » : vraies annonces avec l'API gratuite Jooble si tu as une clé, sinon par ta recherche web (qui demande elle aussi une clé ou un SearXNG).
- 🤖 **News IA** — les nouveaux modèles qui tiennent sur ta carte graphique, et des articles en français.

> [!NOTE]
> **Sans aucune clé**, Athena sait déjà discuter, à l'écrit comme à l'oral, gérer minuteurs et rappels, donner la météo, calculer, convertir, répondre sur tes documents et faire des exposés d'après Wikipédia. **La recherche web, les actualités et les offres d'emploi** demandent une clé : **prends Tavily**, gratuite et sans carte bancaire (le bouton « Aides » et l'accueil d'Athena te guident), **les mails** ton mot de passe, **l'agenda** des identifiants Google. Le bouton « Aides » explique tout pas à pas.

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
| **Système** | Windows 11 | Windows 10, ou Linux en [version d'essai](#-linux-version-dessai) |
| **Carte graphique** | 8 Go de mémoire → `qwen3.5:9b` (~6,4 Go) | moins de 8 Go → `qwen3.5:4b` (~3,6 Go), ou processeur seul (~15 s par réponse courte) |
| **Python** | 3.12 (installé par l'installateur) | sous Linux : celui du système, 3.11 ou plus récent |

- Testé sous Windows sur Ryzen 7 5700X, 32 Go de RAM, AMD Radeon RX 6650 XT 8 Go, et sur une RX 580 8 Go avec `qwen3.5:4b`. Sous Linux, voir la [partie dédiée](#-linux-version-dessai).
- Sur une carte de 8 Go, la mémoire graphique est la ressource critique : Whisper tourne donc volontairement sur le processeur, pour la laisser au modèle.
- `qwen3.5:4b` est plus rapide, mais il se trompe plus souvent, surtout en résumant les mails.
- Pour changer de modèle : **⚙ Réglages > onglet Modèle**. Athena télécharge celui qui manque (barre de progression), puis passe de l'un à l'autre en quelques secondes, sans perdre ta discussion. Pratique pour passer au `qwen3.5:4b` pendant un jeu ou un enregistrement, qui prennent eux aussi de la mémoire graphique.

> [!WARNING]
> **Les jeux et les logiciels d'enregistrement** (OBS, par exemple) utilisent aussi la mémoire graphique. S'ils sont ouverts en même temps, Athena peut répondre plus lentement.

## 🚀 Installation

**1.** Télécharge **`Athena-Setup-<version>.exe`** sur la page des [versions](https://github.com/intoxzone/athena-assistant-vocal/releases) (la plus récente est en haut, dans « Assets »). Prévois une dizaine de Go d'espace libre.

**2.** Double-clique dessus. Windows affiche peut-être « Windows a protégé votre ordinateur » : clique sur **Informations complémentaires**, puis **Exécuter quand même** (l'installateur n'a pas de signature payante, d'où cet avertissement). Choisis le dossier (`C:\Athena` par défaut, aucun droit d'administrateur n'est demandé) et le modèle de langage, puis laisse faire : il installe ce qui manque (Python 3.12, Ollama, Visual C++) et télécharge les modèles, de quelques minutes à une heure selon ta connexion.

**3.** À la fin, laisse cochée la case **« Lancer Athena »**. Ensuite, le raccourci **« Athena »** est dans le menu Démarrer (et sur le Bureau si tu as coché la case).

C'est tout. Au premier lancement, un **accueil en 4 écrans** te fait choisir ta ville, ton micro et ta sortie, et coller une clé de recherche web : crée une clé **Tavily** sur [app.tavily.com](https://app.tavily.com) (gratuit, sans carte bancaire, deux minutes), c'est la plus simple. Ensuite, tout se change dans **⚙ Réglages** (onglet « Clés et services » pour les clés, les mails et l'agenda). Pour tout retirer : **Paramètres de Windows › Applications › Athena › Désinstaller**.

> [!NOTE]
> **Autre méthode : le ZIP.** Bouton **Code › Download ZIP**, clic droit sur le ZIP et « Extraire tout », puis double-clic sur **`Installer.bat`** (une fenêtre noire, qui pose ensuite quelques questions : recherche web, micro et sortie audio, messagerie). Le détail est plus bas. Les deux méthodes installent la même chose.

> [!TIP]
> Pour créer tes clés API (recherche web, offres d'emploi) et ajouter tes mots de passe de mails ou ton agenda pas à pas, clique sur le bouton **« Aides »** en bas à droite de la fenêtre d'Athena (la page `app/assets/aide.html`, lisible sans Internet).

> [!TIP]
> **L'installation s'est mal passée ?** Tout ce qu'a fait l'installateur est noté dans **`installation.log`**, dans le dossier d'Athena. Tu peux relancer l'installateur sans risque : ce qui est déjà en place est sauté, et tes réglages ne sont jamais écrasés.

> [!TIP]
> **Quelque chose ne marche pas ?** Double-clique sur **`Diagnostic.bat`**. Il vérifie l'installation (carte graphique, modèles, Ollama, micro, configuration…), dit quoi faire pour chaque problème et prépare un rapport, `diagnostic.txt`, à coller dans un signalement. Il ne change rien sur ton PC, et le rapport ne contient ni clé, ni mot de passe, ni adresse.

<details>
<summary><b>📁 Ce que contient le dossier</b></summary>

Avec l'installateur `.exe`, le dossier (`C:\Athena` par défaut) contient la même chose, sans `Installer.bat`, `Configurer.bat` ni `Desinstaller.bat`, mais avec `unins000.exe` (le désinstallateur que lance Windows) et `installation.log`.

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
<summary><b>📋 Le détail de l'installation par le ZIP (Installer.bat)</b></summary>

L'installateur `.exe` fait les mêmes étapes, sans fenêtre noire et sans les questions de la fin (l'accueil d'Athena les remplace).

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

- **Recherche web** : as-tu un serveur SearXNG ? Si oui, il demande l'adresse, l'utilisateur et le mot de passe, et fait un essai. Sinon, Athena utilise Tavily et, si tu en as une, Brave : il demande leurs clés (Entrée pour passer).
- **Audio** : quel micro et quelle sortie utiliser, avec un essai de chacun.
- **Messagerie** : ce qu'ouvre le bouton affiché après un résumé de mails (un logiciel trouvé sur le PC, un autre logiciel, ta boîte dans le navigateur, ou rien).

Le mot de passe et les clés sont masqués à la saisie et enregistrés dans les variables d'environnement Windows, jamais dans un fichier. **Pour changer d'avis plus tard : ⚙ Réglages dans Athena** (ou `Configurer.bat`).

</details>

<details>
<summary><b>⚙ Options de l'installateur du ZIP</b></summary>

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

> **Tu avais installé une version plus ancienne**, où les `.bat` étaient mélangés au code ? Déplace tes fichiers personnels (`config.toml`, `athena.db` ou les anciens `prefs.json`, `history.json`, `reminders.json`, `routines.json`, et `agenda_token.json`…) dans `app/`, et les dossiers `venv`, `whisper`, `whisper-cpu`, `kokoro`, `vosk` et `silero` à côté de `app/`. Sinon, l'installateur les retélécharge.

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
- ta recherche web : le plus simple est une clé Tavily, collée dans ⚙ Réglages > Clés et services. À la main : la variable `ATHENA_TAVILY_KEY` (ou `ATHENA_BRAVE_KEY` pour Brave, voir « Secrets »), ou `[recherche] url` et `utilisateur` si tu as un SearXNG ; tant qu'aucun fournisseur n'est configuré, la recherche web est désactivée et Athena le dit. Le réglage `[recherche] fournisseur` (`auto` par défaut) force un choix : `mixte` (tous à la fois), `brave`, `searxng` ou `tavily` ;
- ta ville et tes coordonnées : plus simple dans **⚙ Réglages > onglet Lieu** ; à la main : `[emploi]` et `[routine]` (Paris par défaut) ;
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

**Installée avec l'`.exe`** : ferme Athena, puis **Paramètres de Windows › Applications › Applications installées › Athena › Désinstaller**. Une fenêtre te demande ce qu'il faut supprimer en plus, toutes les cases étant décochées : tes données (réglages, discussions, rappels, routines et clés enregistrées dans Athena), tes anciennes clés enregistrées dans Windows, les modèles de langage, Ollama, Python 3.12. Le code, l'environnement Python, les modèles de voix, les journaux et les raccourcis sont toujours retirés.

**Installée avec le ZIP** : ferme Athena, puis double-clique sur `Desinstaller.bat`. Il supprime le code, les modèles, l'environnement Python et les raccourcis. Il demande ensuite s'il doit supprimer aussi :
- tes réglages, discussions et rappels ;
- tes clés et mots de passe enregistrés dans Windows ;
- Ollama et les modèles de langage d'Athena ;
- Python 3.12.

Sans réponse de ta part, tout cela est gardé. La liste complète s'affiche avant, et rien n'est supprimé tant que tu n'as pas tapé `SUPPRIMER`. Pour voir la liste sans rien supprimer : `.\Desinstaller.bat -Simulation`. Les autres fichiers rangés dans le même dossier restent en place, et si le code vient d'un `git clone`, il est gardé aussi.

</details>

## 🐧 Linux (version d'essai)

Athena tourne aussi sous Linux, avec le même code et les mêmes fonctions. Elle a été essayée sur **Ubuntu 26.04** (GNOME), **Linux Mint** (Cinnamon) et **Debian 13** (GNOME). Le script d'installation est fait pour Debian, Ubuntu et leurs dérivées (`apt`).

**1.** Télécharge le ZIP (bouton **Code › Download ZIP**, ou « Source code (zip) » d'une [version](https://github.com/intoxzone/athena-assistant-vocal/releases)) et décompresse-le dans ton dossier personnel. Renomme le dossier obtenu en `Athena`. Prévois une dizaine de Go d'espace libre.

**2.** Ouvre un terminal et lance l'installation avec ton compte habituel (pas en root, pas avec `sudo`) :

```bash
cd ~/Athena
bash install.sh
```

Le script demande le mot de passe de ta session pour installer les paquets qui manquent, puis il installe Ollama, compile Whisper sur ton PC et télécharge les modèles. S'il est interrompu, relance-le : ce qui est déjà fait est sauté.

**3.** Lance **« Athena »** depuis la liste des applications, ou avec `bash ~/Athena/Athena.sh`.

| Tu veux… | Commande, dans le dossier d'Athena |
|---|---|
| choisir un autre modèle dès l'installation | `bash install.sh --modele qwen3.5:4b` |
| voir les messages d'Athena en direct | `bash Athena.sh --console` |
| vérifier l'installation et préparer un rapport | `bash Diagnostic.sh` |
| voir ce que la désinstallation supprimerait | `bash desinstaller.sh --simulation` |
| désinstaller | `bash desinstaller.sh` |

**Ce qui change par rapport à Windows :**
- tes clés et tes échanges privés sont chiffrés avec une clé gardée dans le **trousseau de ton bureau** (GNOME Keyring, par exemple) ;
- les mises à jour se font à la main : remplace les fichiers par ceux du nouveau ZIP, puis relance `bash install.sh` ;
- sans carte graphique reconnue par Ollama, le modèle tourne sur le processeur : les réponses sont lentes, choisis `qwen3.5:4b`.

À titre d'exemple, `qwen3.5:9b` écrit environ 47 tokens par seconde sous Linux Mint avec une AMD Radeon RX 6650 XT. Les détails sont dans `LISEZMOI-LINUX.txt` et dans la partie 8 de la page « Aides ». Tu l'essaies sur une autre distribution ? [Dis-moi ce que ça donne](#-tester-et-donner-son-avis).

## 🔄 Mises à jour

Athena vérifie toute seule s'il existe une nouvelle version, **une fois par jour au plus**, et l'affiche par une pastille orange **« Mise à jour »** en haut de la fenêtre. Tout se passe dans **⚙ Réglages › À propos** : version installée, nouveautés de la nouvelle version, bouton **« Vérifier maintenant »**, et un interrupteur pour couper la vérification automatique. Athena demande seulement à GitHub la liste des versions publiées : rien de personnel n'est envoyé.

- **Installée avec l'`.exe`** : le bouton **« Installer la mise à jour »** (un 2e clic confirme) télécharge l'installateur de la nouvelle version, **vérifie son empreinte** (s'il a été abîmé ou modifié, rien n'est installé), ferme Athena, installe la mise à jour, puis rouvre Athena. Compte une minute environ.
- **Installée avec le ZIP** : le bouton télécharge le nouvel installateur `.exe`. Lance-le et choisis **le même dossier** que ton Athena actuelle.
- **Sous Linux** : Athena prévient, mais la mise à jour se fait à la main (voir [Linux](#-linux-version-dessai)).
- **Installée avec `git clone`** : `git pull` dans le dossier, puis relance Athena.

Dans tous les cas, **tes données sont gardées** : réglages (`config.toml`), discussions, rappels, routines, clés (`athena.db`) et modèles. Une mise à jour ne remplace que le code.

## 🔐 Secrets

**Le plus simple : ⚙ Réglages > Clés et services.** Colle une clé, clique sur « Enregistrer et tester » : Athena l'essaie, puis la garde **chiffrée par le coffre de Windows** dans `app/athena.db` (seul ton compte Windows, sur ce PC, peut la relire ; sous Linux, avec le trousseau de ton bureau). Une clé refusée n'est pas enregistrée ; une carte n'affiche que les 4 derniers caractères. Le même onglet sert aux boîtes mail (Gmail, Proton, OVH ou autre : le serveur se remplit tout seul, la connexion est essayée en lecture seule), à l'agenda Google et à SearXNG.

Les anciennes méthodes marchent toujours : `Configurer.bat`, ou une variable d'environnement Windows créée une fois, par exemple :

```powershell
setx ATHENA_TAVILY_KEY "ta-clé"
```

Une clé enregistrée dans Athena passe avant la variable du même nom. Noms utilisés :

| Variable | Pour quoi |
|---|---|
| `ATHENA_TAVILY_KEY` | recherche web Tavily (gratuit, sans carte bancaire) |
| `ATHENA_BRAVE_KEY` | recherche web : ta clé de **recherche** Brave (≠ clé d'administration) |
| `ATHENA_SEARX_PASSWORD` (et `ATHENA_SEARX_USER`, ou `[recherche] utilisateur`) | recherche web, seulement si tu utilises ton propre SearXNG (authentification basique) |
| `ATHENA_MAIL_1_PASSWORD`, `ATHENA_MAIL_2_PASSWORD`… | une par boîte mail déclarée dans `config.toml` |
| `ATHENA_GOOGLE_CLIENT_ID`, `ATHENA_GOOGLE_CLIENT_SECRET` | agenda Google |
| `ATHENA_JOOBLE_KEY` | offres d'emploi par l'API Jooble, clé gratuite à demander sur fr.jooble.org/api/about (facultatif) |
| `ATHENA_BRAVE_ADMIN_KEY` | compteur officiel Brave : clé d'administration avec le seul droit `usage:read` (facultatif) |

**Clé Tavily (conseillée) :** crée un compte sur [app.tavily.com](https://app.tavily.com), sans carte bancaire ; la clé s'affiche sur la page d'accueil du compte. L'offre gratuite donne 1 000 crédits par mois, et une recherche d'Athena coûte 1 crédit. Elle suffit pour un usage personnel ; Athena s'arrête d'elle-même un peu avant la limite.

**Clé de recherche Brave (facultative) :** dans le tableau de bord de l'API Brave Search, crée une clé dans « API keys » (l'abonnement « Search » inclut des crédits gratuits chaque mois, environ 1 000 requêtes : vérifie les conditions actuelles sur le site de Brave). Ne la confonds pas avec la clé d'administration (« Admin keys »), qui ne sait que lire l'usage.

Gmail demande un « mot de passe d'application » ; Proton passe par Proton Mail Bridge. La page « Aides » (bouton en bas à droite d'Athena) explique tout pas à pas.

<details>
<summary><b>📅 Connecter l'agenda Google (facultatif)</b></summary>

Athena lit tes agendas avec le seul droit `calendar.readonly`. Il faut ta propre application Google :

1. Dans la [console Google Cloud](https://console.cloud.google.com), crée un projet et active l'API **Google Calendar**.
2. Crée un identifiant OAuth de type **application de bureau** et note son identifiant client et son secret.
3. Colle-les dans Athena : ⚙ Réglages > Clés et services > Agenda Google, « Enregistrer les clés ».
4. Clique sur « Connecter mon agenda Google » : ton navigateur s'ouvre, tu acceptes l'accès en lecture (`app/Connecter-agenda.bat` fait la même chose).
5. Pour que l'autorisation n'expire pas au bout de 7 jours, passe l'application de « Test » à « En production » dans l'écran de consentement OAuth.

L'autorisation est gardée chiffrée dans `app/athena.db` (un ancien `agenda_token.json`, en clair, y est importé puis supprimé).

</details>

## 🛡 Confidentialité

- Le modèle, la voix et la transcription tournent sur ton PC.
- **Mails et agenda** : accès en lecture seule (Athena ne peut ni envoyer, ni supprimer, ni marquer « lu »). Leur contenu n'est jamais écrit dans les logs et, par défaut, pas non plus dans l'historique des discussions. Le réglage `[historique] garder_prive = true` les y enregistre en entier (en texte clair, 3 jours) pour rouvrir une discussion avec la même mise en page ; passer à `false` efface ce qui avait été gardé. Dans tous les cas, ils ne sont jamais redonnés au modèle. L'agenda est fabriqué par le code sans passer par le modèle.
- **Documents joints** : leur contenu ne va qu'au modèle local, jamais à un service sur Internet. Le nom du fichier et son contenu ne sont pas écrits dans les logs.
- **Sorties vers Internet** : Tavily, Brave (et son compteur officiel) ou ton instance SearXNG, selon ceux que tu as configurés (tes recherches web), Open-Meteo (seuls les coordonnées de la météo et le nom de ville que tu cherches sont envoyés), les taux de change de la Banque centrale européenne (Frankfurter), le serveur IMAP de tes boîtes, Google Calendar si tu l'actives, et les listes publiques de modèles et d'articles pour « News IA ».
- **Le journal `athena.log`** (à côté de `Installer.bat`) reste sur ton PC. Il contient les phrases dictées, les réponses lues à voix haute (sauf mails et agenda), tes recherches et l'adresse des pages lues.
- **Tes données** (réglages de l'interface, discussions, rappels, routines, compteurs) sont dans un seul fichier, `app/athena.db` (base SQLite, rien à installer). Les échanges privés gardés en entier (mails, agenda, documents joints) y sont **chiffrés par le coffre de Windows** : seul ton compte Windows, sur ce PC, peut les relire (sous Linux : la clé est dans le trousseau de ton bureau). Les anciens fichiers `.json` sont importés automatiquement au premier lancement, puis gardés en `.json.migre`.
- **Tes clés et mots de passe** enregistrés dans Athena sont eux aussi dans `athena.db`, chiffrés de la même façon. Ce chiffrement protège contre une copie du fichier (sauvegarde, clé USB, autre compte Windows), pas contre un programme qui tourne déjà sous ton compte.
- Les fichiers personnels (`config.toml`, `athena.db`, `athena.log`) sont ignorés par Git. Ne les publie jamais.

## ⚠️ Limites connues

- **La recherche web demande un fournisseur** : une clé Tavily (le plus simple, gratuite et sans carte), une clé Brave (`ATHENA_BRAVE_KEY`), ou ta propre instance SearXNG (format JSON activé, authentification basique). Sans aucun des trois, Athena répond sans chercher. Tes questions de recherche partent chez le ou les fournisseurs que tu as configurés : ni Bing ni Google sans SearXNG. Ne laisse jamais ton SearXNG ouvert à tous sans mot de passe : n'importe qui pourrait brûler ton quota Brave.
- Un modèle de 9 milliards de paramètres reste faillible : il peut se tromper ou inventer. Une consigne d'honnêteté, les sources affichées, les exposés rédigés d'après Wikipédia et la mention « réponse de mémoire, non vérifiée » limitent le problème sans le supprimer.
- Le mot « stop » n'est pas entendu pendant qu'Athena parle dans des haut-parleurs (sa propre voix le couvre) ; il l'est entre deux phrases, et le bouton Stop marche toujours.
- Offres d'emploi : Jooble permet 100 recherches par jour avec une clé gratuite, qui doit venir du site français (fr.jooble.org). Au-delà, ou sans clé, Athena cherche les offres par ta recherche web, si tu en as une : ce sont alors des liens vers des sites d'emploi, pas toujours des annonces précises. L'API France Travail n'est plus ouverte aux particuliers.
- Whisper `small` se trompe parfois sur les noms propres et sur certains mots (« rappel » devient « appel ») ; l'option `amorce` de la configuration aide à l'orienter, et le code rattrape les erreurs les plus courantes pour les minuteurs et les rappels.
- Documents : les PDF scannés ne sont pas lus (pas de reconnaissance de texte) ; les images, graphiques, commentaires et formules Excel sont ignorés. Un résumé de gros document peut durer plusieurs minutes (le bouton Stop l'interrompt).

## 🤝 Tester et donner son avis

Athena a besoin d'être essayée sur d'autres PC que le mien. Ton retour m'intéresse, **même en deux lignes et même si rien n'a marché** : onglet **Issues**, puis **New issue**. Deux formulaires courts t'y attendent, l'un pour un problème, l'autre pour un avis. Pas besoin d'être développeur. Pour un problème, joins le rapport de **`Diagnostic.bat`** (`Diagnostic.sh` sous Linux) : il donne d'un coup ta carte graphique, ton installation et les dernières erreurs.

Pour discuter, poser une petite question ou demander un coup de main en direct, rejoins aussi le **[Discord d'Athena](https://discord.gg/mXRNDkwxaV)**. Les messages y sont lus par tous les membres : n'y colle jamais de clé, de mot de passe ni `athena.log` en entier.

> [!CAUTION]
> Cet onglet est public. Si tu joins un morceau de `athena.log`, relis-le avant (le rapport de `Diagnostic.bat`, lui, n'en garde que les lignes d'erreur, nettoyées) : il contient les phrases que tu as dictées, des réponses, tes recherches et l'adresse des pages lues.

<details>
<summary><b>🗂 Structure du code</b></summary>

À la racine se trouvent les cinq fichiers à double-cliquer de la version ZIP (`Installer.bat`, `Configurer.bat`, `Athena.bat`, `Diagnostic.bat`, `Desinstaller.bat`) et leurs équivalents pour Linux (`install.sh`, `Athena.sh`, `Diagnostic.sh`, `desinstaller.sh`). Tout le reste est dans `app/` :

| Fichier | Rôle |
|---|---|
| `ui_qt.py`, `qtkit.py` | interface PySide6 (fenêtre, widgets maison) |
| `ui_services.py` | onglet « Clés et services » des réglages et accueil du premier lancement |
| `services.py` | enregistrer et essayer les clés, SearXNG, boîtes mail et agenda (sans interface) |
| `cles.py` | coffre des clés : clés et mots de passe chiffrés dans `athena.db` |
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
| `db.py` | base de données locale `athena.db` (SQLite) et import des anciens fichiers `.json` |
| `plateforme.py` | différences entre Windows et Linux, réunies à un seul endroit |
| `coffre.py` | chiffrement par le coffre de Windows (DPAPI) ou le trousseau de Linux : échanges privés, clés et mots de passe |
| `meteo.py` | météo à la demande (Open-Meteo) |
| `calcul.py` | calculs, conversions d'unités et de devises |
| `logs.py` | horodatage de la console |
| `installer.ps1` | installateur : modèles, programmes, environnement Python, modèle Ollama |
| `desinstaller.ps1` | désinstallateur |
| `diagnostic.py` | vérification de l'installation et rapport (`Diagnostic.bat`) |
| `maj.py`, `ui_maj.py` | mises à jour : vérification sur GitHub, téléchargement vérifié et installation de la nouvelle version ; onglet « À propos » |
| `installateur/` | installateur Windows `Athena-Setup-<version>.exe` (Inno Setup 6.7) : `athena.iss` le décrit, `construire.ps1` le fabrique. GitHub le fabrique tout seul à chaque version publiée et l'ajoute à la version |
| `tests/` | tests automatiques, pour les développeurs : `app\Tester.bat` les lance (installe `pytest` au besoin, données inventées, ni réseau ni fichiers personnels) |
| `configurer.py` | questions de configuration : recherche web, micro, sortie audio et messagerie |
| `Athena.pyw`, `Athena-console.bat` | lanceurs sans et avec console |
| `assets/` | icônes de la fenêtre, police d'icônes et page « Aides » (`aide.html`) |

</details>

## 📄 Licence

Athena est un logiciel libre, distribué sous [licence publique générale GNU, version 3](LICENSE) (GPL-3.0) ou toute version ultérieure : tu peux l'utiliser, l'étudier, la modifier et la redistribuer, à condition que toute version redistribuée reste sous la même licence, avec son code source. Voir [NOTICE](NOTICE).

Les versions 0.12.1 et antérieures ont été publiées sous licence MIT ; les copies déjà obtenues de ces versions restent utilisables selon cette licence.
