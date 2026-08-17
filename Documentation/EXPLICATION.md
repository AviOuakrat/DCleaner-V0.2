# Explication du code — Migration GUI

Ce fichier donne une vue d'ensemble de la structure du code au fur et à mesure de la migration : un résumé par fichier (rôle, ce qu'il remplace) et un tableau par classe/fonction (paramètres, rôle technique), sans dupliquer les commentaires détaillés déjà présents dans le code — pour ceux-ci, se référer directement au fichier source. Mis à jour à chaque tâche cochée dans [TACHES_MIGRATION_GUI.md](TACHES_MIGRATION_GUI.md).

---

## Structure du projet (avancement)

```
dcleaner/
  core/
    exceptions.py      [x] fait
    file_service.py     [ ] à faire (remplace input.py)
    process.py           [ ] à faire (remplace process.py)
    log_output.py         [ ] à faire (remplace LogOutput.py)
    decorator.py           [ ] à faire (reprend decorator.py)
  cli.py                    [ ] à faire — Phase 2 (remplace app.py)
  gui/                        [ ] à faire — Phase 3
```

---

## Phase 1 — `core/`

### `dcleaner/core/exceptions.py` — fait

**Remplace** : les `exit()` de `input.py:26-31, 139-144, 161-165` (affichage + arrêt brutal du programme, incompatible avec une GUI).

**Rôle** : porter chaque erreur métier comme un objet (`message` + `suggestion`) plutôt que comme un arrêt console, pour que CLI et GUI puissent l'afficher chacun à leur façon.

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

Ce `super().__init__(...)` est l'appel clé : c'est lui qui fait que **toute la logique de stockage vit à un seul endroit** (dans `DCleanerError`), jamais dupliquée dans les 6 sous-classes. Conséquence pratique pour l'affichage : peu importe laquelle des 6 exceptions est levée, l'appelant (CLI ou GUI) peut les attraper **toutes en une seule fois** via `except DCleanerError as err`, et afficher `err.message` puis `err.suggestion` sans savoir de quelle exception précise il s'agit — c'est ce que fera `cli.py` en Phase 2 avec un unique bloc `try/except DCleanerError` autour de tout le flux, au lieu d'un `except` par type d'erreur.

**Exceptions concrètes** (toutes héritent de `DCleanerError`, construisent `message`/`suggestion` par f-string puis appellent `super().__init__(...)`) :

| Classe | Paramètres | Ce que représentent les paramètres | Remplace / origine |
|---|---|---|---|
| `FileNotFoundErrorCustom` | `path` | chemin saisi par l'utilisateur (console ou QFileDialog/drag&drop) | `input.py:26-31` |
| `UnsupportedEncodingError` | `path` | fichier dont la lecture échoue en UTF-8 **et** ISO-8859-1 | `input.py:139-144` |
| `FilePermissionError` | `path` | fichier de sortie verrouillé par l'OS à l'écriture (ex. ouvert dans Excel) | `input.py:161-165` |
| `ColumnNotFoundError` | `column`, `available_columns` | colonne demandée par l'utilisateur + colonnes réelles du header (`header.split(separator)`) | anticipe le `ValueError` de `list.index()` dans `process.py:233` |
| `EmptyFileError` | `path` | fichier dont `readlines()` ne renvoie aucune ligne de données | nouveau cas, non géré avant |
| `HeaderMismatchError` | `group`, `file`, `column` | groupe de fichiers, fichier fautif, colonne où porte la divergence de structure | nouveau, prévu pour `core/concat_service.py` (évolution future, non implémentée) |

**Statut d'intégration** : déclarées mais pas encore levées nulle part — prennent effet quand `file_service.py`/`process.py` (prochaines tâches) les lèvent à la place des `exit()`/`print()` actuels, et que `cli.py` (Phase 2) les attrape via un `try/except DCleanerError` unique.

---

## Décisions transverses

### Déploiement — exécutable PyInstaller

**Contexte** : équipe de Data Analysts sur une VM partagée, chacun dans son propre dossier ; DCleaner doit être lançable par chacun sans gérer d'environnement Python.

**Décision** : packaging en `.exe` unique via PyInstaller (Phase 5) plutôt qu'une installation `pip` centralisée avec commande sur le PATH — un exécutable déposé sur un emplacement partagé/raccourci bureau, aucune dépendance Python côté utilisateur.

**Pourquoi ça ne change rien au code métier** : DCleaner ne travaille jamais sur son propre dossier d'installation, il prend en entrée un chemin fourni par l'utilisateur (`input.py:define_file_path`, puis le sélecteur de fichier en Phase 3). Le problème résolu était "lancer l'outil depuis n'importe où", pas "accéder aux fichiers d'un autre dossier" — donc aucun impact sur les Phases 1 à 4.

**À prévoir en Phase 5** : fichier `.spec` PyInstaller, gestion des imports PySide6 (souvent capricieuse avec PyInstaller), test de l'exe sur une VM propre sans Python installé.

---

*(Sections suivantes ajoutées au fur et à mesure des tâches de TACHES_MIGRATION_GUI.md.)*
