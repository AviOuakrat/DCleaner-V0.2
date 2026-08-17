# Migration de DCleaner : script console → application desktop (PySide6)

## Contexte

DCleaner est aujourd'hui un script 100% console (`app.py`) destiné aux data analystes pour nettoyer des fichiers plats (CSV/texte) : correction de sauts de ligne intempestifs et de séparateurs en trop. Le problème : toute la logique métier est entrelacée avec des `input()`, `print()` et `exit()` directement dans `process.py` et `input.py` (ex. `process.find_separator()` appelle `input()` en plein milieu du calcul du séparateur). Il est donc impossible de brancher une UI graphique sans réécrire le flux d'interaction.

Objectif : donner aux analystes une application desktop (PySide6/Qt) avec sélection de fichier, aperçu tabulaire des données, options de correction cochables, barre de progression et affichage des logs — sans bloquer l'UI sur les gros fichiers. Pour y arriver, le code métier doit d'abord être découplé de toute interaction console, afin qu'il devienne appelable aussi bien depuis le CLI existant (conservé) que depuis la nouvelle UI.

## Approche

Réorganiser le projet en package `dcleaner/` avec une séparation nette **core (logique pure) / cli (existant, adapté) / gui (nouveau, PySide6)**, en réutilisant au maximum les algorithmes déjà écrits dans `process.py` (détection de séparateur, correction sauts de ligne, correction séparateurs en trop) qui sont corrects mais simplement trop couplés à la console.

### Nouvelle structure de fichiers

```
dcleaner/
  core/
    exceptions.py      # nouvelles exceptions métier
    file_service.py     # remplace input.py (I/O pur, sans input()/exit())
    process.py           # logique de détection/correction, sans input()/print()
    log_output.py        # LogOutput actuel + callback pour flux UI
    decorator.py          # timer actuel, callback optionnel pour UI
  cli.py                  # remplace app.py, réutilise core + prompts console
  gui/
    app.py                 # point d'entrée QApplication
    main_window.py          # QMainWindow, orchestration des écrans
    workers.py               # QThread pour exécuter le pipeline sans bloquer l'UI
    widgets/
      file_picker.py          # QFileDialog + drag&drop
      preview_table.py         # QTableView pour aperçu des 1res lignes
      options_panel.py          # checkboxes + QComboBox colonne
      log_panel.py                # zone de log/progression en direct
tests/
  test_process.py
  test_file_service.py
```

### Phase 1 — Extraire la logique métier pure (core/)

- **`core/exceptions.py`** (nouveau) : classe de base `DCleanerError(Exception)` portant deux attributs distincts — `message` (ce qui s'est passé, en langage simple) et `suggestion` (l'action concrète à faire pour corriger, sans jargon technique). Toutes les exceptions métier en héritent, pour garantir qu'aucune erreur ne remonte comme une trace Python brute à un analyste non-développeur :
  ```python
  class DCleanerError(Exception):
      def __init__(self, message: str, suggestion: str):
          self.message = message
          self.suggestion = suggestion
          super().__init__(f"{message} {suggestion}")
  ```
  Exceptions concrètes (remplacent tous les `exit()` actuels) avec leur message/suggestion, repris des messages déjà présents dans le code actuel mais reformulés pour rester actionnables :
  - `FileNotFoundErrorCustom` (remplace `input.py:26-31`) : message *"Le chemin indiqué est introuvable."* / suggestion *"Vérifiez que le fichier existe, que vous êtes bien connecté à la VM/au lecteur réseau, et que le chemin ne contient pas de caractères spéciaux."*
  - `UnsupportedEncodingError` (remplace `input.py:139-144` et `process.py:38-41`) : message *"Le fichier n'a pas pu être lu car son encodage n'est pas reconnu."* / suggestion *"Ouvrez le fichier dans un éditeur de texte (ex. Notepad++) et enregistrez-le en UTF-8, puis relancez le traitement."*
  - `FilePermissionError` (remplace `input.py:161-165`, `LogOutput.py:26-29,33-36`) : message *"Impossible d'écrire le fichier '{nom}' : il est probablement déjà ouvert dans un autre programme."* / suggestion *"Fermez le fichier '{nom}' (Excel ou autre) puis relancez le traitement."*
  - `ColumnNotFoundError` (remplace le risque de `ValueError` non géré dans `process.py:233`) : message *"La colonne '{colonne}' n'existe pas dans l'entête du fichier."* / suggestion *"Vérifiez l'orthographe exacte parmi les colonnes disponibles : {liste_colonnes}."*
  - `EmptyFileError` : message *"Le fichier sélectionné est vide."* / suggestion *"Choisissez un autre fichier contenant des données."*
  - `HeaderMismatchError` (évolution multi-fichiers, voir plus bas) : message *"Les fichiers du groupe '{groupe}' n'ont pas la même structure de colonnes."* / suggestion *"Le fichier '{fichier}' diverge sur la colonne '{colonne}' : retirez-le du groupe ou vérifiez qu'il provient bien du même export."*
- **`core/file_service.py`** (remplace `input.py`) : garder `path_file_result()`, `open()` (lecture avec fallback encodage) et `write()` de `input.py:15-166`, mais :
  - `open()`/`write()` lèvent les exceptions ci-dessus au lieu d'appeler `exit()` (`input.py:139-144`, `input.py:161-165`).
  - Ajouter la détection d'encodage via `chardet`/`charset-normalizer` comme recommandé dans le `README.md:46-66` (au lieu du fallback UTF-8 puis ISO-8859-1 en dur).
  - Supprimer toutes les méthodes interactives (`user_answer_end_line`, `user_answer_extra_separator`, `define_file_path` version input()) — ces choix deviendront des widgets côté GUI et des prompts côté CLI séparément.
- **`core/process.py`** (adapté de `process.py`) :
  - `find_separator()` → scindé en `detect_separator(file_path) -> (separator, header, candidate_counts)` **pur, sans aucun `input()`** (retire `process.py:57-101`). La confirmation/changement de séparateur par l'utilisateur devient un appel séparé côté CLI/GUI qui rappelle `process.py` avec le séparateur choisi si besoin.
  - `show_first_line()` → renvoie une `list[str]` des lignes au lieu de `pprint()` (`process.py:119-148`), pour que la GUI l'affiche dans `PreviewTable` et le CLI l'affiche avec `print()`.
  - `correct_end_lines()` et `correct_extra_separator()` : logique déjà pure, retirer seulement les `print()` de debug (`process.py:168,184-186,193,216`) ; garder les appels `self.log.add(...)`.
  - `correct_extra_separator()` : `header_list.index(col_txt)` peut lever `ValueError` si colonne absente → wrapper en `ColumnNotFoundError` explicite au lieu de laisser une trace brute.
- **`core/log_output.py`** (adapté de `LogOutput.py`) : logique inchangée, ajouter un callback optionnel `on_message(fichier_log, row)` déclenché dans `add()` pour que la GUI puisse afficher le log en direct dans `LogPanel` pendant le traitement.
- **`core/decorator.py`** : garder `timer` tel quel (`decorator.py`), il fonctionne déjà indépendamment de la console (juste un `print`) ; le passer aussi via callback optionnel pour alimenter la barre de progression GUI.

### Phase 2 — CLI conservé (cli.py)

- Réécrire `app.py` en `cli.py` qui reproduit le flux actuel (mêmes questions `O/N`, mêmes messages) mais en appelant `core/file_service.py` et `core/process.py`, avec un unique `try/except DCleanerError` autour du flux principal qui affiche clairement `message` puis `suggestion` avant de quitter, par exemple :
  ```
  ❌ Le fichier n'a pas pu être lu car son encodage n'est pas reconnu.
  ➡ Ouvrez le fichier dans un éditeur de texte (ex. Notepad++) et enregistrez-le en UTF-8, puis relancez le traitement.
  ```
  au lieu des `exit()` actuels qui n'affichaient qu'une partie du message technique. Garantit que le CLI existant continue de fonctionner à l'identique pour les utilisateurs qui ne migrent pas tout de suite vers la GUI, avec en prime des messages plus clairs.

### Phase 3 — Application GUI (PySide6)

Nouveau, écrans dans `main_window.py` orchestrant les widgets :

1. **Sélection de fichier** (`widgets/file_picker.py`) : bouton "Parcourir" (`QFileDialog.getOpenFileName`) + glisser-déposer, affiche taille/nom, valide l'existence (réutilise `file_service`).
2. **Détection & aperçu séparateur** (`widgets/preview_table.py`) : appelle `core.process.detect_separator`, affiche le séparateur détecté dans un `QComboBox` éditable (séparateurs courants + saisie libre), aperçu des 5 premières lignes dans un `QTableView` (réutilise `show_first_line` adapté).
3. **Options de correction** (`widgets/options_panel.py`) : deux `QCheckBox` ("Corriger sauts de ligne", "Corriger séparateurs en trop"), la 2e active un `QComboBox` peuplé depuis les colonnes du header détecté (remplace `user_answer_extra_separator` interactif de `input.py:63-118`).
4. **Exécution en arrière-plan** (`workers.py`) : `QThread`/`QRunnable` qui exécute `file_service.open()` → `process.correct_end_lines()`/`correct_extra_separator()` → `file_service.write()`, émet des signaux `progress`, `log_message`, `finished(result)`, `error(exception)`. Essentiel car le fichier est chargé entièrement en mémoire (limite déjà documentée dans `README.md:70-71`) — sans thread dédié, l'UI freeze sur les gros fichiers.
5. **Résultats** (`widgets/log_panel.py`) : zone de log alimentée en direct via le callback de `LogOutput`, résumé final (lignes/colonnes avant/après, nb corrections), boutons pour ouvrir le fichier corrigé et les 2 logs. En cas de `DCleanerError` reçue via le signal `error(exception)` de `workers.py` : `QMessageBox.critical` avec un titre neutre ("Le traitement n'a pas pu aboutir"), le `message` de l'exception dans le corps, et le `suggestion` mis en évidence (ex. en gras ou dans un encadré "Comment corriger") — remplace les `input("Appuyer sur une touche...")` + `exit()` bloquants et évite toute trace Python brute affichée à l'utilisateur.

### Phase 4 — Tests

- `tests/test_process.py` : tests unitaires sur `detect_separator`, `correct_end_lines`, `correct_extra_separator` maintenant que ces fonctions sont pures (pas de tests existants actuellement — les `input()` en plein milieu du code empêchaient de tester `find_separator`).
- `tests/test_file_service.py` : tests sur le fallback d'encodage et la gestion des exceptions (fichier verrouillé, encodage non supporté).

### Phase 5 — Dépendances & packaging

- `requirements.txt` (nouveau) : `PySide6`, `chardet` (ou `charset-normalizer`), `pytest` (dev).
- Mettre à jour `README.md` : instructions de lancement GUI (`python -m dcleaner.gui.app`) en plus du CLI existant (`python -m dcleaner.cli`).
- Noter en fin de plan (hors scope immédiat, à discuter séparément) : packaging PyInstaller en `.exe` pour déploiement sur la VM sans dépendre d'un environnement Python pré-configuré chez les analystes.

## Vérification

- CLI : exécuter `python -m dcleaner.cli` sur un fichier de test avec sauts de ligne et séparateurs en trop connus, vérifier que le comportement (questions, corrections, logs générés) est identique à l'actuel `app.py`.
- GUI : lancer `python -m dcleaner.gui.app`, dérouler le flux complet (sélection fichier → aperçu → options → exécution → résultats) sur un petit fichier puis un fichier volumineux pour vérifier que l'UI reste réactive (thread dédié) et que les logs `_Log_Synthèse.txt`/`_Log_Detail.csv` générés sont identiques à ceux du CLI.
- `pytest tests/` : valider les nouveaux tests unitaires sur `core/process.py` et `core/file_service.py`.

---

## Évolution future — Sélection multi-fichiers avec regroupement/concaténation

**Statut : à noter pour une itération ultérieure, non planifiée en détail, non approuvée pour implémentation.**

### Besoin

L'analyste sélectionne plusieurs fichiers en une fois (ex. exports SAP fractionnés : `BKPF_1`, `BKPF_2`, `BSEG_1`, `BSEG_2`), les regroupe par "famille" logique (tous les `BKPF_*` ensemble, tous les `BSEG_*` ensemble), et l'outil concatène chaque groupe en un seul fichier avant (ou à la place) du pipeline de nettoyage existant.

### Principe retenu : regroupement manuel et optionnel (pas d'auto-détection imposée)

Décision : pas de regroupement automatique par préfixe imposé comme flux principal. L'analyste sélectionne ses fichiers, puis crée lui-même des groupes **en option** — un fichier non affecté à un groupe continue simplement son chemin dans le pipeline existant, seul et sans concaténation. Créer un groupe est une action explicite, pas un comportement par défaut.

### Logique de conception envisagée

- **`core/concat_service.py`** (nouveau) :
  - `list_files_in_folder(folder_path: Path) -> list[Path]` : parcours récursif d'un dossier (`Path.rglob("*")`, filtré sur fichiers uniquement) pour lister tous les fichiers du dossier et de ses sous-dossiers. Ne filtre pas par extension par défaut (le programme actuel accepte déjà n'importe quel chemin, cf. `input.py:15-31`) — à revoir si des extensions non pertinentes (ex. `.xlsx`, `.zip`) posent problème en pratique.
  - `FileGroup` (dataclass) : `name: str`, `file_paths: list[Path]`. Simple structure créée à la demande de l'analyste — pas d'inférence automatique en MVP.
  - `create_group(name: str, file_paths: list[Path]) -> FileGroup` : validation minimale (au moins 2 fichiers, nom non vide/unique parmi les groupes déjà créés).
  - `concatenate_group(group: FileGroup, separator: str) -> list[str]` : concatène les fichiers du groupe — l'en-tête n'est conservé que depuis le premier fichier, les lignes d'en-tête des fichiers suivants sont ignorées. Réutilise `file_service.open()` pour la lecture (fallback encodage déjà géré).
  - Validation avant concaténation : comparer le header (nombre de colonnes + noms) de chaque fichier du groupe au premier ; lever une nouvelle exception `HeaderMismatchError` (dans `core/exceptions.py`) si incompatibilité, plutôt que produire un fichier corrompu silencieusement.
  - Le résultat de `concatenate_group` (une `list[str]` en mémoire, même format que `file_service.open()`) s'enchaîne directement dans le pipeline existant (`process.detect_separator`, `correct_end_lines`, `correct_extra_separator`), sans dupliquer la logique de nettoyage : la concaténation est une étape *en amont* du pipeline actuel, pas un pipeline parallèle.

- **GUI** : nouvel écran avant la "Sélection de fichier" unique du plan initial :
  - Sélection multiple via `QFileDialog.getOpenFileNames`, tous les fichiers apparaissent d'abord comme des entrées indépendantes (colonne "Groupe" vide).
  - Bouton supplémentaire "Ajouter un dossier" (`QFileDialog.getExistingDirectory`) : appelle `list_files_in_folder` pour ajouter récursivement tous les fichiers du dossier et de ses sous-dossiers au tableau, au même titre qu'un ajout fichier par fichier. Le scan s'exécute en arrière-plan (`workers.py`) si le dossier est volumineux, pour ne pas geler l'UI le temps du parcours récursif.
  - Dédoublonnage : si un même chemin de fichier est ajouté deux fois (ex. sélection individuelle puis via un dossier qui le contient), il n'apparaît qu'une fois dans le tableau.
  - Le glisser-déposer (drag&drop) accepte aussi bien des fichiers que des dossiers, avec le même traitement récursif pour ces derniers.
  - L'analyste sélectionne plusieurs lignes dans le tableau (`QTableWidget`) et clique sur "Créer un groupe" : une boîte de dialogue demande un nom de groupe, les fichiers sélectionnés sont alors marqués avec ce nom dans la colonne "Groupe". Possibilité de dissoudre un groupe, réaffecter un fichier à un autre groupe, ou le laisser hors groupe.
  - Les fichiers restés hors groupe suivent le pipeline existant individuellement, sans étape de concaténation.
  - Bouton "Continuer" : pour chaque groupe créé, exécute `concatenate_group` (en arrière-plan via `workers.py`, même pattern que le pipeline de nettoyage) puis enchaîne le résultat dans les écrans existants (aperçu séparateur → options → exécution → résultats) ; les fichiers hors groupe y entrent directement sans passer par `concatenate_group`.
  - En cas de `HeaderMismatchError` : afficher clairement quel fichier diverge et sur quelle colonne, pour que l'analyste corrige la composition du groupe plutôt que de bloquer sans explication.

- **CLI** : non prioritaire pour cette évolution — fonctionnalité pensée d'abord pour l'usage GUI (création de groupes par sélection visuelle peu adaptée à la console). À réévaluer si un usage batch scripté est demandé.

### Décisions actées

- **Un fichier = un seul groupe.** `create_group`/l'affectation dans le tableau doit empêcher qu'un fichier déjà membre d'un groupe soit ajouté à un autre (le retirer d'abord de son groupe actuel avant réaffectation). À valider côté `FileGroup`/UI : un fichier sélectionné pour un nouveau groupe alors qu'il appartient déjà à un groupe doit soit être refusé avec message, soit être automatiquement retiré de l'ancien groupe (à trancher au moment de l'implémentation, mais l'un des deux, jamais une appartenance multiple).
- **Nettoyage après concaténation uniquement.** Le pipeline `correct_end_lines`/`correct_extra_separator` s'exécute sur le résultat de `concatenate_group`, jamais fichier par fichier avant assemblage — confirme l'ordre : sélection → création groupes → `concatenate_group` → `detect_separator` → nettoyage.
- **Détection automatique conservée, mais optionnelle et validée par l'utilisateur.** Bouton dédié "Détecter les groupes automatiquement" dans l'écran de sélection multi-fichiers :
  - Déclenche `suggest_groups_by_prefix(file_paths: list[Path]) -> dict[str, list[Path]]` (regroupement par préfixe commun, ex. `BKPF_1`/`BKPF_2` → `BKPF`).
  - Les suggestions pré-remplissent la colonne "Groupe" du tableau **sans rien valider automatiquement** — l'analyste doit explicitement confirmer (ex. bouton "Valider les groupes suggérés") avant que ces groupes soient pris en compte pour la concaténation. Reste éditable/annulable comme un groupe créé manuellement.
  - N'écrase pas les groupes déjà créés manuellement par l'analyste au moment du clic.
