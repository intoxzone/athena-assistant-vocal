# Athena

Assistant vocal **local** pour Windows, en français. Athena écoute (ou lit ce que tu tapes), réfléchit avec un modèle de langage qui tourne **sur ton PC** via [Ollama](https://ollama.com), puis répond à l'écran et à voix haute.

Le but : un assistant utile au quotidien qui garde tes données chez toi. Le modèle, la reconnaissance vocale et la synthèse vocale sont tous locaux ; seules les recherches web, la météo et les services que tu actives (mails, agenda) sortent de ta machine.

> Projet personnel, en développement actif, réalisé avec l'aide d'une IA (Claude). Son auteur s'en sert tous les jours, mais il n'a tourné que sur quelques PC (voir « Matériel »). Attends-toi à devoir adapter quelques réglages, et [dis-moi comment ça se passe chez toi](#tester-et-donner-son-avis).

## Aperçu

Une interface sombre et sobre : le compteur de tokens et l'historique des discussions à gauche, la conversation au centre, les compteurs de recherche et les menus « Routines » et « Rappels » en haut.

![L'écran d'accueil](docs/captures/Athena1.png)

**Recherche web et sources.** Une question d'actualité lance une recherche ; les sources s'affichent sous la réponse avec le moteur qui les a trouvées, et un bouton « Lire » résume la page. Les compteurs « Brave » et « Tavily », en haut, suivent les quotas de recherches du mois.

**Routines.** Dans « Mes routines », chaque routine a son nom, ses phrases de lancement et ses parties, dans l'ordre voulu : météo, agenda, mails, actualités de tes sites préférés, rappels, message à toi… Le menu « Routines », en haut, les lance d'un clic.

![La fenêtre « Mes routines »](docs/captures/Athena2.png)

**Réglages.** Le choix du micro et de la sortie audio, l'accès aux routines et l'affichage des compteurs. Le reste se règle dans `config.toml`.

![Le panneau des réglages](docs/captures/Athena3.png)

## Ce qu'Athena sait faire

- **Deux modes** : écrit (clavier, par défaut) et oral (micro). Le micro-interrupteur bascule de l'un à l'autre ; la voix n'est chargée qu'à la première activation du micro.
- **Réveil par la voix** : dis « Athena », puis ta question. Commandes « stop », « mets-toi en veille », « déconnecte ».
- **Recherche web** avec sources cliquables sous la réponse (par l'API de **[Brave](https://brave.com/search/api/)** appelée en direct, sans serveur, ou par ta propre instance [SearXNG](https://docs.searxng.org) si tu en as une). Chaque source indique le moteur qui l'a trouvée (« via Brave », ou « via Google », « via Bing » avec SearXNG). Avec `fournisseur = "mixte"`, Brave, Tavily et ton SearXNG sont interrogés en même temps et les sources alternent : une de chacun. Les encarts « Brave » et « Tavily », en haut, affichent la consommation du mois : orange vers 900 (réglable), puis rouge quand Athena met ce fournisseur en pause, un peu avant la limite, et continue avec les autres. Avec une clé d'administration Brave, le chiffre vient de Brave lui-même et compte aussi les autres usages de ta clé. Une recherche de secours, **[Tavily](https://tavily.com)** (facultative, quota gratuit), prend le relais quand Brave est en pause, bloqué ou en panne.
- **Lecture d'une page web** : colle un lien ou clique sur « Lire » sous une source, Athena résume la page.
- **Lecture automatique des sources** : après une recherche, « résume tout » ou « lis les 2 premiers articles » lit les premières sources et en fait un court résumé, avec le numéro de chaque source.
- **Documents joints** : PDF, Word (`.docx`), Excel (`.xlsx`), PowerPoint (`.pptx`), OpenDocument (`.odt`) et fichiers texte (`.txt`, `.md`, `.csv`…). **Glisse le fichier dans la fenêtre**, clique sur le trombone, ou colle-le (Ctrl+V d'un fichier copié, ou son chemin), puis demande un résumé ou pose une question : « résume le document », « résume la page 3 », « quel est le budget ? ». Athena ne donne au modèle que les passages utiles, cite la page ou la partie, et le contenu reste sur ton PC. Les PDF scannés (images) ne sont pas lus.
- **Exposés et biographies d'après Wikipédia** : « fais-moi un exposé sur Charlemagne », « qui est Marie Curie ? », « parle-moi de la photosynthèse ». Athena lit l'article et rédige **uniquement d'après ce texte** au lieu de répondre de mémoire (un petit modèle invente facilement sur les sujets de connaissance). « Développe » ou « en 50 lignes » juste après reprend le même article.
- **Mention « réponse de mémoire, non vérifiée »** sous les réponses de connaissance faites sans recherche, pour savoir quand se méfier.
- **Minuteurs, rappels et réveils** : « minuteur de 10 minutes », « rappelle-moi dans une heure d'appeler Paul », « rappelle-moi dans 2 jours de… », « rappelle-moi demain à 9 h de… », « réveille-moi à 7 h 30 », « quels sont mes rappels ? », « annule le minuteur », « supprime le premier rappel ». Le menu « Rappels » permet aussi de les modifier ou de les supprimer. Tout est local ; quand un rappel sonne : carillon doux, message à l'écran, fenêtre passée devant et voix si le micro est allumé (Athena doit être ouverte).
- **Météo à la demande** : « quel temps demain à Lyon ? », « va-t-il pleuvoir ce week-end ? », « faut-il un parapluie ce soir ? » (Open-Meteo). C'est le code qui écrit la réponse, sans modèle donc sans invention.
- **Calculs, conversions et devises exacts** : « combien font 17 % de 240 ? », « 5 miles en km », « 80 dollars en euros » (taux de la Banque centrale européenne), TVA et réductions. Fait par le code : un petit modèle calcule mal.
- **Mails (lecture seule)** : « résume mes mails ». Le résumé n'est jamais lu à voix haute, seul le nombre de mails non lus l'est. Un bouton ouvre ensuite ta messagerie : Thunderbird, Outlook, eM Client, Mailbird, un autre logiciel ou ta boîte dans le navigateur (réglage `messagerie`, ou `Configurer.bat`).
- **Agenda Google (lecture seule)** : « j'ai quoi de prévu demain ? ».
- **Offres d'emploi** : « cherche des offres de cariste » (recherche web, ou API France Travail si tu y as accès).
- **Routines** : « routine du matin » enchaîne météo ([Open-Meteo](https://open-meteo.com)), agenda, mails, offres d'emploi et actualités. La pastille **Routines**, en haut de la fenêtre, les liste : lance-les ou modifie-les d'un clic. Dans **Mes routines** (depuis la pastille ou ⚙), crée les tiennes (« routine du soir »…) : leurs phrases, l'ordre des parties, tes propres sujets d'actualité (éventuellement limités à tes sites préférés, avec un résumé court, normal ou long), la météo d'une autre ville, tes rappels du jour, les News IA ou un message à toi.
- **News IA** : repère les nouveaux modèles de langage qui tiennent sur ta carte graphique et des articles en français. Dis « donne-moi les news IA », ou ajoute-les à une routine.
- **Historique des discussions** dans une barre latérale (3 jours de conservation, discussions épinglables).

Les outils (mails, agenda, emploi, pages web, documents, routine) sont déclenchés **par le code**, pas par le modèle : un petit modèle local appelle mal les outils, et ça évite qu'un texte piégé dans un mail ou une page lui donne des ordres.

## Ce qui tourne en local

| Rôle | Composant |
|---|---|
| Modèle de langage | [Ollama](https://ollama.com) (`qwen3.5:9b` par défaut) |
| Transcription de la voix | [whisper.cpp](https://github.com/ggml-org/whisper.cpp) (`whisper-server`, sur le processeur) |
| Mot de réveil | [Vosk](https://alphacephei.com/vosk/) (modèle français léger) |
| Détection de fin de phrase | [Silero VAD](https://github.com/snakers4/silero-vad) |
| Synthèse vocale | [Kokoro-ONNX](https://github.com/thewh1teagle/kokoro-onnx) (voix française `ff_siwis`) |
| Interface | [PySide6](https://doc.qt.io/qtforpython-6/) (Qt) |

## Matériel et système

- **Windows 10/11 uniquement** (registre Windows, lanceurs `.bat`, démarrage d'Ollama).
- **Python 3.12** (le fichier de configuration utilise `tomllib`).
- Testé sur : Ryzen 7 5700X, 32 Go de RAM, AMD Radeon RX 6650 XT **8 Go**. Le modèle de 9 milliards de paramètres occupe environ 6,4 Go de VRAM : sur une carte de 8 Go, c'est la ressource critique. Whisper tourne donc volontairement sur le processeur pour laisser toute la VRAM au modèle.
- **Carte plus petite, ou pas de carte** : le modèle `qwen3.5:4b` demande environ 3,6 Go de mémoire graphique. Il se trompe plus souvent, surtout en résumant les mails. Sans carte graphique, compte une quinzaine de secondes pour une réponse courte sur un bon processeur.
- **Bon à savoir** : les jeux et les logiciels d'enregistrement ou de montage (OBS, par exemple) utilisent aussi la mémoire graphique. S'ils sont ouverts en même temps, Athena peut répondre plus lentement.
- Pour changer de modèle : `modele` dans la section `[llm]` de `app/config.toml`, puis relance `Installer.bat` pour le télécharger.

## Installation

Deux façons de faire : **l'installateur** (recommandé, un double-clic) ou **l'installation à la main**. Dans les deux cas, tout tient dans un seul dossier :

```
Athena/               ← ce dépôt (nom libre)
├─ Installer.bat      ← installe tout
├─ Configurer.bat     ← règle la recherche web, l'audio et la messagerie
├─ Athena.bat         ← lance Athena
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

### Installation automatique (recommandée)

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
- le modèle de langage, que tu choisis au début : `qwen3.5:9b` (~6,6 Go), conseillé si ta carte graphique a 8 Go de mémoire ou plus, ou `qwen3.5:4b` (~3,3 Go), plus rapide mais moins fiable, conseillé en dessous.

Il crée aussi un raccourci « Athena » sur le Bureau et dans le menu Démarrer.

Compte 8 à 9 Go de téléchargement en tout si rien n'est déjà installé : de quelques minutes à une heure, selon ta connexion. Le script peut être **relancé sans risque** : ce qui est déjà installé est sauté, et un `config.toml` existant n'est jamais écrasé. Si le réseau coupe, relance-le. À la fin, un bilan indique ce qui est en place ou manquant, puis la configuration s'ouvre dans la même fenêtre (les mêmes questions que `Configurer.bat`) :

- **Recherche web** : as-tu un serveur SearXNG ? Si oui, il demande l'adresse, l'utilisateur et le mot de passe, et fait un essai. Sinon, Athena utilise seulement Brave et Tavily, dont il demande les clés (Entrée pour passer).
- **Audio** : quel micro et quelle sortie utiliser, avec un essai de chacun.
- **Messagerie** : ce qu'ouvre le bouton affiché après un résumé de mails (un logiciel trouvé sur le PC, un autre logiciel, ta boîte dans le navigateur, ou rien).

Le mot de passe et les clés sont masqués à la saisie et enregistrés dans les variables d'environnement Windows, jamais dans un fichier. **Pour changer d'avis plus tard : double-clic sur `Configurer.bat`.**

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

Passe ensuite à la [configuration](#configuration).

### Installation à la main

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

### Configuration

Si tu as utilisé l'installateur, `app/config.toml` existe déjà. Sinon, copie le modèle :

```powershell
cd app
copy config.exemple.toml config.toml
```

Ouvre `config.toml` : le fichier est commenté ligne par ligne. Tout réglage absent garde sa valeur par défaut, et une erreur de saisie n'empêche jamais Athena de démarrer (un message `[Config]` s'affiche).

À régler en priorité :
- ta recherche web : le plus simple est `Configurer.bat`. À la main : une clé Brave dans la variable `ATHENA_BRAVE_KEY` (voir « Secrets »), ou `[recherche] url` et `utilisateur` si tu as un SearXNG ; tant qu'aucun fournisseur n'est configuré (ni une clé Tavily), la recherche web est désactivée et Athena le dit. Le réglage `[recherche] fournisseur` (`auto` par défaut) force un choix : `mixte` (tous à la fois), `brave`, `searxng` ou `tavily` ;
- ta ville et tes coordonnées : `[emploi]` et `[routine]` (Paris par défaut) ;
- ton prénom pour la salutation vocale : `[ecoute] prenom` (facultatif) ;
- le nom de ton micro dans les profils `[profils.N]`, pour ajuster le volume (facultatif).

Les chemins des modèles et d'Ollama ont des valeurs par défaut : ne les change que si tes dossiers sont ailleurs.

### Lancer

- **Normalement** : le raccourci « Athena » du Bureau ou du menu Démarrer, ou un double-clic sur `Athena.bat`. Les messages vont dans le fichier `athena.log`, à côté de `Installer.bat`.
- **Avec la console** (pour voir les messages en direct) : double-clic sur `app/Athena-console.bat`.
- **Raccourci perdu ?** Relance `Installer.bat` : il le recrée, sans retélécharger ce qui est déjà là. L'icône est dans `app/assets/athena-qt.ico`.

Si Ollama ne tourne pas, Athena lance son serveur toute seule (`ollama serve`, sans fenêtre). À la fermeture, elle décharge le modèle de la mémoire vidéo ; le serveur, très léger, reste en attente jusqu'à l'arrêt du PC. L'application Ollama (sa fenêtre et son icône près de l'horloge) n'est pas nécessaire. Pour qu'elle s'ouvre à nouveau avec Windows : Gestionnaire des tâches › Applications de démarrage.

## Désinstaller

Ferme Athena, puis double-clique sur `Desinstaller.bat`. Il supprime le code, les modèles, l'environnement Python et les raccourcis. Il demande ensuite s'il doit supprimer aussi :
- tes réglages, discussions et rappels ;
- tes clés et mots de passe enregistrés dans Windows ;
- Ollama et le modèle de langage ;
- Python 3.12.

Sans réponse de ta part, tout cela est gardé. La liste complète s'affiche avant, et rien n'est supprimé tant que tu n'as pas tapé `SUPPRIMER`. Pour voir la liste sans rien supprimer : `.\Desinstaller.bat -Simulation`. Les autres fichiers rangés dans le même dossier restent en place, et si le code vient d'un `git clone`, il est gardé aussi.

## Secrets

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
| `ATHENA_FT_ID`, `ATHENA_FT_SECRET` | API France Travail (facultatif) |
| `ATHENA_BRAVE_ADMIN_KEY` | compteur officiel Brave : clé d'administration avec le seul droit `usage:read` (facultatif) |
| `ATHENA_TAVILY_KEY` | recherche de secours Tavily (facultatif) |

**Clé de recherche Brave :** dans le tableau de bord de l'API Brave Search, crée une clé dans « API keys » (l'abonnement « Search » inclut des crédits gratuits chaque mois, environ 1 000 requêtes : vérifie les conditions actuelles sur le site de Brave). Ne la confonds pas avec la clé d'administration (« Admin keys »), qui ne sait que lire l'usage.

Gmail demande un « mot de passe d'application » ; Proton passe par Proton Mail Bridge. Les détails sont dans `config.exemple.toml`.

### Agenda Google (facultatif)

Athena lit tes agendas avec le seul droit `calendar.readonly`. Il faut ta propre application Google :

1. Dans la [console Google Cloud](https://console.cloud.google.com), crée un projet et active l'API **Google Calendar**.
2. Crée un identifiant OAuth de type **application de bureau** et note son identifiant client et son secret.
3. Définis `ATHENA_GOOGLE_CLIENT_ID` et `ATHENA_GOOGLE_CLIENT_SECRET` (commande `setx`, voir plus haut), puis rouvre ton terminal.
4. Lance `app/Connecter-agenda.bat` une seule fois : ton navigateur s'ouvre, tu acceptes l'accès en lecture.
5. Pour que l'autorisation n'expire pas au bout de 7 jours, passe l'application de « Test » à « En production » dans l'écran de consentement OAuth.

L'autorisation est gardée dans `agenda_token.json`, un fichier **secret** que Git ignore.

## Confidentialité

- Le modèle, la voix et la transcription tournent sur ton PC.
- **Mails et agenda** : accès en lecture seule (Athena ne peut ni envoyer, ni supprimer, ni marquer « lu »). Leur contenu n'est jamais écrit dans les logs et, par défaut, pas non plus dans l'historique des discussions. Le réglage `[historique] garder_prive = true` les y enregistre en entier (en texte clair, 3 jours) pour rouvrir une discussion avec la même mise en page ; passer à `false` efface ce qui avait été gardé. Dans tous les cas, ils ne sont jamais redonnés au modèle. L'agenda est fabriqué par le code sans passer par le modèle.
- **Documents joints** : leur contenu ne va qu'au modèle local, jamais à un service sur Internet. Le nom du fichier et son contenu ne sont pas écrits dans les logs.
- **Sorties vers Internet** : l'API Brave (tes recherches en direct, et le compteur officiel), ton instance SearXNG si tu en as une, Tavily si tu l'actives, Open-Meteo (seules les coordonnées de la météo sont envoyées), les taux de change de la Banque centrale européenne (Frankfurter), le serveur IMAP de tes boîtes, Google Calendar si tu l'actives, et les listes publiques de modèles et d'articles pour « News IA ».
- **Le journal `athena.log`** (à côté de `Installer.bat`) reste sur ton PC. Il contient les phrases dictées, les réponses lues à voix haute (sauf mails et agenda), tes recherches et l'adresse des pages lues.
- Les fichiers personnels (`config.toml`, `history.json`, `prefs.json`, `agenda_token.json`, `athena.log`) sont ignorés par Git. Ne les publie jamais.

## Limites connues

- **La recherche web demande un fournisseur** : une clé Brave (`ATHENA_BRAVE_KEY`), ou ta propre instance SearXNG (format JSON activé, authentification basique), ou une clé Tavily. Sans aucun des trois, Athena répond sans chercher. Avec Brave en direct, tes questions partent chez Brave (et chez Tavily si le secours s'en mêle) ; tu n'as ni Bing ni Google, seulement Brave, avec Tavily en secours. Ne laisse jamais ton SearXNG ouvert à tous sans mot de passe : n'importe qui pourrait brûler ton quota Brave.
- Un modèle de 9 milliards de paramètres reste faillible : il peut se tromper ou inventer. Une consigne d'honnêteté, les sources affichées, les exposés rédigés d'après Wikipédia et la mention « réponse de mémoire, non vérifiée » limitent le problème sans le supprimer.
- Le mot « stop » n'est pas entendu pendant qu'Athena parle dans des haut-parleurs (sa propre voix le couvre) ; il l'est entre deux phrases, et le bouton Stop marche toujours.
- L'API France Travail est désactivée par défaut (`source = "web"`) : elle a été écrite d'après la documentation, sans pouvoir être validée avec de vraies clés.
- Whisper `small` se trompe parfois sur les noms propres et sur certains mots (« rappel » devient « appel ») ; l'option `amorce` de la configuration aide à l'orienter, et le code rattrape les erreurs les plus courantes pour les minuteurs et les rappels.
- Documents : les PDF scannés ne sont pas lus (pas de reconnaissance de texte) ; les images, graphiques, commentaires et formules Excel sont ignorés. Un résumé de gros document peut durer plusieurs minutes (le bouton Stop l'interrompt).

## Tester et donner son avis

Athena a besoin d'être essayée sur d'autres PC que le mien. Si tu la testes, ton retour m'intéresse, même en deux lignes et même si rien n'a marché : onglet **Issues** de GitHub, puis **New issue**. Deux formulaires courts t'y attendent, l'un pour un problème, l'autre pour un avis. Pas besoin d'être développeur.

Cet onglet est public. Si tu joins un morceau de `athena.log` (à côté de `Installer.bat`), relis-le avant : il contient les phrases que tu as dictées, des réponses, tes recherches et l'adresse des pages lues.

## Structure du code

À la racine se trouvent les quatre fichiers à double-cliquer (`Installer.bat`, `Configurer.bat`, `Athena.bat`, `Desinstaller.bat`). Tout le reste est dans `app/` :

| Fichier | Rôle |
|---|---|
| `ui_qt.py`, `qtkit.py` | interface PySide6 (fenêtre, widgets maison) |
| `engine.py` | moteur : écoute, transcription, modèle, voix, outils |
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
| `configurer.py` | questions de configuration : recherche web, micro, sortie audio et messagerie |
| `Athena.pyw`, `Athena-console.bat` | lanceurs sans et avec console |
| `assets/` | icônes de la fenêtre et police d'icônes |

## Licence

[MIT](LICENSE).
