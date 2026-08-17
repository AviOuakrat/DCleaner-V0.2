# Suivi des tâches — Migration DCleaner vers GUI

Checklist de suivi, à valider tâche par tâche au fur et à mesure de l'implémentation.
Détail complet de la conception : voir [PLAN_MIGRATION_GUI.md](PLAN_MIGRATION_GUI.md).

## Phase 1 — Extraire la logique métier (`core/`)

- [x] `core/exceptions.py` : classe de base `DCleanerError` (message + suggestion) et exceptions concrètes (encodage, permission, colonne absente, fichier vide, header mismatch)
- [ ] `core/file_service.py` : reprend `input.py` sans `input()`/`exit()`, lève les exceptions ci-dessus, détection d'encodage via `chardet`
- [ ] `core/process.py` : `detect_separator()` pur (sans `input()`), `show_first_line()` retourne une liste, retrait des `print()` de debug
- [ ] `core/log_output.py` : callback optionnel pour affichage du log en direct côté UI
- [ ] `core/decorator.py` : callback optionnel pour alimenter une progression UI

## Phase 2 — CLI conservé

- [ ] `cli.py` : réécrit `app.py` en s'appuyant sur `core/`, même flux qu'aujourd'hui, erreurs affichées en clair (message + suggestion)

## Phase 3 — Application GUI (PySide6)

- [ ] Sélection fichier(s)/dossier(s) avec ajout récursif de dossier et dédoublonnage
- [ ] Regroupement optionnel manuel des fichiers + suggestion auto (à valider par l'utilisateur) avant concaténation
- [ ] Détection & aperçu du séparateur (aperçu des premières lignes en tableau)
- [ ] Options de correction (cases à cocher + choix de colonne)
- [ ] Exécution en arrière-plan (thread dédié, UI non bloquante) avec barre de progression
- [ ] Écran de résultats + affichage des erreurs en langage clair (message + action corrective)

## Phase 4 — Tests

- [ ] Tests unitaires sur `core/process.py`
- [ ] Tests unitaires sur `core/file_service.py`
- [ ] Tests unitaires sur la concaténation de groupes

## Phase 5 — Dépendances & packaging

- [ ] `requirements.txt`
- [ ] Mise à jour du `README.md` (lancement CLI + GUI)
- [ ] Packaging en `.exe` (PyInstaller) pour déploiement sur la VM partagée — chaque Data Analyst lance l'exécutable depuis son propre dossier sans installation Python
