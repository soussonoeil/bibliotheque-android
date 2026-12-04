# Ma bibliothèque — version Android (APK)

Application Android pour garder une trace des **séries**, **articles** et **vidéos** que tu regardes ou lis : titre, type, statut, **informations** (texte libre), **résumé** et une **vignette** (l'affiche du film ou de la série). La recherche, les filtres et les statistiques sont aussi de la partie.

Un bouton **Compléter la fiche automatiquement** remplit les informations et le résumé à partir du titre : saisons, épisodes et suite pour une série ; année, durée et genre pour un film.

Un bouton **Lire** ouvre un écran défilable pour les résumés longs, et les boutons **Exporter / Importer** permettent de sauvegarder les fiches par copier-coller.

Les anciennes fiches (avec auteur, note, tags et avis) restent compatibles : les tags deviennent le texte d'Informations, l'avis devient le Résumé ; « Abandonné » devient « En attente ».

## À savoir avant de commencer

- La version pour ordinateur utilise **Tkinter**, qui n'existe pas sur Android : c'est pour cela que l'application Android a été réécrite (avec **Kivy**).
- Un APK doit être compilé sur **Linux** avec le SDK Android. Ce PC (Windows, sans WSL, sans Docker, sans SDK) ne peut pas le faire, et Kivy n'est pas disponible pour le Python 3.14 installé.
- La compilation se fait donc **gratuitement dans le cloud**, sur GitHub Actions : tu envoies les fichiers, GitHub compile, tu télécharges l'APK. **Rien à installer** sur ton PC.
- Il faut juste un **compte GitHub gratuit** (2 minutes).

## PC ou téléphone ? Où faire quoi

| Étape | Où | Pourquoi |
|---|---|---|
| 1. Créer le dépôt | **PC** (ou téléphone) | le compte est le même partout |
| 2. Envoyer les fichiers | **PC** | les fichiers sont sur le PC ; le glisser-déposer marche mal depuis le téléphone |
| 3. Compiler | PC ou téléphone | tu peux suivre la compilation depuis n'importe quel navigateur |
| 4. Télécharger l'APK | **PC** de préférence | Android dézippe mal les archives |
| 5. Installer | **Pixel** | l'APK se transfère par câble USB ou Google Drive |

Le compte GitHub est le même sur les deux appareils : tu peux tout préparer sur l'ordinateur, puis installer sur le téléphone.

## Contenu du dossier

```
bibliotheque-android/
├── main.py                  ← l'application (interface Kivy)
├── donnees.py               ← sauvegarde / lecture des données
├── vignettes.py             ← affiches : téléchargement, réduction, cache
├── affiches.py              ← recherche d'affiches (TVMaze, Wikipédia)
├── fiches.py                ← remplissage automatique : infos et résumé
├── buildozer.spec           ← réglages de l'application Android
├── build-apk.yml            ← copie de secours du script de compilation
├── LISEZMOI.md              ← ce guide
└── .github/workflows/build-apk.yml   ← le vrai script de compilation
```

## Étape 1 — Créer le dépôt GitHub

1. Ouvre <https://github.com/new> (crée un compte gratuit si tu n'en as pas).
2. **Repository name** : `bibliotheque-android`
3. Choisis **Public** (compilation illimitée) ou **Private** (2000 minutes gratuites par mois, largement suffisant).
4. Ne coche **aucune** case (« Add a README », « Add .gitignore », « licence »).
5. Clique sur **Create repository**.

> À faire de préférence sur le **PC** : le dépôt se crée en une minute, et c'est aussi là que se trouvent les fichiers à envoyer à l'étape 2.

## Étape 2 — Envoyer les fichiers

1. Sur la page du dépôt, clique sur **Add file** → **Upload files**.
2. Ouvre le dossier `bibliotheque-android` sur ton PC. Sélectionne **tout** (`main.py`, `donnees.py`, `buildozer.spec`, `build-apk.yml`, `LISEZMOI.md` et le dossier `.github`), puis glisse **le contenu** dans la zone de dépôt — pas le dossier `bibliotheque-android` lui-même, sinon GitHub crée un sous-dossier et la compilation ne part pas.
3. Vérifie que `.github/workflows/build-apk.yml` apparaît dans la liste.
4. Clique sur **Commit changes**.

> **Si le dossier `.github` n'apparaît pas** : clique sur **Add file** → **Create new file**, tape comme nom `.github/workflows/build-apk.yml`, puis copie-colle le contenu de `build-apk.yml` (sans les deux lignes de commentaire du début), et clique sur **Commit changes**. La compilation fonctionnera pareil.

## Étape 3 — Laisser GitHub compiler

1. Va dans l'onglet **Actions** du dépôt.
2. Si GitHub propose d'activer les workflows (« I understand my workflows, go ahead and enable them »), accepte.
3. La compilation **Construire l'APK** démarre automatiquement. Sinon, clique sur **Construire l'APK** puis **Run workflow**.
4. Compte **30 à 50 minutes** la première fois (GitHub télécharge le SDK et le NDK Android, environ 5 Go). Les fois suivantes sont plus rapides (5 à 15 minutes).
5. Attends que le rond passe au **vert** ✅.

## Étape 4 — Télécharger l'APK

1. Ouvre l'exécution terminée (celle avec le rond vert).
2. En bas de la page, section **Artifacts**, clique sur **apk-bibliotheque**.
3. Tu télécharges un fichier `.zip` : dézippe-le sur le PC, il contient un fichier `.apk`.

## Étape 5 — Installer sur le Pixel

1. Transfère le `.apk` sur le téléphone (câble USB, Google Drive, etc.).
2. Ouvrez-le avec l'application **Fichiers**.
3. Android demande d'autoriser l'installation : **Paramètres** → **Applications** → **Accès spéciaux** → **Installer des applis inconnues** → autorise l'application utilisée (Fichiers / Chrome).
4. Appuie sur **Installer**. Play Protect peut afficher « Installer quand même » : c'est normal, l'APK est signé avec une clé de test (ce n'est pas l'APK d'un inconnu, c'est le tien).
5. Ouvre **Ma bibliothèque** depuis l'écran d'accueil.

## Utiliser l'application

- **+ Ajouter un contenu** : ouvre la fiche (seul le titre est obligatoire).
- **Modifier** sur une fiche : change ce que tu veux, puis **Enregistrer**.
- **Lire** : ouvre un écran défilable avec le titre, les informations et le résumé complet (pratique pour les longs résumés).
- **Vignette** : appuie sur **Chercher l'affiche** dans la fiche : l'application cherche à partir du titre et propose des affiches. L'affiche choisie apparaît dans la liste et dans l'écran Lire ; **Retirer** l'efface.
- **Compléter la fiche** : appuie sur **Compléter la fiche automatiquement** : les informations et le résumé se remplissent tout seuls (voir plus bas).
- **Supprimer** dans la fiche (une confirmation est demandée).
- **Informations** : texte libre (thèmes, contexte, liens, détails…).
- **Résumé** : ton avis en quelques lignes ; le champ grandit automatiquement avec le texte, et le formulaire défile.
- **Statuts** : À voir, En cours, Terminé, **En attente**.
- **Recherche** : tape un mot ; **filtres Type / Statut** pour trier.
- **Statistiques** en bas : nombre de contenus et nombre de terminés.
- **Exporter / Importer** : copie la sauvegarde dans le presse-papiers, ou restaure des fiches depuis un texte JSON.

## Remplir automatiquement les informations et le résumé

1. Ouvre une fiche : **+ Ajouter un contenu**, ou **Lire → Modifier**.
2. Écris le **titre**, et choisis le **type** (c'est lui qui décide de ce qui sera cherché).
3. Appuie sur **Compléter la fiche automatiquement** (ou choisis d'abord l'affiche : le remplissage se fait alors tout seul).
4. En une ou deux secondes, les champs se remplissent :

| Type de fiche | Ce qui est écrit dans Informations | Résumé |
|---|---|---|
| **Série** | `Saisons : 3` · `Épisodes par saison : 10, 10, 10` · `Statut : En cours` · `Suite : Saison 3 à venir (pas encore de date)` | 2 à 3 phrases en français |
| **Vidéo** (film) | `Année : 2017` · `Durée : 2 h 43` · `Genre : Science-fiction` | 2 à 3 phrases en français |
| **Article** | — (rien à chercher) | 2 à 3 phrases en français si l'article existe |

Bon à savoir :

- **rien n'est jamais écrasé** : si un champ contient déjà du texte, il est laissé tel quel ;
- les séries sont cherchées sur **TVMaze**, les films et les résumés sur **Wikipédia en français** — aucune clé, aucun compte, juste une connexion ;
- pour une série étrangère, écris le **titre original** (« Breaking Bad » plutôt qu'une traduction) ;
- « Suite » donne le statut réel : saison suivante annoncée, prochain épisode daté, série terminée, ou suite à déterminer — aucun site ne peut prédire une suite qui n'est pas annoncée ;
- si une info manque dans les sources (durée d'un film, par exemple), la ligne n'est pas écrite plutôt que d'être inventée.

## Ajouter l'affiche d'un film ou d'une série

1. Ouvre la fiche : **+ Ajouter un contenu**, ou **Lire → Modifier** pour une fiche existante.
2. Appuie sur **Chercher l'affiche** : le titre de la fiche est déjà dans le champ de recherche.
3. La liste des propositions arrive en quelques secondes. Si le résultat ne correspond pas, corrige le titre (essaie le **titre original**, en anglais par exemple) puis **Rechercher**.
4. Touche la bonne proposition : l'affiche s'affiche en grand. Appuie sur **Utiliser cette affiche** (ou **Autre résultat** pour revenir à la liste).
5. Appuie sur **Enregistrer** pour garder la fiche.

À savoir :

- **aucun compte, aucune clé** : l'application interroge deux catalogues publics gratuits — TVMaze pour les séries (vraies affiches) et Wikipédia pour les films (l'image de l'article : l'affiche le plus souvent, parfois le logo du titre) ;
- il faut une **connexion Internet** au moment de la recherche ;
- si rien ne sort, la fenêtre propose **Coller un lien** : copie l'adresse d'une image dans Chrome (appui long → *Copier l'adresse de l'image*) et colle-la ;
- l'image retenue est **réduite automatiquement** (environ 360 px de large, 10 à 60 Ko) ;
- la vignette est enregistrée **dans le fichier JSON**, donc **Exporter / Importer** la transporte comme le reste ;
- les liens `http://` ne sont pas acceptés (Android les bloque) : utilise une adresse `https://`.

## Où sont mes données ?

Elles sont enregistrées dans un fichier JSON **privé de l'application**, sur le téléphone. Aucune connexion Internet n'est utilisée en dehors du téléchargement des vignettes.

> Les affiches sont **dans le même fichier JSON** que les fiches : la sauvegarde Exporter / Importer les contient donc aussi (compte 10 à 60 Ko par vignette).

> Attention : **désinstaller l'application efface ses données**. Avant toute réinstallation, utilise **Exporter** : la sauvegarde est copiée dans le presse-papiers, colle-la dans une note ou un e-mail pour la conserver, puis restaure-la avec **Importer**.

## Mettre à jour l'application plus tard

Chaque compilation cloud signe l'APK avec une nouvelle clé de test : Android refuse alors la mise à jour par-dessus l'ancienne version.

1. Dans l'application, appuie sur **Exporter** et colle la sauvegarde dans une note ou un e-mail.
2. Désinstalle l'ancienne version, installe la nouvelle.
3. Ouvre l'application, appuie sur **Importer**, colle la sauvegarde, valide.

Ainsi tes fiches sont conservées d'une version à l'autre.

## Si la compilation échoue

La compilation utilise des versions épinglées volontairement (buildozer 1.5.0, python-for-android v2024.01.21, Python 3.11) : Kivy 2.3 ne supporte pas encore Python 3.14, qui est la version utilisée par défaut en 2026. Ne « mets pas à jour » ces versions sans raison.

La version 1.1 a ajouté **Pillow** (réduction des vignettes) aux `requirements` ; la 1.2 ajoute le remplissage automatique (`fiches.py`, sans nouvelle dépendance). Le cache de compilation étant calculé à partir de `buildozer.spec`, chaque changement de version le renouvelle : compter **10 à 20 minutes** (la première compilation de toutes a pris 40 minutes, GitHub téléchargeait le SDK Android).

Ouvre l'exécution rouge, clique sur l'étape « Construire l'APK », et envoie-moi les **20 dernières lignes** du journal : je corrige la configuration.

## Si GitHub est un blocage

Dis-le-moi : je peux préparer une autre voie (version web installable dans Chrome, sans compte GitHub, une fois hébergée gratuitement).
