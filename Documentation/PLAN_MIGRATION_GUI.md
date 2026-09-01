# Migration de DCleaner : script console → application desktop (PySide6)

## Contexte

DCleaner est aujourd'hui un script 100% console (`app.py`) destiné aux data analystes pour nettoyer des fichiers plats (CSV/texte) : correction de sauts de ligne intempestifs et de séparateurs en trop. Le problème : toute la logique métier est entrelacée avec des `input()`, `print()` et `exit()` directement dans `process.py` et `input.py` (ex. `process.find_separator()` appelle `input()` en plein milieu du calcul du séparateur). Il est donc impossible de brancher une UI graphique sans réécrire le flux d'interaction.

Objectif : donner aux analystes une application desktop (PySide6/Qt) avec sélection de fichier, aperçu tabulaire des données, options de correction cochables, barre de progression et affichage des logs — sans bloquer l'UI sur les gros fichiers. Pour y arriver, le code métier doit d'abord être découplé de toute interaction console, afin qu'il devienne appelable proprement depuis la nouvelle UI (le script console actuel — `app.py`/`input.py` — n'est pas conservé : ce projet ne vise que la GUI).

## Approche

Réorganiser le projet en package `dcleaner/` avec une séparation nette **core (logique pure) / gui (nouveau, PySide6)**, en réutilisant au maximum les algorithmes déjà écrits dans `process.py` (détection de séparateur, correction sauts de ligne, correction séparateurs en trop) qui sont corrects mais simplement trop couplés à la console. Pas de CLI dans ce projet — `core/` reste découplé de toute UI pour rester testable et clair, mais la seule interface livrée est la GUI.

### Nouvelle structure de fichiers

```
dcleaner/
  core/
    exceptions.py      # nouvelles exceptions métier
    file_service.py     # remplace input.py (I/O pur, sans input()/exit())
    process.py           # logique de détection/correction, sans input()/print()
    log_output.py        # LogOutput actuel + callback pour flux UI
    decorator.py          # timer actuel, callback optionnel pour UI
  gui/
    app.py                 # point d'entrée QApplication
    main_window.py          # QMainWindow, page unique (sections + Lancer/Arrêt), pas un wizard multi-écrans
    workers.py               # QThread pour exécuter le pipeline sans bloquer l'UI, annulable (Arrêt)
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
  - Supprimer toutes les méthodes interactives (`user_answer_end_line`, `user_answer_extra_separator`, `define_file_path` version input()) — ces choix deviennent des widgets côté GUI.
- **`core/process.py`** (adapté de `process.py`) :
  - `find_separator()` → scindé en `detect_separator(file_path) -> (separator, header, candidate_counts)` **pur, sans aucun `input()`** (retire `process.py:57-101`). La confirmation/changement de séparateur par l'utilisateur devient un appel séparé côté GUI qui rappelle `process.py` avec le séparateur choisi si besoin.
  - `show_first_line()` → renvoie une `list[str]` des lignes au lieu de `pprint()` (`process.py:119-148`), pour que la GUI l'affiche dans `PreviewTable`.
  - `correct_end_lines()` et `correct_extra_separator()` : logique déjà pure, retirer seulement les `print()` de debug (`process.py:168,184-186,193,216`) ; les appels `self.log.add("detail", f"...")` (chaîne construite à la main) deviennent `self.log.add_detail(LogEntry(...))` — voir "Structuration du log détail" ci-dessous.
  - `correct_extra_separator()` : `header_list.index(col_txt)` peut lever `ValueError` si colonne absente → wrapper en `ColumnNotFoundError` explicite au lieu de laisser une trace brute.
  - `correct_special_characters(file_list) -> list[str]` (nouveau, voir "Nouvelle correction — Caractères spéciaux" ci-dessous) : troisième correction, sur le même modèle que `correct_end_lines`/`correct_extra_separator`.
  - `correct_eof_character(file_list) -> list[str]` (nouveau, voir "Nouvelle correction — Caractère de fin de fichier" ci-dessous) : quatrième correction, indépendante de la précédente.
- **`core/log_output.py`** (adapté de `LogOutput.py`, voir "Structuration du log détail" ci-dessous) : garde l'écriture des deux fichiers (`_Log_Synthèse.txt`, `_Log_Detail.csv`) et leur cycle de vie (`open()`/`close()`), mais remplace la construction de chaînes `#`-jointes à la main par des entrées structurées (`LogEntry`) écrites via `csv.writer` ; ajoute un callback optionnel `on_message(fichier_log, payload)` déclenché à chaque écriture pour que la GUI puisse afficher le log en direct dans `LogPanel` pendant le traitement.
- **`core/decorator.py`** : garder `timer` tel quel (`decorator.py`), il fonctionne déjà indépendamment de la console (juste un `print`) ; le passer aussi via callback optionnel pour alimenter la barre de progression GUI — voir "Callback de progression" ci-dessous.

### Callback de progression — `core/decorator.py`

**Implémenté.** `timer` garde son comportement actuel (`print()` du temps d'exécution, inchangé) et notifie en plus un callback optionnel `on_progress(nom_etape, execution_time)` porté par l'instance décorée (`self.on_progress`, même pattern que `LogOutput.on_message` ci-dessous) :

- Appelé une première fois **avant** l'exécution de l'étape, avec `execution_time=None` — c'est ce qui permet à la GUI d'afficher en direct le libellé de l'étape en cours (ex. "Correction des sauts de ligne...").
- Appelé une seconde fois **après**, avec `execution_time` renseigné (le même float que celui déjà affiché par le `print()`).
- `@timer(...)` s'applique à la définition de la classe (pas d'instance disponible à ce moment-là) : le callback est donc résolu à l'appel, via `getattr(args[0], "on_progress", None)` (`args[0]` = `self` pour toute méthode décorée de `FileService`/`Process`).
- `FileService.__init__`/`Process.__init__` gagnent un paramètre optionnel `on_progress=None`, stocké tel quel sur l'instance ; `None` par défaut préserve le comportement actuel (seul le `print()` a lieu).

**Répartition des responsabilités avec la Phase 2 (barre de progression GUI)** : `core/decorator.py` reste volontairement agnostique du nombre total d'étapes du traitement en cours (2 à 4 corrections selon les cases cochées, plus `open`/`write`) et ne calcule aucun pourcentage — il se contente d'émettre "étape X démarrée"/"étape X terminée". C'est au futur `workers.py` (Phase 2, `QThread`/`QRunnable`) de compter les étapes qu'il enchaîne lui-même et de convertir chaque événement `on_progress` reçu en avancement de sa `QProgressBar` (ex. `étape_courante / total_étapes`). Ce découpage évite à `core/` de connaître quoi que ce soit de la GUI, cohérent avec le reste de l'architecture.

### Structuration du log détail

Le fichier `_Log_Detail.csv` est aujourd'hui alimenté par des chaînes construites à la main (`f"{index}#type#description#{line}"`) éparpillées dans `process.py`/`file_service.py` — fragile (un `#` dans une vraie donnée casse le format) et pas réutilisable ailleurs qu'à l'écriture du fichier. Remplacé par une entrée de log structurée, réutilisable telle quelle pour le fichier CSV, le panneau de log GUI en direct, et — plus tard — le résumé par lot ("Format du résumé final").

- **`core/log_output.py`** : ajoute `LogEntry` (dataclass) — `line_no: int`, `error_type: str`, `description: str`, `original_line: str`.
  - `LogOutput.add_synth(text: str)` : inchangé dans l'esprit (texte libre, lisible), remplace l'usage actuel de `log.add("synth", ...)`.
  - `LogOutput.add_detail(entry: LogEntry)` : sérialise l'entrée via `csv.writer` (délimiteur `#`, comme aujourd'hui, mais avec échappement automatique si `#` apparaît dans une donnée — impossible à la main avec le join actuel) au lieu de recevoir une chaîne déjà formatée.
  - Callback optionnel `on_message(fichier_log, payload)` déclenché par les deux méthodes ci-dessus (`payload` = `str` pour "synth", `LogEntry` pour "detail") — c'est le point d'entrée pour `LogPanel` côté GUI.
  - **Décision actée (Phase 2)** : `LogOutput.__init__` gagne un paramètre optionnel `destination_folder=None`. S'il est fourni (cas GUI, cf. Phase 2 § "Options de correction"), les 2 fichiers de log sont calculés en `destination_folder / "LOG" / self.file_synth_log_name` (et `..._detail_log_name`) au lieu de `file_path.parent / ...` — un sous-dossier `LOG/` unique à la racine du dossier de destination choisi par l'analyste, partagé par tous les fichiers/groupes traités dans le run (chaque fichier y garde ses 2 logs distingués par le préfixe `<stem>_`). `None` par défaut préserve le comportement actuel (logs à côté du fichier source), ex. pour un futur usage hors GUI.
- **`core/process.py`** : `correct_end_lines()` et `correct_extra_separator()` construisent un `LogEntry` (au lieu d'une f-string) et appellent `self.log.add_detail(entry)`. Les futures `correct_special_characters()`/`correct_eof_character()` (ci-dessous) suivent le même modèle dès leur écriture.
- **`core/file_service.py`** : la ligne d'entête journalisée dans `open()` (`log.add("detail", f"0##Entête du fichier#{file_list[0]}")`) devient `log.add_detail(LogEntry(line_no=0, error_type="", description="Entête du fichier", original_line=file_list[0]))`.
- **Ne remplace pas** `DCleanerError`/le résumé par lot (`GroupResult`/`FileResult`, cf. "Gestion des erreurs par lot") : `LogEntry` documente une anomalie *au sein* d'un fichier traité avec succès (une ligne corrigée), alors que `DCleanerError` documente l'échec complet du traitement d'un fichier/groupe — deux niveaux différents, pas à fusionner.

### Nouvelle correction — Caractères spéciaux

Troisième option de correction, en plus des sauts de ligne et des séparateurs en trop : remplacer ou supprimer certains caractères "à problème" habituellement présents dans les exports CSV/SAP (guillemets typographiques, espaces insécables, tirets longs, caractères de contrôle...).

- **`core/process.py`** : `correct_special_characters(file_list: list[str], separator: str) -> list[str]`, même structure que `correct_end_lines`/`correct_extra_separator` — parcourt chaque ligne, applique `SPECIAL_CHARACTERS_MAP`, journalise chaque ligne modifiée en `log.add_detail(LogEntry(...))` (numéro de ligne, caractère(s) trouvé(s), ligne originale) et un compteur en `log.add_synth(...)`, met à jour `self.is_modified` si au moins une substitution a eu lieu.
- **Garde-fou :** avant d'appliquer la table, retirer de la correction (pour ce run) toute entrée dont la clé correspond au `separator` couramment utilisé — pour ne jamais altérer le séparateur lui-même en le confondant avec un caractère à corriger.
- **Table de correspondance par défaut** (`SPECIAL_CHARACTERS_MAP`, dans `core/process.py`) — **proposition à valider/ajuster**, pas encore confirmée par l'usage réel :

  | Catégorie | Caractère(s) | Remplacement |
  |---|---|---|
  | Guillemets typographiques simples | `’` `‘` | `'` |
  | Guillemets typographiques doubles | `“` `”` | `"` |
  | Tirets longs | `–` (en dash) `—` (em dash) | `-` |
  | Points de suspension | `…` | `...` |
  | Espace insécable | `\xa0`, ` ` (espace fine insécable) | espace normal ` ` |
  | BOM (marqueur d'ordre d'octets) | `﻿` | supprimé (chaîne vide) |
  | Séparateurs de ligne/paragraphe Unicode | ` `, ` ` | supprimé |
  | Caractères de contrôle | `\x00`-`\x08`, `\x0B`, `\x0C`, `\x0E`-`\x19`, `\x1B`-`\x1F` (hors `\t`/`\n`/`\r`, déjà gérés par `correct_end_lines` ; hors `\x1A`, qui a sa propre correction, voir plus bas) | supprimé |

- **GUI (`widgets/options_panel.py`)** : `QCheckBox` "Corriger caractères spéciaux", indépendante des autres cases — pas de sélection de colonne nécessaire (s'applique à toute la ligne).
- **Ordre dans le pipeline :** après `correct_end_lines` (pour ne pas perturber le comptage de séparateurs par ligne qui sert à recoller les sauts de ligne), avant ou après `correct_extra_separator` indifféremment tant que le garde-fou séparateur est respecté.

### Nouvelle correction — Caractère de fin de fichier

Quatrième option de correction, **distincte** de "Corriger caractères spéciaux" (correction demandée séparément, pour que l'analyste puisse l'activer/désactiver indépendamment des autres) : retirer un caractère de fin de fichier (EOF) trouvé en milieu de fichier.

- **`core/process.py`** : `correct_eof_character(file_list: list[str]) -> list[str]`. **Implémenté.**
  - Caractères visés (`Process.EOF_CHARACTERS`) : `\x1A` (`Ctrl+Z` / `SUB`, marqueur de fin de fichier historique DOS/Windows) **et** `\x04` (`EOT`) — décision actée pour couvrir aussi des exports issus d'autres systèmes que Windows/SAP, tranchant l'hypothèse initialement laissée ouverte ici.
  - Règle : si l'un de ces caractères apparaît **avant** la toute dernière position du fichier (i.e. n'est pas le tout dernier caractère de la toute dernière ligne, en ignorant un éventuel `\n` final), il est supprimé et journalisé (`log.add_detail(LogEntry(...))`, type d'erreur "caractère de fin de fichier en milieu de fichier", avec le numéro de ligne concerné) — car laissé en place, il ferait croire à tort à certains lecteurs de texte que le fichier s'arrête là, tronquant les données qui suivent.
  - S'il apparaît en toute dernière position du fichier (fin légitime), il est laissé tel quel, sans correction ni entrée de log — y compris si un autre caractère EOF apparaît par ailleurs plus tôt sur cette même dernière ligne (ce second cas est alors supprimé et journalisé normalement).
  - Implémentation nécessairement dédiée (pas une entrée de `SPECIAL_CHARACTERS_MAP`, qui s'applique ligne par ligne sans notion de position globale) : `correct_eof_character()` a besoin de connaître l'index de la dernière ligne/dernier caractère du `file_list`.
  - Met à jour `self.is_modified` et le compteur `log.add_synth(...)` si au moins une occurrence a été retirée, sur le même modèle que les trois autres corrections ; journalise via la nouvelle interface (`add_detail`/`add_synth`), comme `correct_special_characters()`.
- **GUI (`widgets/options_panel.py`)** : 4ᵉ `QCheckBox` "Retirer le caractère de fin de fichier en milieu de fichier", indépendante des trois autres.
- **Ordre dans le pipeline :** peut s'exécuter à tout moment indépendamment des trois autres corrections (n'interagit ni avec le séparateur ni avec le comptage de colonnes) — par simplicité, en dernier, juste avant `file_service.write()`.

### Phase 2 — Application GUI (PySide6)

**Décision actée : une seule page, pas un enchaînement d'écrans/wizard.** `main_window.py` affiche toutes les sections de paramètres ensemble ; un bouton **"Lancer"** déclenche le traitement, verrouille ces sections (lecture seule tant que ça tourne), et fait apparaître en dessous une zone de progression/résultats avec un bouton **"Arrêt"**. Mockup visuel (état initial + état verrouillé pendant le traitement) : `Documentation/DCleaner_GUI_Mockup.pptx`.

**Sections de paramètres** (visibles et éditables ensemble, avant de cliquer sur "Lancer") :

1. **Sélection de fichier** (`widgets/file_picker.py`) : bouton "Parcourir" (`QFileDialog.getOpenFileName`) + glisser-déposer, affiche taille/nom, valide l'existence (réutilise `file_service`).
2. **Détection & aperçu séparateur** (`widgets/preview_table.py`) : appelle `core.process.detect_separator`, affiche le séparateur détecté dans un `QComboBox` éditable (séparateurs courants + saisie libre), aperçu des 5 premières lignes dans un `QTableView` (réutilise `show_first_line` adapté).
3. **Options de correction** (`widgets/options_panel.py`) : quatre `QCheckBox` ("Corriger sauts de ligne", "Corriger séparateurs en trop", "Corriger caractères spéciaux", "Retirer le caractère de fin de fichier en milieu de fichier"), la 2e active un `QComboBox` peuplé depuis les colonnes du header détecté (remplace `user_answer_extra_separator` interactif de `input.py:63-118`) ; + **dossier de destination** (`QFileDialog.getExistingDirectory`) — un seul choix pour tout le run, y compris s'il y a plusieurs fichiers/groupes (Phase 2bis). Décision actée : les fichiers corrigés ne sont **plus** écrits à côté du fichier source par défaut, l'analyste choisit toujours explicitement où ; côté `core/`, `FileService.path_file_result(destination_folder=None)` accepte désormais ce dossier en paramètre optionnel (au lieu de toujours dériver `self.file_path.parent`), le crée s'il n'existe pas encore — **implémenté et validé côté `core/`**, en avance sur le reste de la Phase 2 (il ne reste que le widget `QFileDialog.getExistingDirectory` à câbler dessus).
   - **Sous-dossier `LOG/`** : à l'intérieur du dossier de destination choisi, le programme crée un sous-dossier `LOG/` qui reçoit `_Log_Synthèse.txt` et `_Log_Detail.csv` de chaque fichier traité — les fichiers corrigés eux-mêmes restent directement à la racine du dossier de destination, pas dans `LOG/`. Un seul `LOG/` partagé pour tout le run (tous les fichiers/groupes y écrivent chacun leurs 2 logs, distingués par le préfixe `<stem>_` déjà en place). `LogOutput.__init__(file_path, destination_folder=None, on_message=None)` accepte ce même dossier optionnel et calcule `destination_folder / "LOG" / self.file_synth_log_name` (et `..._detail...`), en créant `LOG/` si besoin — **implémenté et validé côté `core/`**, comme ci-dessus.
   - **Tooltip par correction** : chaque `QCheckBox` porte une icône "?" à côté (`QToolButton` plat ou `QLabel` avec `setToolTip()`) expliquant en une phrase ce que fait la correction. Textes actés :
     - *Corriger les sauts de ligne* : « Recolle les lignes coupées par un saut de ligne intempestif à l'intérieur d'un champ, en comparant le nombre de séparateurs à celui de l'entête. »
     - *Corriger les séparateurs en trop* : « Recolle, dans la colonne choisie, les séparateurs en trop d'une ligne qui en contient plus que l'entête. »
     - *Corriger les caractères spéciaux* : « Remplace ou supprime : ‘ ’ “ ” – — … \xA0 \uFEFF \u2028 \u2029 \x00-\x1F (hors \t \n \r \x1A) — jamais le séparateur du fichier. » — liste des caractères eux-mêmes (pas leurs noms), synchronisée avec `Process.SPECIAL_CHARACTERS_MAP` (`core/process.py`) ; si la table change, mettre à jour ce texte en même temps (sinon la GUI mentira sur ce qu'elle corrige).
 
 ) — jamais le séparateur du fichier. » — liste des caractères eux-mêmes (pas leurs noms), synchronisée avec `Process.SPECIAL_CHARACTERS_MAP` (`core/process.py`) ; si la table change, mettre à jour ce texte en même temps (sinon la GUI mentira sur ce qu'elle corrige).
     - *Retirer le caractère de fin de fichier en milieu de fichier* : « Retire un marqueur de fin de fichier (Ctrl+Z ou EOT) trouvé avant la toute fin réelle du fichier ; celui qui termine légitimement le fichier est conservé. »

**Bouton "Lancer"** : désactive (lecture seule) les 3 sections ci-dessus le temps du traitement, et démarre `workers.py` en arrière-plan.

**Exécution en arrière-plan** (`workers.py`) : `QThread`/`QRunnable` qui exécute `file_service.open()` → `process.correct_end_lines()`/`correct_special_characters()`/`correct_extra_separator()`/`correct_eof_character()` → puis, **seulement si `process.get_modified()` est `True`**, `file_service.write()` vers le dossier de destination choisi. Émet des signaux `progress`, `log_message`, `finished(result)`, `error(exception)`, `cancelled()`. Essentiel car le fichier est chargé entièrement en mémoire (limite déjà documentée dans `README.md:70-71`) — sans thread dédié, l'UI freeze sur les gros fichiers.
- **Barre de progression** : le worker instancie `FileService`/`Process` avec `on_progress=self._on_progress` (callback déjà supporté côté `core/`, voir Phase 1 § "Callback de progression"). Il connaît le nombre total d'étapes qu'il va enchaîner (fixe + nombre de cases cochées parmi les 4 corrections) ; à chaque `on_progress(nom_etape, execution_time)` reçu, il incrémente son compteur d'étapes et émet le signal Qt `progress(étape_courante, total_étapes, nom_etape)` vers une `QProgressBar` (zone qui apparaît sous les sections de paramètres, une fois "Lancer" cliqué). `execution_time=None` (étape qui démarre) sert à la fois à afficher le libellé de l'étape en cours et de point de contrôle pour l'annulation (voir bouton "Arrêt" ci-dessous).
- **Écrire seulement si modifié** : `Process.is_modified`/`get_modified()` existe déjà (mis à jour par chaque `correct_*`). Si aucune correction n'a rien changé, `file_service.write()` n'est pas appelé — le fichier de destination n'est tout simplement pas créé pour ce fichier source — et `log.add_synth(...)` note explicitement "Aucune correction nécessaire pour ce fichier" à la place. Distinct d'une erreur : c'est un succès sans modification, pas un échec (voir statut "Non modifié" dans le résumé final, § Phase 2bis ci-dessous).

**Bouton "Arrêt"** (apparaît à côté de la barre de progression pendant l'exécution) : appelle `worker.requestInterruption()` (mécanisme standard `QThread`). Le worker vérifie `isInterruptionRequested()` à chaque `on_progress(nom_etape, execution_time=None)` (donc au tout début de chaque étape/chaque fichier de la boucle multi-fichiers) — **granularité à la prochaine étape**, pas une interruption instantanée au milieu d'une correction en cours. Décision actée sur la portée : l'arrêt annule **tout le traitement restant**, pas seulement le fichier/groupe en cours — pour du multi-fichiers (Phase 2bis), les éléments non encore terminés ne sont pas traités du tout. Aucun rollback des éléments déjà terminés avant le clic (leurs fichiers corrigés/logs restent sur disque tels quels — la nature du pipeline, qui n'écrit qu'à la toute fin de chaque élément, garantit qu'aucun fichier partiel/corrompu n'a pu être produit pour l'élément interrompu). À la confirmation de l'arrêt (signal `cancelled()`) : la page **revient à son état initial** — les 3 sections de paramètres redeviennent éditables (valeurs conservées telles que saisies, pas réinitialisées à vide), la zone de progression/résultats est masquée, le bouton "Lancer" redevient disponible pour un nouveau run.

**Résultats** (même page, zone de progression qui se transforme en résumé une fois le traitement terminé — pas un écran séparé) : résumé final (lignes/colonnes avant/après, nb corrections), boutons pour ouvrir les 2 logs (`_Log_Synthèse.txt` et `_Log_Detail.csv`, situés dans `<destination>/LOG/`) — **pas** de bouton pour ouvrir le fichier corrigé lui-même (décision actée ; l'analyste le retrouve à la racine du dossier de destination, et certains fichiers n'en ont de toute façon pas si aucune correction n'était nécessaire). En cas de `DCleanerError` reçue via le signal `error(exception)` de `workers.py` : `QMessageBox.critical` avec un titre neutre ("Le traitement n'a pas pu aboutir"), le `message` de l'exception dans le corps, et le `suggestion` mis en évidence (ex. en gras ou dans un encadré "Comment corriger") — remplace les `input("Appuyer sur une touche...")` + `exit()` bloquants et évite toute trace Python brute affichée à l'utilisateur. Une fois le résumé affiché (succès, arrêt ou échec), les sections de paramètres redeviennent éditables et "Lancer" redevient disponible, comme pour l'arrêt manuel.

### Phase 3 — Tests

- `tests/test_process.py` : tests unitaires sur `detect_separator`, `correct_end_lines`, `correct_extra_separator`, `correct_special_characters` (y compris le garde-fou séparateur), `correct_eof_character` (y compris le cas où `\x1A` est légitimement en toute fin de fichier, non corrigé) maintenant que ces fonctions sont pures (pas de tests existants actuellement — les `input()` en plein milieu du code empêchaient de tester `find_separator`).
- `tests/test_file_service.py` : tests sur le fallback d'encodage et la gestion des exceptions (fichier verrouillé, encodage non supporté).

### Phase 4 — Dépendances & packaging

- `requirements.txt` (nouveau) : `PySide6`, `chardet` (ou `charset-normalizer`), `pytest` (dev).
- Mettre à jour `README.md` : instructions de lancement GUI (`python -m dcleaner.gui.app`) ; le script console (`app.py`) est retiré, plus documenté comme point d'entrée.
- Noter en fin de plan (hors scope immédiat, à discuter séparément) : packaging PyInstaller en `.exe` pour déploiement sur la VM sans dépendre d'un environnement Python pré-configuré chez les analystes.

## Vérification

- GUI : lancer `python -m dcleaner.gui.app`, dérouler le flux complet (sélection fichier → aperçu → options → exécution → résultats) sur un petit fichier puis un fichier volumineux pour vérifier que l'UI reste réactive (thread dédié) et que les logs `_Log_Synthèse.txt`/`_Log_Detail.csv` générés sont cohérents avec ceux produits par l'ancien script console (`app.py`), avant son retrait.
- `pytest tests/` : valider les nouveaux tests unitaires sur `core/process.py` et `core/file_service.py`.

---

## Évolution future — Sélection multi-fichiers avec regroupement/concaténation

**Statut : approuvé pour implémentation (itération après la Phase 2 du plan initial).**

### Besoin

L'analyste sélectionne plusieurs fichiers en une fois (ex. exports SAP fractionnés : `BKPF_1`, `BKPF_2`, `BSEG_1`, `BSEG_2`), les regroupe par "famille" logique (tous les `BKPF_*` ensemble, tous les `BSEG_*` ensemble), et l'outil concatène chaque groupe en un seul fichier avant (ou à la place) du pipeline de nettoyage existant.

### Principe retenu : regroupement manuel et optionnel (pas d'auto-détection imposée)

Décision : pas de regroupement automatique par préfixe imposé comme flux principal. L'analyste sélectionne ses fichiers, puis crée lui-même des groupes **en option** — un fichier non affecté à un groupe continue simplement son chemin dans le pipeline existant, seul et sans concaténation. Créer un groupe est une action explicite, pas un comportement par défaut.

### Revue de compatibilité — `core/exceptions.py` / `core/file_service.py` (Phase 1) face au multi-fichiers

Audit effectué après approbation du multi-fichiers, pour vérifier que les deux modules déjà implémentés en Phase 1 supportent le pattern "boucle indépendante + capture par élément" acté ci-dessus.

- **`core/exceptions.py` : ✅ compatible tel quel, aucune modification nécessaire.** Les 6 exceptions lèvent toujours (`raise`), jamais de `print()+exit()` — elles s'intègrent directement au `try/except DCleanerError` par élément de la future boucle. `HeaderMismatchError` existe déjà avec les champs (`group`, `file`, `column`) nécessaires à `concatenate_group()` et au résumé final par élément.
- **`core/file_service.py` : ✅ compatible tel quel, aucun blocage réel.**
  - `FileService(chemin)` lève `FileNotFoundErrorCustom` dès la construction : dans la boucle multi-fichiers, il suffit d'entourer chaque `FileService(chemin)` d'un `try/except DCleanerError` pour que "continuer avec les suivants" fonctionne, sans rien changer au module.
  - **Correction par rapport à une première analyse (erronée) :** `FileService.open(self, separator, log)` exige un `separator`, et l'ordre acté est *sélection → création groupes → `concatenate_group` → `detect_separator` → nettoyage* — d'où l'hypothèse initiale que `concatenate_group()` ne pourrait pas obtenir de séparateur avant d'appeler `open()`. Cette hypothèse est fausse : `detect_separator()` (`process.py`) est une détection **purement automatique** (comptage de caractères sur le header, aucune saisie utilisateur requise, cf. discussion ci-dessus). Rien n'empêche donc `concatenate_group()` d'appeler `process.detect_separator(file_path)` pour **chaque fichier du groupe**, automatiquement, puis de s'en servir à la fois pour comparer les headers (`HeaderMismatchError`) et pour appeler `file_service.open(separator, log)` tel qu'il existe déjà. Aucun refactor de `file_service.py` n'est donc nécessaire pour débloquer le multi-fichiers.
  - **Question tranchée :** que faire si les séparateurs auto-détectés diffèrent entre fichiers d'un même groupe (ex. fichier 1 → `;`, fichier 2 → `,`) ? Décision actée : **pas de blocage**. Chaque fichier affiché dans le tableau GUI de sélection multi-fichiers porte son propre champ texte "séparateur détecté", pré-rempli automatiquement mais éditable par l'analyste (voir écran GUI ci-dessous). L'analyste corrige lui-même si besoin ; s'il ne le fait pas, `concatenate_group()` concatène quand même, même si les séparateurs restent différents entre fichiers du groupe — aucune `HeaderMismatchError`/exception dédiée n'est levée pour ce seul motif.
  - **Question de log tranchée :** granularité résolue — un bloc par groupe listant chaque fichier source individuellement, voir "Format du résumé final" dans la section "Gestion des erreurs par lot" ci-dessous.

### Logique de conception envisagée

- **`core/concat_service.py`** (nouveau) :
  - `list_files_in_folder(folder_path: Path) -> list[Path]` : parcours récursif d'un dossier (`Path.rglob("*")`, filtré sur fichiers uniquement) pour lister tous les fichiers du dossier et de ses sous-dossiers. Ne filtre pas par extension par défaut (le programme actuel accepte déjà n'importe quel chemin, cf. `input.py:15-31`) — à revoir si des extensions non pertinentes (ex. `.xlsx`, `.zip`) posent problème en pratique.
  - `FileGroup` (dataclass) : `name: str`, `file_paths: list[Path]`. Simple structure créée à la demande de l'analyste — pas d'inférence automatique en MVP.
  - `create_group(name: str, file_paths: list[Path]) -> FileGroup` : validation minimale (au moins 2 fichiers, nom non vide/unique parmi les groupes déjà créés).
  - `concatenate_group(group: FileGroup, separators: dict[Path, str]) -> list[str]` : `separators` vient du champ éditable par fichier de l'écran GUI (pré-rempli par `process.detect_separator(file_path)`, corrigible par l'analyste). Pour chaque fichier du groupe, appelle `file_service.open(separators[file_path], log)` (fallback encodage déjà géré) — concatène ensuite les fichiers, l'en-tête n'étant conservé que depuis le premier fichier, les lignes d'en-tête des fichiers suivants étant ignorées. Aucune vérification que `separators` soit identique pour tous les fichiers du groupe : la concaténation a lieu même si les séparateurs diffèrent (décision actée ci-dessus).
  - Validation avant concaténation : comparer le header (nombre de colonnes + noms, chacun découpé avec son propre séparateur) de chaque fichier du groupe au premier ; lever `HeaderMismatchError` si incompatibilité de structure (colonnes). Ne compare pas les séparateurs entre eux (non bloquant, voir ci-dessus).
  - Le résultat de `concatenate_group` (une `list[str]` en mémoire, même format que `file_service.open()`) s'enchaîne directement dans le pipeline existant (`process.detect_separator`, `correct_end_lines`, `correct_extra_separator`), sans dupliquer la logique de nettoyage : la concaténation est une étape *en amont* du pipeline actuel, pas un pipeline parallèle.

- **GUI** : nouvel écran avant la "Sélection de fichier" unique du plan initial :
  - Sélection multiple via `QFileDialog.getOpenFileNames`, tous les fichiers apparaissent d'abord comme des entrées indépendantes (colonne "Groupe" vide).
  - Chaque ligne du tableau porte une colonne "Séparateur" : champ texte pré-rempli automatiquement via `process.detect_separator(file_path)` dès l'ajout du fichier, mais librement éditable par l'analyste s'il veut le corriger. Aucune confirmation bloquante n'est demandée — c'est une valeur par défaut modifiable, pas une question O/N.
  - Bouton supplémentaire "Ajouter un dossier" (`QFileDialog.getExistingDirectory`) : appelle `list_files_in_folder` pour ajouter récursivement tous les fichiers du dossier et de ses sous-dossiers au tableau, au même titre qu'un ajout fichier par fichier. Le scan s'exécute en arrière-plan (`workers.py`) si le dossier est volumineux, pour ne pas geler l'UI le temps du parcours récursif.
  - Dédoublonnage : si un même chemin de fichier est ajouté deux fois (ex. sélection individuelle puis via un dossier qui le contient), il n'apparaît qu'une fois dans le tableau.
  - Le glisser-déposer (drag&drop) accepte aussi bien des fichiers que des dossiers, avec le même traitement récursif pour ces derniers.
  - L'analyste sélectionne plusieurs lignes dans le tableau (`QTableWidget`) et clique sur "Créer un groupe" : une boîte de dialogue demande un nom de groupe, les fichiers sélectionnés sont alors marqués avec ce nom dans la colonne "Groupe". Possibilité de dissoudre un groupe, réaffecter un fichier à un autre groupe, ou le laisser hors groupe.
  - Les fichiers restés hors groupe suivent le pipeline existant individuellement, sans étape de concaténation.
  - Bouton "Continuer" : pour chaque groupe créé, exécute `concatenate_group` (en arrière-plan via `workers.py`, même pattern que le pipeline de nettoyage) puis enchaîne le résultat dans les écrans existants (aperçu séparateur → options → exécution → résultats) ; les fichiers hors groupe y entrent directement sans passer par `concatenate_group`.
  - En cas de `HeaderMismatchError` : afficher clairement quel fichier diverge et sur quelle colonne, pour que l'analyste corrige la composition du groupe plutôt que de bloquer sans explication.

### Gestion des erreurs par lot (multi-groupes/fichiers)

Le pattern actuel (Phase 2 du plan initial) suppose un seul fichier par exécution : un unique signal `error(exception)` par run de `workers.py`. Ce pattern ne suffit plus dès qu'il y a plusieurs groupes/fichiers à traiter en une fois — une erreur sur un groupe ne doit pas empêcher le traitement des autres. Règles actées :

- **Traitement indépendant, en boucle.** Chaque groupe créé et chaque fichier resté hors groupe est traité comme un élément séparé de la boucle (`concatenate_group` → `detect_separator` → nettoyage → `write`) : le résultat de l'un n'a aucune incidence sur le déroulement des autres.
- **Pas de `raise` qui casse la boucle.** Toute `DCleanerError` levée pendant le traitement d'un élément (`HeaderMismatchError` à la concaténation, `UnsupportedEncodingError`/`FilePermissionError`/`EmptyFileError`/`ColumnNotFoundError` pendant le pipeline) est capturée localement à cet élément, jamais laissée remonter et interrompre la boucle globale.
- **On continue avec les suivants.** Après capture d'une erreur sur un élément, la boucle passe immédiatement à l'élément suivant plutôt que de s'arrêter.
- **Résumé final, pas de message bloquant unique.** En fin de boucle, un récapitulatif liste chaque groupe/fichier avec son statut (succès, ou échec + `message`/`suggestion` de l'exception capturée) — remplace le `QMessageBox.critical` unique et bloquant décrit en Phase 2 pour le cas mono-fichier, qui reste valable seulement pour les erreurs de configuration globales (ex. rien à traiter).

#### Format du résumé final (résout la question de granularité du log)

Décision actée : **un bloc par groupe** (un fichier resté hors groupe est traité comme un groupe à un seul élément), listant sous forme de tirets chaque fichier **en entrée** de ce groupe avec son nombre de lignes, sa taille, et son statut :

```
Groupe "BKPF"
  - BKPF_1.csv — 15 320 lignes, 2 450 KB — Corrigé
  - BKPF_2.csv — 8 210 lignes, 1 120 KB — Non validé
      Erreur : Le fichier n'a pas pu être lu car son encodage n'est pas reconnu.        [rouge, gras]
      Suggestion : Ouvrez le fichier dans un éditeur de texte (ex. Notepad++)           [jaune, gras]
                   et enregistrez-le en UTF-8, puis relancez le traitement.

Fichier "VENTES_2026.csv" (hors groupe)
  - VENTES_2026.csv — 42 100 lignes, 6 800 KB — Non modifié (aucune correction nécessaire)
```

- Nombre de lignes (`len(file_list)`) et taille (`os.path.getsize`) : déjà calculés aujourd'hui dans `file_service.open()` (actuellement écrits en une seule ligne de log par fichier lu) — réutilisés tels quels pour peupler chaque tiret plutôt qu'une ligne de texte brute.
- **Trois statuts possibles**, dérivés de ce qui existe déjà côté `core/` :
  - **"Corrigé"** = lecture/validation réussie (encodage/permission/vide/header OK) **et** `process.get_modified()` est `True` — au moins une correction a été appliquée, le fichier de destination a été écrit.
  - **"Non modifié (aucune correction nécessaire)"** = lecture/validation réussie mais `process.get_modified()` reste `False` — aucun fichier de destination écrit pour cet élément, c'est un succès, pas une erreur.
  - **"Non validé"** = la lecture a échoué (`DCleanerError` capturée : encodage/permission/vide) ou, s'il appartient à un groupe, son header diverge de celui du premier fichier du groupe (`HeaderMismatchError`).
- Une erreur qui n'est pas imputable à un fichier source précis (survenant après concaténation, ex. `ColumnNotFoundError` pendant `correct_extra_separator`, `FilePermissionError` à l'écriture du résultat) est affichée au niveau du bloc groupe entier plutôt que sur un tiret de fichier, avec le même style erreur/suggestion.
- Le message d'erreur (`err.message`) et la suggestion (`err.suggestion`) viennent directement des attributs de `DCleanerError` (`core/exceptions.py`) — aucune reformulation nécessaire, juste un routage vers le bon style.
- **La couleur/gras ne s'applique qu'aux rendus qui la supportent** — la structure de données du résumé (par groupe → par fichier → lignes/taille/statut/exception) est unique et partagée, seule la présentation diffère :
  - **GUI (`log_panel.py`)** : rendu réel en rouge gras (erreur) / jaune gras (suggestion), ex. `QTextEdit` en HTML ou `QTextCharFormat`.
  - **Log synthèse fichier (`_Log_Synthèse.txt`, `core/log_output.py`)** : un `.txt` brut ne porte pas de couleur — même contenu, avec des étiquettes explicites (`ERREUR :` / `SUGGESTION :`) à la place de la mise en forme.
- **Implémentation envisagée :** `workers.py` (ou un nouveau `batch_worker.py`) accumule les résultats dans une structure du type `list[GroupResult]`, où `GroupResult` porte `name: str`, `files: list[FileResult]` et `error: DCleanerError | None` (erreur de groupe, hors fichier précis) ; `FileResult` porte `path: Path`, `line_count: int`, `size_kb: float`, `error: DCleanerError | None`. Émis via un signal `finished(summary: list[GroupResult])` unique en fin de lot, plutôt qu'un signal `error` par élément qui casserait le fil.

### Décisions actées

- **Un fichier = un seul groupe.** `create_group`/l'affectation dans le tableau doit empêcher qu'un fichier déjà membre d'un groupe soit ajouté à un autre (le retirer d'abord de son groupe actuel avant réaffectation). À valider côté `FileGroup`/UI : un fichier sélectionné pour un nouveau groupe alors qu'il appartient déjà à un groupe doit soit être refusé avec message, soit être automatiquement retiré de l'ancien groupe (à trancher au moment de l'implémentation, mais l'un des deux, jamais une appartenance multiple).
- **Nettoyage après concaténation uniquement.** Le pipeline `correct_end_lines`/`correct_extra_separator` s'exécute sur le résultat de `concatenate_group`, jamais fichier par fichier avant assemblage — confirme l'ordre : sélection → création groupes → `concatenate_group` → `detect_separator` → nettoyage.
- **Séparateur éditable par fichier, jamais bloquant.** Dans l'écran de sélection multi-fichiers, chaque fichier a son propre champ "séparateur", pré-rempli par `detect_separator()` mais librement modifiable par l'analyste. La concaténation d'un groupe a lieu même si les séparateurs restent différents entre ses fichiers — aucune validation ne bloque ce cas, contrairement à `HeaderMismatchError` qui reste bloquante pour une divergence de structure de colonnes.
- **Détection automatique conservée, mais optionnelle et validée par l'utilisateur.** Bouton dédié "Détecter les groupes automatiquement" dans l'écran de sélection multi-fichiers :
  - Déclenche `suggest_groups_by_prefix(file_paths: list[Path]) -> dict[str, list[Path]]` (regroupement par préfixe commun, ex. `BKPF_1`/`BKPF_2` → `BKPF`).
  - Les suggestions pré-remplissent la colonne "Groupe" du tableau **sans rien valider automatiquement** — l'analyste doit explicitement confirmer (ex. bouton "Valider les groupes suggérés") avant que ces groupes soient pris en compte pour la concaténation. Reste éditable/annulable comme un groupe créé manuellement.
  - N'écrase pas les groupes déjà créés manuellement par l'analyste au moment du clic.
