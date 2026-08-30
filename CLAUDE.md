# CLAUDE.md

Ce fichier donne des indications à Claude Code (claude.ai/code) pour travailler sur le code de ce dépôt.

## Ce qu'est ce projet

DCleaner nettoie des fichiers plats (CSV/texte) pour des Data Analysts : détecte/corrige les sauts de ligne intempestifs et les séparateurs en trop dans une colonne, et écrit un log de synthèse + un log détaillé à côté du fichier corrigé. Il existe aujourd'hui comme un **script console interactif fonctionnel** (fichiers à la racine) et est **en cours de migration** vers une **application desktop GUI uniquement** (PySide6) — aucun CLI ne sera conservé. La migration est planifiée et suivie dans `Documentation/`, pas dans ce fichier ; lire ces documents avant de faire des changements d'architecture.

## Commandes

Il n'y a pas encore de build, de linter, ni de suite de tests (les deux sont prévus mais pas commencés — voir Phase 3/4 dans la checklist des tâches). Exécuter les commandes depuis la racine du dépôt.

- Lancer le script console historique (fonctionnel aujourd'hui, aucune dépendance externe) : `python app.py`
- Installer la seule vraie dépendance du nouveau package : `python -m pip install chardet`
- Vérifier la compilation du nouveau package après modification (pas de suite de tests à lancer à la place) : `python -m py_compile dcleaner/core/*.py`
- Pattern de test manuel rapide utilisé tout au long de cette migration (pas de dossier `tests/` pour l'instant) : écrire un script jetable qui importe la classe, lui fournit un faux objet `log` en mémoire (n'importe quoi avec `.add(nom, row)` — ou `.add_synth`/`.add_detail` une fois cette migration faite) et un petit fichier temporaire, puis supprimer le script. Plusieurs échanges précédents de ce dépôt ont fait exactement ça — suivre ce pattern plutôt que d'inventer une configuration de framework de test.

## Architecture : deux bases de code qui coexistent pendant la migration

- **Les fichiers à la racine** (`app.py`, `input.py`, `process.py`, `LogOutput.py`, `decorator.py`) sont l'outil console original, entièrement interactif (`input()`/`print()`/`exit()` partout). `app.py` est le point d'entrée et montre l'ordre d'enchaînement prévu : `Inputs` → `LogOutput` → `process` → corrections → écriture → fermeture du log.
- **`dcleaner/core/`** est une réécriture complète de la même logique, découplée de toute interface, en cours de construction pour alimenter à terme une GUI PySide6. **Ne pas "corriger" les fichiers à la racine** — ils sont en cours de remplacement complet, pas maintenus en parallèle, et seront supprimés une fois la GUI livrée.
- Rien ne relie encore les pièces de `dcleaner/core/` entre elles : aucun orchestrateur n'existe (pas de `cli.py` — abandonné volontairement — ni de code `gui/` pour l'instant). Chaque classe ci-dessous est conçue pour être instanciée et enchaînée par ce futur code GUI, de la même façon qu'`app.py` enchaîne aujourd'hui `Inputs`/`process`/`LogOutput`.

### Modules de `dcleaner/core/`

- **`exceptions.py`** — classe de base `DCleanerError(Exception)` portant `.message`/`.suggestion` (langage clair, toujours les deux renseignés), avec 6 sous-classes concrètes (`FileNotFoundErrorCustom`, `UnsupportedEncodingError`, `FilePermissionError`, `ColumnNotFoundError`, `EmptyFileError`, `HeaderMismatchError`). L'intérêt de cette hiérarchie : chaque échec métier lève l'une d'elles au lieu d'un `print()+exit()`, pour qu'un seul `except DCleanerError` puisse afficher `.message`/`.suggestion` sans se soucier de la sous-classe précise.
- **`encoding.py`** — `detect_encoding_candidates(file_path)` : le *seul* endroit où la détection d'encodage est implémentée (chardet sur un échantillon de 32 Ko, seuil de confiance 0.6, repli sur `utf8`/`ISO-8859-1`). `file_service.py` et `process.py` l'appellent tous les deux, pour qu'un même fichier soit toujours décodé de façon identique quel que soit le module qui le lit — pour toute modification de la logique d'encodage, la faire ici, pas dans les appelants.
- **`file_service.py`** — `FileService` : valide le chemin dès la construction (lève `FileNotFoundErrorCustom` immédiatement, pas de vérification différée), `open()` lit tout le fichier dans une `list[str]` (lève `EmptyFileError`/`UnsupportedEncodingError`), `write()` écrit le résultat corrigé (lève `FilePermissionError` si la destination est verrouillée).
- **`process.py`** — `Process` : `detect_separator()` (pure, automatique — compte une liste de candidats fixe sur l'entête, aucune confirmation utilisateur nécessaire par conception), `show_first_line()`, `correct_end_lines()`, `correct_extra_separator()` sont implémentées. `correct_special_characters()` et `correct_eof_character()` sont **prévues mais pas encore écrites** — vérifier `Documentation/TACHES_MIGRATION_GUI.md` avant de supposer qu'elles existent.
- **`log_output.py`** — `LogOutput` + `LogEntry` (dataclass) : écrit `<source>_Log_Synthèse.txt` (texte libre) et `<source>_Log_Detail.csv` (lignes structurées via `csv.writer`, délimiteur `#`) à côté du fichier source.

### Incohérence connue en cours de migration (ne pas la "corriger" silencieusement — elle est suivie)

`process.py` et `file_service.py` appellent encore l'**ancienne** interface de log (`self.log.add("synth"/"detail", f"...")`), alors que `log_output.py` expose désormais la **nouvelle** (`add_synth(text)` / `add_detail(LogEntry(...))`). Ce n'est pas encore réconcilié — c'est une tâche ouverte dans la checklist, pas un bug à corriger silencieusement en effet de bord d'un autre travail.

### Les corrections sont des étapes indépendantes et optionnelles

Quatre corrections existent/sont prévues, chacune correspondant à une case à cocher future côté GUI, appliquées à la même `file_list` dans cet ordre : `correct_end_lines` → `correct_special_characters` (prévue) → `correct_extra_separator` → `correct_eof_character` (prévue). Elles sont conçues pour être réordonnables sans risque, sauf : `correct_special_characters` ne doit jamais toucher le séparateur actif (garde-fou : l'exclure de sa table de remplacement au moment de l'exécution), et `correct_eof_character` ne retire `\x1A` que s'il n'est *pas* le tout dernier caractère du fichier (un marqueur de fin de fichier légitime en toute fin est laissé intact).

## Documents de pilotage — à lire avant de concevoir quoi que ce soit de nouveau

- **`Documentation/TACHES_MIGRATION_GUI.md`** est la véritable source de vérité sur ce qui est fait ou non (une checklist par phase). La consulter en premier, et cocher les tâches terminées au fur et à mesure.
- **`Documentation/PLAN_MIGRATION_GUI.md`** porte le détail de toutes les décisions ci-dessus, y compris des corrections faites en cours de route après relecture (ex. une fausse piste documentée sur la gestion des séparateurs multi-fichiers, détectée et corrigée sur place) — lire la section concernée avant de changer une conception déjà actée.
- **`Documentation/EXPLICATION.md`** donne, fichier par fichier, un résumé de rôle + un tableau classes/fonctions (paramètres, ce que ça remplace).
- Une évolution approuvée mais pas commencée (sélection multi-fichiers, regroupement et concaténation par lot via un futur `core/concat_service.py`) est entièrement conçue dans la section "Évolution future" du plan, mais sans aucun code encore écrit.

### Règle à appliquer : tenir `Documentation/` à jour après chaque modification de script

Après toute modification d'un script (`dcleaner/core/*.py` ou les fichiers racine), mettre à jour **tous** les fichiers concernés dans `Documentation/` avant de considérer la tâche terminée :

- **`TACHES_MIGRATION_GUI.md`** : cocher la/les case(s) correspondant au travail fait ; ajouter une nouvelle case si le travail fait apparaître une tâche de suivi non encore listée (comme l'incohérence `log.add()` décrite plus haut).
- **`PLAN_MIGRATION_GUI.md`** : mettre à jour la section concernée si l'implémentation dévie de ce qui était décrit, ou si une question ouverte y est tranchée pendant le travail.
- **`EXPLICATION.md`** : mettre à jour le résumé du fichier modifié (rôle, ce qu'il remplace) et son tableau classes/fonctions, comme indiqué en tête de ce document ("Mis à jour à chaque tâche cochée"). Ce fichier avait pris du retard avant l'ajout de cette règle — ne pas laisser ça se reproduire.

Ne pas laisser le code et la documentation diverger : une modification de script sans mise à jour de la documentation correspondante n'est pas terminée.
