# Explication du code — Migration GUI

Ce fichier donne une vue d'ensemble de la structure du code au fur et à mesure de la migration : un résumé par fichier (rôle, ce qu'il remplace) et un tableau par classe/fonction (paramètres, rôle technique), sans dupliquer les commentaires détaillés déjà présents dans le code — pour ceux-ci, se référer directement au fichier source. Mis à jour à chaque tâche cochée dans [TACHES_MIGRATION_GUI.md](TACHES_MIGRATION_GUI.md).

---

## Structure du projet (avancement)

```
dcleaner/
  core/
    exceptions.py      [x] fait
    encoding.py         [x] fait (nouveau, pas dans le plan initial — extrait de file_service.py)
    file_service.py      [x] fait (remplace input.py)
    process.py             [x] fait — les 6 méthodes prévues sont écrites (detect_separator, show_first_line,
                                  correct_end_lines, correct_extra_separator, correct_special_characters, correct_eof_character)
    log_output.py            [x] fait (remplace LogOutput.py)
    decorator.py               [x] fait (reprend decorator.py, ajoute le callback on_progress)
  gui/                          [ ] à faire — Phase 2 (aucun CLI : abandonné en cours de route)
```

**Phase 1 (`core/`) terminée** : les 6 modules prévus sont tous écrits ; `dcleaner/core/` n'a plus aucune dépendance vers les fichiers racine (dernier import croisé fermé : `file_service.py`/`process.py` importaient encore `decorator.py` à la racine, ils importent désormais `dcleaner/core/decorator.py`).

**Incohérence résorbée** : `file_service.py` et `process.py` (`detect_separator`, `correct_end_lines`, `correct_extra_separator`) appelaient l'ancienne interface `self.log.add("synth"/"detail", f"...")` ; ils utilisent désormais tous `add_synth(text)`/`add_detail(LogEntry(...))`, comme `correct_special_characters()`/`correct_eof_character()`. `log_output.py` n'a donc plus qu'une seule interface appelante dans tout `dcleaner/core/`.

---

## Phase 1 — `core/`

### `dcleaner/core/exceptions.py` — fait

**Remplace** : les `exit()` de `input.py:26-31, 139-144, 161-165` (affichage + arrêt brutal du programme, incompatible avec une GUI).

**Rôle** : porter chaque erreur métier comme un objet (`message` + `suggestion`) plutôt que comme un arrêt console, pour que la GUI puisse l'afficher à sa façon (bloc rouge gras / jaune gras, cf. plan).

**Base** — `DCleanerError(Exception)` : stocke `self.message`/`self.suggestion`, puis `super().__init__(f"{message} {suggestion}")` remonte à `Exception.__init__` (natif Python) pour construire l'attribut standard `args`.

**Architecture : une classe mère, un seul point d'affichage**

```
                Exception (native Python)
                     ▲
                     │
              DCleanerError            ← classe mère : porte message + suggestion
                     ▲
       ┌──────┬──────┼──────┬──────┬──────┐
       │      │      │      │      │      │
FileNotFound  Unsupported  FilePermission  ColumnNotFound  EmptyFile  HeaderMismatch
ErrorCustom   EncodingError    Error            Error        Error       Error
```

`DCleanerError` ne sait rien du contexte métier (pas de notion de "fichier" ou de "colonne") : elle sait seulement stocker un `message` et une `suggestion`. Chaque exception concrète (les 6 feuilles de l'arbre) hérite de `DCleanerError` et ne fait que **traduire un cas métier précis** en `message`/`suggestion`, avant de renvoyer la main à sa classe mère :

```python
class ColumnNotFoundError(DCleanerError):        # hérite de DCleanerError
    def __init__(self, column, available_columns):
        super().__init__(                         # appelle DCleanerError.__init__(...)
            message=f"La colonne '{column}' ...",
            suggestion=f"Vérifiez l'orthographe ...",
        )
```

Ce `super().__init__(...)` est l'appel clé : c'est lui qui fait que **toute la logique de stockage vit à un seul endroit** (dans `DCleanerError`), jamais dupliquée dans les 6 sous-classes. Conséquence pratique pour l'affichage : peu importe laquelle des 6 exceptions est levée, l'appelant (GUI) peut les attraper **toutes en une seule fois** via `except DCleanerError as err`, et afficher `err.message` puis `err.suggestion` sans savoir de quelle exception précise il s'agit.

**Exceptions concrètes** (toutes héritent de `DCleanerError`, construisent `message`/`suggestion` par f-string puis appellent `super().__init__(...)`) :

| Classe | Paramètres | Ce que représentent les paramètres | Remplace / origine |
|---|---|---|---|
| `FileNotFoundErrorCustom` | `path` | chemin sélectionné par l'utilisateur (QFileDialog/glisser-déposer côté GUI) | `input.py:26-31` |
| `UnsupportedEncodingError` | `path` | fichier dont la lecture échoue sur tous les encodages candidats (`chardet` + repli) | `input.py:139-144` |
| `FilePermissionError` | `path` | fichier de sortie (résultat ou log) verrouillé par l'OS à l'écriture (ex. ouvert dans Excel) | `input.py:161-165`, `LogOutput.py:26-29,33-36` |
| `ColumnNotFoundError` | `column`, `available_columns` | colonne demandée par l'utilisateur + colonnes réelles du header (`header.split(separator)`) | anticipe le `ValueError` de `list.index()` dans `process.py:233` |
| `EmptyFileError` | `path` | fichier dont `readlines()` ne renvoie aucune ligne de données | nouveau cas, non géré avant |
| `HeaderMismatchError` | `group`, `file`, `column` | groupe de fichiers, fichier fautif, colonne où porte la divergence de structure | nouveau, prévu pour `core/concat_service.py` (évolution future, non implémentée) |

**Statut d'intégration** : les 5 premières sont maintenant réellement levées — `FileNotFoundErrorCustom`/`UnsupportedEncodingError`/`EmptyFileError`/`FilePermissionError` par `file_service.py`, `ColumnNotFoundError` par `process.py`, `FilePermissionError` aussi par `log_output.py`. Seule `HeaderMismatchError` reste déclarée mais jamais levée — elle attend `core/concat_service.py` (Phase 2bis, non commencée).

---

### `dcleaner/core/encoding.py` — fait

**Remplace** : le fallback UTF-8 puis ISO-8859-1 codé en dur qui existait en double dans `input.py:126-144` (lecture complète) et `process.py:31-41` (lecture du header seul).

**Rôle** : point unique de détection d'encodage, pour que `file_service.py` et `process.py` décodent toujours un même fichier de la même façon (évite une divergence si l'un utilisait `chardet` et l'autre non — bug identifié et corrigé en cours de route, voir `PLAN_MIGRATION_GUI.md` § "Revue de compatibilité").

**Non prévu dans le plan initial** : ce fichier n'existait pas dans la structure de dossiers d'origine (`file_service.py` seul portait la logique `chardet`) ; extrait ici après coup pour être réutilisable par `process.py` sans duplication.

| Fonction | Paramètres | Rôle technique |
|---|---|---|
| `detect_encoding_candidates(file_path)` | `file_path` : chemin du fichier à analyser | Lit un échantillon de 32 Ko (`SAMPLE_SIZE`), appelle `chardet.detect()`. Si la confiance dépasse `CONFIDENCE_THRESHOLD` (0.6), retourne `[encodage_détecté, "utf8", "ISO-8859-1"]` (dédupliqué) ; sinon `["utf8", "ISO-8859-1"]`. Ne lève rien elle-même — c'est l'appelant qui essaie chaque candidat dans l'ordre et lève `UnsupportedEncodingError` si tous échouent. |

---

### `dcleaner/core/file_service.py` — fait

**Remplace** : `input.py` (classe `Inputs`), sans les méthodes interactives (`user_answer_end_line`, `user_answer_extra_separator`, `define_file_path` version `input()`) — ces choix deviennent des widgets GUI.

**Rôle** : seul point d'accès disque pour le fichier source/résultat — validation du chemin, lecture en mémoire, écriture du résultat.

| Méthode | Paramètres | Rôle technique | Remplace / origine |
|---|---|---|---|
| `__init__` | `file_path` | Valide immédiatement le chemin via `_validate_file_path` (lève `FileNotFoundErrorCustom` à la construction, pas de vérification différée). | `input.py:19-31` (boucle `input()`/`exit()`) |
| `_validate_file_path` (static) | `file_path` | Convertit en `Path`, vérifie `os.path.exists`. | `input.py:22-31` |
| `path_file_result` | `destination_folder=None` | Calcule `<stem>_corrected<suffix>`. Si `destination_folder` est fourni, l'y place (créé si besoin) ; sinon même dossier que le fichier source (comportement historique). | `input.py:34-38`, étendu avec `destination_folder` |
| `open` | `separator`, `log` | Lit tout le fichier via `_read_lines()`, lève `EmptyFileError` si vide, journalise taille/colonnes/lignes en `log.add_synth(...)` et l'entête en `log.add_detail(LogEntry(line_no=0, error_type="", ...))`. | `input.py:121-152` |
| `_read_lines` (privée) | — | Essaie chaque encodage renvoyé par `encoding.detect_encoding_candidates()` dans l'ordre ; lève `UnsupportedEncodingError` si tous échouent. | remplace le fallback UTF-8/ISO-8859-1 en dur |
| `write` | `file_list`, `file_path_result`, `separator`, `log` | Écrit le résultat en UTF-8 ; lève `FilePermissionError` sur `PermissionError`. | `input.py:154-166` |

**Note** : `get_path()` existait dans une version précédente mais a été retirée — vérifié inutilisée nulle part (ni dans l'ancien `app.py`, ni dans le nouveau code), `process.py` reçoit `file_path` directement en paramètre plutôt que de le redemander à `FileService`.

**Testé manuellement** : pipeline complet (`test_manual_pipeline.py`, racine du dépôt) avec un `destination_folder` distinct du dossier source, non encore existant sur le disque — `path_file_result()` le crée et y écrit le fichier corrigé ; sans `destination_folder`, comportement historique inchangé (fichier corrigé à côté de la source).

---

### `dcleaner/core/process.py` — fait, les 6 fonctions prévues sont écrites

**Remplace** : `process.py` (classe `process`, minuscule), renommée `Process`. Logique de détection/correction conservée, toute interaction console retirée.

**Rôle** : détection du séparateur + 4 corrections indépendantes, toutes implémentées, appliquées à un `file_list` déjà chargé par `FileService.open()`.

| Méthode | Paramètres | Rôle technique | Remplace / origine |
|---|---|---|---|
| `__init__` | `file_path`, `log` | Stocke le chemin (déjà validé par `FileService`) et le log. | — |
| `detect_separator` | — | Compte `PRIORITY_SEPARATOR` (`"#|#"`) sur le header ; si absent, compte les `CANDIDATE_SEPARATORS` (`| , ; \t µ ù ~ # ¤`) et retient le plus fréquent. **Pure et automatique** : aucune confirmation utilisateur, contrairement à l'original. Journalise le séparateur retenu en `log.add_synth(...)`. | `find_separator()` (`process.py:19-104`), dont la confirmation `input()` (`process.py:57-101`) est retirée |
| `show_first_line` | `num_line` | Renvoie une `list[str]` des `num_line + 1` premières lignes via `_read_lines()`. | `show_first_line()`/`show_first_line_old()` (`process.py:107-148`), qui affichaient via `pprint()` |
| `_read_lines` (privée) | `count` | Même logique que `FileService._read_lines()` (essaie les candidats de `encoding.py`), mais ne lit que `count` lignes — pas tout le fichier. | fallback UTF-8/ISO-8859-1 en dur |
| `correct_end_lines` | `file_list`, `separator` | Recolle les lignes coupées par un saut de ligne intempestif (comparaison du nombre de séparateurs à celui du header). Logique inchangée, `print()` de debug retirés. Journalise chaque ligne recomposée en `log.add_detail(LogEntry(error_type="saut de ligne", ...))` et le compteur en `log.add_synth(...)`. | `process.py:154-220` |
| `correct_extra_separator` | `file_list`, `separator`, `col_txt` | Recolle les séparateurs en trop dans la colonne `col_txt`. `header_list.index(col_txt)` est maintenant protégé par `try/except ValueError` → `ColumnNotFoundError`. Le header (`file_list[0]`) est `rstrip("\n")` avant le `split(separator)` (corrigé — la dernière colonne était sinon nommée `"<col>\n"` en interne, ce qui empêchait `col_txt` de jamais matcher pour la dernière colonne du fichier). Journalise chaque ligne concernée en `log.add_detail(LogEntry(error_type="separateur en trop", ...))` et le compteur en `log.add_synth(...)`. | `process.py:224-257` (le `ValueError` non géré de `process.py:233`) |
| `correct_special_characters` | `file_list`, `separator` | Remplace/supprime les caractères de `SPECIAL_CHARACTERS_MAP` (guillemets typographiques, tirets longs, points de suspension, espaces insécables, BOM, séparateurs Unicode, caractères de contrôle) via `str.translate`. Garde-fou : `separator` est exclu de la table pour ce run avant application, pour ne jamais l'altérer. Journalise chaque ligne modifiée en `log.add_detail(LogEntry(...))` et le compteur en `log.add_synth(...)`. | nouveau (n'existait pas dans `process.py` à la racine) ; voir `PLAN_MIGRATION_GUI.md` § "Nouvelle correction — Caractères spéciaux" |
| `correct_eof_character` | `file_list` | Retire les caractères de `EOF_CHARACTERS` (`\x1A` Ctrl+Z, `\x04` EOT) trouvés en milieu de fichier, mais laisse intacte une occurrence exactement en toute dernière position du fichier (fin légitime) — y compris si un autre caractère EOF apparaît par ailleurs plus tôt sur cette même dernière ligne. Repère la position via l'index de la dernière ligne de `file_list` (implémentation dédiée, pas une entrée de `SPECIAL_CHARACTERS_MAP` qui n'a pas de notion de position globale). Journalise en `log.add_detail(LogEntry(...))`/`log.add_synth(...)`. | nouveau (n'existait pas dans `process.py` à la racine) ; voir `PLAN_MIGRATION_GUI.md` § "Nouvelle correction — Caractère de fin de fichier" |

**Note sur les logs** : toutes les méthodes de `Process` journalisent désormais via la même interface (`log.add_synth(text)`/`log.add_detail(LogEntry(...))`), tout comme `FileService.open()`/`write()`. L'ancienne interface (`self.log.add("synth"/"detail", f"...")`, chaînes `#`-jointes à la main) a été entièrement retirée de `dcleaner/core/` — incohérence résorbée.

**Testé manuellement** :
- `correct_special_characters` : substitution des guillemets/tirets/espace insécable/BOM/caractères de contrôle, garde-fou vérifié en passant un séparateur qui correspond à une clé de la table (reste intact), compteur et `LogEntry` corrects.
- `correct_eof_character` : `\x1A`/`\x04` retirés en milieu de fichier, marqueur légitime conservé en toute fin (avec et sans `\n` final), cas limite d'un marqueur légitime en fin de fichier cumulé à un marqueur parasite plus tôt sur la même dernière ligne, fichier sans aucun caractère EOF (aucune correction, aucune entrée de log).
- Bascule de l'interface de log : pipeline complet (`detect_separator` → `file_service.open` → `correct_end_lines` → `correct_extra_separator` → `file_service.write`) exécuté avec un faux `log` n'exposant **que** `add_synth`/`add_detail` (pas de `.add()`), pour prouver qu'aucun appel à l'ancienne interface ne subsiste.
- `correct_extra_separator` avec `col_txt` = dernière colonne du header (`sample_bseg.csv`, colonne `SGTXT`) : reproduit `ColumnNotFoundError` avant le correctif du `rstrip("\n")` ci-dessus, confirmé résolu après (séparateur en trop recollé correctement dans `SGTXT`).

---

### `dcleaner/core/log_output.py` — fait

**Remplace** : `LogOutput.py` (racine) — mêmes deux fichiers de sortie et même cycle de vie, mais journalisation structurée au lieu de chaînes construites à la main.

**Rôle** : écrit `<source>_Log_Synthèse.txt` (texte libre) et `<source>_Log_Detail.csv` (structuré) à côté du fichier source ; expose un callback pour l'affichage en direct côté GUI.

**`LogEntry`** (dataclass) — porte une ligne du log détail : `line_no: int`, `error_type: str` (vide pour une ligne de référence type entête), `description: str`, `original_line: str` (sans le `\n` final, géré par `csv.writer`).

| Méthode | Paramètres | Rôle technique | Remplace / origine |
|---|---|---|---|
| `__init__` | `file_path`, `destination_folder=None`, `on_message=None` | Calcule les noms des 2 fichiers de log. Si `destination_folder` est fourni, les place dans un sous-dossier `LOG/` à sa racine (créé si besoin) ; sinon même dossier que le fichier source (comportement historique). Stocke le callback optionnel. | `LogOutput.py:12-21`, étendu avec `destination_folder`/sous-dossier `LOG/` |
| `open` | — | Ouvre les 2 fichiers (encodage `utf16`), écrit l'en-tête synth + l'en-tête CSV du détail (`DETAIL_HEADER`) ; lève `FilePermissionError` si l'un des 2 fichiers est déjà ouvert ailleurs. | `LogOutput.py:23-46`, dont le `print()+input()+exit()` sur `PermissionError` |
| `add_synth` | `text` | Écrit `text` tel quel dans le log synthèse, déclenche `on_message("synth", text)`. | remplace `add(fichier_log="synth", row)` |
| `add_detail` | `entry: LogEntry` | Sérialise `entry` via `csv.writer` (délimiteur `#`, échappement automatique si `#` apparaît dans une donnée), déclenche `on_message("detail", entry)`. | remplace `add(fichier_log="detail", row)` construit à la main — `LogOutput.py:48-52` |
| `close` | — | Ferme les 2 fichiers. | `LogOutput.py:55-57` (inchangé) |

**Testé manuellement** : ouverture/écriture synth+detail, échappement CSV d'un champ contenant `#`, relecture round-trip via `csv.reader`, déclenchement du callback — tout fonctionne. Avec `destination_folder` fourni (`test_manual_pipeline.py`) : sous-dossier `LOG/` créé à sa racine (n'existait pas encore sur le disque) et les 2 logs y atterrissent bien, à côté (pas à l'intérieur) du fichier corrigé écrit par `FileService.path_file_result()` au même endroit.

---

### `dcleaner/core/decorator.py` — fait

**Remplace** : `decorator.py` (racine) — même mesure de temps par `print()`, inchangée ; `file_service.py`/`process.py` importent désormais cette version plutôt que celle de la racine, ce qui ferme la dernière dépendance de `dcleaner/core/` vers un fichier racine.

**Rôle** : décorateur `@timer(nom_etape)` appliqué à chaque méthode principale de `FileService`/`Process`, qui mesure et affiche son temps d'exécution, et notifie en plus un callback optionnel de progression pour la future GUI.

| Fonction | Paramètres | Rôle technique | Remplace / origine |
|---|---|---|---|
| `timer` | `nom_etape` | Décorateur factory : affiche `print()` du temps d'exécution (inchangé). Appelle en plus `on_progress(nom_etape, execution_time)` s'il existe sur l'instance décorée (`getattr(args[0], "on_progress", None)`, résolu à l'appel car `@timer` s'applique à la définition de la classe, sans instance disponible) — une première fois avant l'étape (`execution_time=None`), une seconde après (durée renseignée). | `decorator.py` (racine), inchangé pour la mesure de temps ; le callback `on_progress` est nouveau |

**`FileService`/`Process`** : gagnent chacun un paramètre optionnel `on_progress=None` au constructeur, stocké tel quel sur l'instance (`self.on_progress`) — `None` par défaut préserve le comportement actuel (seul le `print()` a lieu).

**Répartition avec la Phase 2** : `decorator.py` ne connaît pas le nombre total d'étapes du traitement (variable selon les cases cochées côté GUI) et ne calcule aucun pourcentage — c'est au futur `workers.py` de compter ses étapes et de convertir chaque événement reçu en avancement de sa barre de progression. Voir `PLAN_MIGRATION_GUI.md` § "Callback de progression — `core/decorator.py`".

**Testé manuellement** : callback déclenché exactement deux fois par étape décorée (`execution_time=None` puis la durée réelle), sur un pipeline complet (`detect_separator` → `file_service.open` → `correct_end_lines`) ; comportement inchangé (aucune erreur) quand `on_progress` n'est pas fourni.

---

## Décisions transverses

### Abandon du CLI

Le plan initial prévoyait un `cli.py` (Phase 2, remplaçant `app.py`) en parallèle de la GUI. **Décision actée en cours de route : pas de CLI dans ce projet.** `core/` reste découplé de toute UI par principe (testabilité), mais la seule interface livrée sera la GUI PySide6. Voir `PLAN_MIGRATION_GUI.md` § "Contexte"/"Approche".

### Déploiement — exécutable PyInstaller

**Contexte** : équipe de Data Analysts sur une VM partagée, chacun dans son propre dossier ; DCleaner doit être lançable par chacun sans gérer d'environnement Python.

**Décision** : packaging en `.exe` unique via PyInstaller (Phase 4) plutôt qu'une installation `pip` centralisée avec commande sur le PATH — un exécutable déposé sur un emplacement partagé/raccourci bureau, aucune dépendance Python côté utilisateur.

**Pourquoi ça ne change rien au code métier** : DCleaner ne travaille jamais sur son propre dossier d'installation, il prend en entrée un chemin fourni par l'utilisateur (`input.py:define_file_path`, puis le sélecteur de fichier en Phase 2). Le problème résolu était "lancer l'outil depuis n'importe où", pas "accéder aux fichiers d'un autre dossier" — donc aucun impact sur les Phases 1 à 3.

**À prévoir en Phase 4** : fichier `.spec` PyInstaller, gestion des imports PySide6 (souvent capricieuse avec PyInstaller), test de l'exe sur une VM propre sans Python installé.

### Multi-fichiers (Phase 2bis) — approuvé, pas commencé

Évolution approuvée : sélection de plusieurs fichiers, regroupement manuel optionnel (+ suggestion auto par préfixe), concaténation par groupe (`core/concat_service.py`, à écrire), séparateur éditable par fichier (jamais bloquant même si les fichiers d'un groupe divergent), traitement par lot où une erreur sur un élément n'interrompt jamais les autres, résumé final structuré (bloc par groupe, rouge gras/jaune gras). Conception complète dans `PLAN_MIGRATION_GUI.md` § "Évolution future" — aucun code écrit à ce stade.

---

*(Sections suivantes ajoutées au fur et à mesure des tâches de TACHES_MIGRATION_GUI.md.)*
