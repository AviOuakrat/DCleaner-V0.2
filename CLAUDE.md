# CLAUDE.md

Ce fichier donne des indications à Claude Code (claude.ai/code) pour travailler sur le code de ce dépôt.

## Ce qu'est ce projet

DCleaner nettoie des fichiers plats (CSV/texte) pour des Data Analysts : détecte/corrige les sauts de ligne intempestifs et les séparateurs en trop dans une colonne, et écrit un log de synthèse + un log détaillé à côté du fichier corrigé. Il existe aujourd'hui comme un **script console interactif fonctionnel** (fichiers à la racine) et est **en cours de migration** vers une **application desktop GUI uniquement** (PySide6) — aucun CLI ne sera conservé. La migration est planifiée et suivie dans `Documentation/`, pas dans ce fichier ; lire ces documents avant de faire des changements d'architecture.

## Méthode de travail : plan puis questions avant de coder

Avant chaque tâche qui modifie du code — **y compris une simple correction de bug**, même quand la correction paraît évidente — proposer un plan d'action clair (fichiers/fonctions concernés, nature des changements, ordre des étapes) permettant de valider l'approche dans son ensemble. Annoncer ensuite le **nombre de questions** qui vont suivre, puis poser **autant de questions ciblées que nécessaire** à la bonne compréhension du besoin (pas de limite à une seule). Attendre la réponse ou la validation explicite du plan avant de modifier le moindre fichier.

## Commandes

Il n'y a pas encore de build, de linter, ni de suite de tests (les deux sont prévus mais pas commencés — voir Phase 3/4 dans la checklist des tâches). Exécuter les commandes depuis la racine du dépôt.

- Lancer le script console historique (fonctionnel aujourd'hui, aucune dépendance externe) : `python app.py`
- Installer la seule vraie dépendance du nouveau package : `python -m pip install chardet`
- Vérifier la compilation du nouveau package après modification (pas de suite de tests à lancer à la place) : `python -m py_compile dcleaner/core/*.py`
- Pattern de test manuel rapide utilisé tout au long de cette migration (pas de dossier `tests/` pour l'instant) : écrire un script jetable qui importe la classe, lui fournit un faux objet `log` en mémoire (n'importe quoi avec `.add_synth(text)`/`.add_detail(entry)`, seule interface utilisée désormais dans `dcleaner/core/`) et un petit fichier temporaire, puis supprimer le script. Plusieurs échanges précédents de ce dépôt ont fait exactement ça — suivre ce pattern plutôt que d'inventer une configuration de framework de test.
- Test manuel du pipeline complet : `python test_manual_pipeline.py` (racine du dépôt). Se base toujours sur les fichiers présents dans `fichier test/` (hors son sous-dossier `Resultat/`) comme fichiers source — le script les liste et les propose par numéro (un chemin complet reste possible pour un fichier situé ailleurs). Écrit les résultats de chaque run dans un sous-dossier horodaté `fichier test/Resultat/AAAA-MM-JJ_HHMMSS/` (fichier corrigé à sa racine, les 2 logs dans un sous-dossier `LOG/`), jamais écrasé d'un run à l'autre — permet de comparer plusieurs runs successifs.

## Architecture : deux bases de code qui coexistent pendant la migration

- **Les fichiers à la racine** (`app.py`, `input.py`, `process.py`, `LogOutput.py`, `decorator.py`) sont l'outil console original, entièrement interactif (`input()`/`print()`/`exit()` partout). `app.py` est le point d'entrée et montre l'ordre d'enchaînement prévu : `Inputs` → `LogOutput` → `process` → corrections → écriture → fermeture du log.
- **`dcleaner/core/`** est une réécriture complète de la même logique, découplée de toute interface, en cours de construction pour alimenter à terme une GUI PySide6. **Ne pas "corriger" les fichiers à la racine** — ils sont en cours de remplacement complet, pas maintenus en parallèle, et seront supprimés une fois la GUI livrée.
- Rien ne relie encore les pièces de `dcleaner/core/` entre elles : aucun orchestrateur n'existe (pas de `cli.py` — abandonné volontairement — ni de code `gui/` pour l'instant). Chaque classe ci-dessous est conçue pour être instanciée et enchaînée par ce futur code GUI, de la même façon qu'`app.py` enchaîne aujourd'hui `Inputs`/`process`/`LogOutput`.

### Modules de `dcleaner/core/`

- **`exceptions.py`** — classe de base `DCleanerError(Exception)` portant `.message`/`.suggestion` (langage clair, toujours les deux renseignés), avec 6 sous-classes concrètes (`FileNotFoundErrorCustom`, `UnsupportedEncodingError`, `FilePermissionError`, `ColumnNotFoundError`, `EmptyFileError`, `HeaderMismatchError`). L'intérêt de cette hiérarchie : chaque échec métier lève l'une d'elles au lieu d'un `print()+exit()`, pour qu'un seul `except DCleanerError` puisse afficher `.message`/`.suggestion` sans se soucier de la sous-classe précise.
- **`encoding.py`** — `detect_encoding_candidates(file_path)` : le *seul* endroit où la détection d'encodage est implémentée (chardet sur un échantillon de 32 Ko, seuil de confiance 0.6, repli sur `utf8`/`ISO-8859-1`). `file_service.py` et `process.py` l'appellent tous les deux, pour qu'un même fichier soit toujours décodé de façon identique quel que soit le module qui le lit — pour toute modification de la logique d'encodage, la faire ici, pas dans les appelants.
- **`file_service.py`** — `FileService` : valide le chemin dès la construction (lève `FileNotFoundErrorCustom` immédiatement, pas de vérification différée), `open()` lit tout le fichier dans une `list[str]` (lève `EmptyFileError`/`UnsupportedEncodingError`), `write()` écrit le résultat corrigé (lève `FilePermissionError` si la destination est verrouillée).
- **`process.py`** — `Process` : `detect_separator()` (pure, automatique — compte une liste de candidats fixe sur l'entête, aucune confirmation utilisateur nécessaire par conception), `show_first_line()`, `correct_end_lines()`, `correct_extra_separator()`, `correct_special_characters()` (table `SPECIAL_CHARACTERS_MAP`, garde-fou qui exclut le séparateur actif) et `correct_eof_character()` (retire `EOF_CHARACTERS` = `\x1A`/`\x04` sauf occurrence légitime en toute dernière position du fichier) sont implémentées. Les 6 méthodes prévues pour cette classe sont maintenant toutes écrites, et journalisent toutes via `log.add_synth()`/`log.add_detail(LogEntry(...))`.
- **`log_output.py`** — `LogOutput` + `LogEntry` (dataclass) : écrit `<source>_Log_Synthèse.txt` (texte libre) et `<source>_Log_Detail.csv` (lignes structurées via `csv.writer`, délimiteur `#`) à côté du fichier source. C'est désormais la **seule** interface de log utilisée dans `dcleaner/core/` (`process.py` et `file_service.py` appelaient auparavant une ancienne interface `log.add("synth"/"detail", ...)`, réconciliée depuis).
- **`decorator.py`** — `timer(nom_etape)` : mesure le temps de chaque étape décorée (`print()`, inchangé par rapport au `decorator.py` racine) et notifie en plus un callback optionnel `on_progress(nom_etape, execution_time)` porté par l'instance (`self.on_progress` sur `FileService`/`Process`, résolu à l'appel via `getattr` puisque `@timer` s'applique à la définition de la classe) — appelé avant l'étape (`execution_time=None`) et après (durée renseignée). `file_service.py`/`process.py` importent `timer` d'ici, ce qui ferme la dernière dépendance croisée vers le `decorator.py` racine. Ne calcule aucun pourcentage : c'est au futur worker GUI (Phase 2) de compter ses étapes et d'en déduire la progression de sa barre.

### Les corrections sont des étapes indépendantes et optionnelles

Les quatre corrections existent désormais toutes, chacune correspondant à une case à cocher côté GUI, appliquées à la même `file_list` dans cet ordre : `correct_end_lines` → `correct_special_characters` → `correct_extra_separator` → `correct_eof_character`. Elles sont conçues pour être réordonnables sans risque, sauf : `correct_special_characters` ne doit jamais toucher le séparateur actif (garde-fou : l'exclure de sa table de remplacement au moment de l'exécution), et `correct_eof_character` ne retire un caractère de `EOF_CHARACTERS` (`\x1A`/`\x04`) que s'il n'est *pas* le tout dernier caractère du fichier (un marqueur de fin de fichier légitime en toute fin est laissé intact, même si un autre caractère EOF apparaît plus tôt sur la même dernière ligne).

## Documents de pilotage — à lire avant de concevoir quoi que ce soit de nouveau

- **`Documentation/TACHES_MIGRATION_GUI.md`** est la véritable source de vérité sur ce qui est fait ou non (une checklist par phase). La consulter en premier, et cocher les tâches terminées au fur et à mesure.
- **`Documentation/PLAN_MIGRATION_GUI.md`** porte le détail de toutes les décisions ci-dessus, y compris des corrections faites en cours de route après relecture (ex. une fausse piste documentée sur la gestion des séparateurs multi-fichiers, détectée et corrigée sur place) — lire la section concernée avant de changer une conception déjà actée.
- **`Documentation/EXPLICATION.md`** donne, fichier par fichier, un résumé de rôle + un tableau classes/fonctions (paramètres, ce que ça remplace).
- **`Documentation/DCleaner_GUI_Mockup.pptx`** est la maquette visuelle de la page unique de la GUI (Phase 2) — état initial (paramètres éditables) et état en cours de traitement (paramètres verrouillés, barre de progression, bouton "Arrêt") — cf. `PLAN_MIGRATION_GUI.md` § "Phase 2 — Application GUI". La consulter avant de concevoir un widget de `dcleaner/gui/`, pour rester cohérent avec la disposition déjà actée plutôt que d'en réinventer une autre.
- Une évolution approuvée mais pas commencée (sélection multi-fichiers, regroupement et concaténation par lot via un futur `core/concat_service.py`) est entièrement conçue dans la section "Évolution future" du plan, mais sans aucun code encore écrit.

### Règle à appliquer : tenir `Documentation/` à jour après chaque modification de script

Après toute modification d'un script (`dcleaner/core/*.py` ou les fichiers racine), mettre à jour **tous** les fichiers concernés dans `Documentation/` avant de considérer la tâche terminée :

- **`TACHES_MIGRATION_GUI.md`** : cocher la/les case(s) correspondant au travail fait ; ajouter une nouvelle case si le travail fait apparaître une tâche de suivi non encore listée.
- **`PLAN_MIGRATION_GUI.md`** : mettre à jour la section concernée si l'implémentation dévie de ce qui était décrit, ou si une question ouverte y est tranchée pendant le travail.
- **`EXPLICATION.md`** : mettre à jour le résumé du fichier modifié (rôle, ce qu'il remplace) et son tableau classes/fonctions, comme indiqué en tête de ce document ("Mis à jour à chaque tâche cochée"). Ce fichier avait pris du retard avant l'ajout de cette règle — ne pas laisser ça se reproduire.
- **`DCleaner_GUI_Mockup.pptx`** : dès qu'une décision touchant la disposition, le contenu ou le comportement de la page GUI change dans `PLAN_MIGRATION_GUI.md` (nouvelle section, nouveau champ, texte de tooltip modifié, etc.), régénérer les diapos concernées pour qu'elles restent le reflet fidèle du plan — ne pas laisser le mockup illustrer une version périmée de l'écran. Régénérer via un script `python-pptx` jetable (même pattern que le pattern de test manuel ci-dessus) plutôt que d'éditer le `.pptx` à la main ; vérifier le rendu (export PNG, via PowerPoint en COM ou LibreOffice) avant de considérer la mise à jour terminée.

Ne pas laisser le code et la documentation diverger : une modification de script sans mise à jour de la documentation correspondante n'est pas terminée.

### Règle à appliquer : tenir à jour le paragraphe « Position dans le projet » de chaque module de `dcleaner/core/`

Chaque fichier de `dcleaner/core/*.py` porte, dans son docstring d'en-tête, un paragraphe « Position dans le projet » qui explique où se situe ce fichier dans la structure globale (qui l'appelle, ce qu'il fournit, dans quel ordre). Ce paragraphe doit être mis à jour au fur et à mesure de l'avancement réel du projet, dès qu'un changement d'architecture le rend obsolète — par exemple : la création effective de `dcleaner/gui/` (aujourd'hui inexistant), la création de `core/concat_service.py`, ou l'écriture du `workers.py` qui consommera réellement `on_progress`. Ne pas laisser ces paragraphes décrire une architecture qui a changé entre-temps, ni réintroduire des tournures comme « futur »/« pas encore écrite » pour des éléments qui existent désormais réellement.
