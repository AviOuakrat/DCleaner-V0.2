# Suivi des tâches — Migration DCleaner vers GUI

Checklist de suivi, à valider tâche par tâche au fur et à mesure de l'implémentation.
Détail complet de la conception : voir [PLAN_MIGRATION_GUI.md](PLAN_MIGRATION_GUI.md).

Projet GUI uniquement — pas de CLI conservé ni prévu.

## Phase 1 — Extraire la logique métier (`core/`)

- [x] `core/exceptions.py` : classe de base `DCleanerError` (message + suggestion) et exceptions concrètes (encodage, permission, colonne absente, fichier vide, header mismatch)
- [x] `core/file_service.py` : reprend `input.py` sans `input()`/`exit()`, lève les exceptions ci-dessus
- [x] `core/file_service.py` : détection automatique de l'encodage via `chardet` (remplace les essais UTF-8/ISO-8859-1 codés en dur)
- [x] `core/process.py` : `detect_separator()` pur (sans `input()`), `show_first_line()` retourne une liste, retrait des `print()` de debug
- [x] `core/process.py` : `correct_special_characters()` (3e correction, table `SPECIAL_CHARACTERS_MAP` à valider, garde-fou séparateur) — voir PLAN_MIGRATION_GUI.md § "Nouvelle correction — Caractères spéciaux"
- [x] `core/process.py` : `correct_eof_character()` (4e correction, indépendante — retire `\x1A`/`\x04` en milieu de fichier, laisse intact s'il est en toute fin) — voir PLAN_MIGRATION_GUI.md § "Nouvelle correction — Caractère de fin de fichier"
- [x] `core/log_output.py` : `LogEntry` (dataclass), `add_synth(text)`/`add_detail(entry)` (remplace `add(nom, row)` construit à la main, sérialisation via `csv.writer`), callback optionnel `on_message(fichier_log, payload)` pour affichage du log en direct côté UI — voir PLAN_MIGRATION_GUI.md § "Structuration du log détail"
- [x] `core/process.py` + `core/file_service.py` : basculer les appels `log.add("synth"/"detail", f"...")` (dans `detect_separator`, `correct_end_lines`, `correct_extra_separator`, `file_service.open`, `file_service.write`) vers `log.add_synth(...)`/`log.add_detail(LogEntry(...))` — les deux fichiers utilisent maintenant uniquement la nouvelle interface
- [x] `core/decorator.py` : callback optionnel `on_progress(nom_etape, execution_time)` pour alimenter une progression UI — voir PLAN_MIGRATION_GUI.md § "Callback de progression — `core/decorator.py`"

## Phase 2 — Application GUI (PySide6)

- [ ] **Page unique** (`main_window.py`), pas un enchaînement d'écrans/wizard : toutes les sections de paramètres ci-dessous sont visibles/éditables ensemble, un bouton "Lancer" les verrouille et démarre le traitement, une zone de progression/résultats apparaît en dessous
- [ ] Sélection fichier(s)/dossier(s) avec ajout récursif de dossier et dédoublonnage
- [ ] Regroupement optionnel manuel des fichiers + suggestion auto (à valider par l'utilisateur) avant concaténation — voir Phase 2bis
- [ ] Détection & aperçu du séparateur (aperçu des premières lignes en tableau)
- [ ] Options de correction (cases à cocher : sauts de ligne, séparateurs en trop + choix de colonne, caractères spéciaux, caractère de fin de fichier en milieu de fichier) + choix du dossier de destination des fichiers corrigés (un seul choix pour tout le run) — `FileService.path_file_result(destination_folder=None)` accepte déjà ce dossier optionnel (implémenté et validé manuellement, voir EXPLICATION.md), reste à câbler le widget `QFileDialog.getExistingDirectory` dessus
- [ ] Icône "?" (tooltip) à côté de chaque case à cocher, expliquant en une phrase ce que fait la correction — pour "caractères spéciaux", la liste précise des caractères traités (synchronisée avec `Process.SPECIAL_CHARACTERS_MAP`) ; textes actés voir PLAN_MIGRATION_GUI.md § "Options de correction"
- [ ] Sous-dossier `LOG/` créé à la racine du dossier de destination choisi, contenant `_Log_Synthèse.txt`/`_Log_Detail.csv` de chaque fichier traité (fichiers corrigés eux-mêmes à la racine du dossier de destination, pas dans `LOG/`) — `LogOutput.__init__(file_path, destination_folder=None, on_message=None)` accepte déjà ce dossier optionnel et crée `LOG/` (implémenté et validé manuellement, voir EXPLICATION.md), reste à le brancher sur le widget de sélection de dossier de la GUI
- [ ] Bouton "Lancer" : désactive (lecture seule) les sections de paramètres le temps du traitement
- [ ] Exécution en arrière-plan (thread dédié, UI non bloquante) avec barre de progression : le worker fournit `on_progress` à `FileService`/`Process` (déjà supporté côté `core/`, voir Phase 1), compte lui-même le nombre total d'étapes qu'il va enchaîner (dépend des cases cochées) et convertit chaque événement `on_progress(nom_etape, execution_time)` reçu en pourcentage de la barre
- [ ] Exécution en arrière-plan : n'écrire le fichier corrigé (`file_service.write()`) que si `process.get_modified()` est `True` ; sinon aucun fichier écrit pour ce fichier source, juste une ligne dans `_Log_Synthèse.txt` indiquant qu'aucune correction n'était nécessaire
- [ ] Bouton "Arrêt" : `worker.requestInterruption()`, vérifié à chaque `on_progress(nom_etape, execution_time=None)` (granularité = prochaine étape/prochain fichier, pas instantané) ; annule tout le traitement restant (pas seulement l'élément en cours), sans rollback des éléments déjà terminés ; une fois confirmé, la page revient à son état initial (sections réactivées, valeurs conservées, "Lancer" à nouveau disponible)
- [ ] Écran de résultats + affichage des erreurs en langage clair (message + action corrective) — boutons pour ouvrir `_Log_Synthèse.txt` et `_Log_Detail.csv` (dans `LOG/`) uniquement (pas de bouton pour le fichier corrigé lui-même) ; à la fin (succès, arrêt ou échec), les sections de paramètres redeviennent éditables

## Phase 2bis — Multi-fichiers & regroupement (approuvé)

- [ ] `core/concat_service.py` : `list_files_in_folder`, `FileGroup`, `create_group`, `concatenate_group(group, separators)` — reçoit un séparateur par fichier (issu du champ éditable GUI), lève `HeaderMismatchError` en cas de divergence de structure de colonnes, mais concatène sans blocage même si les séparateurs diffèrent entre fichiers du groupe
- [ ] `core/concat_service.py` : `suggest_groups_by_prefix` (suggestion auto par préfixe commun, pré-remplissage à valider explicitement par l'utilisateur)
- [ ] GUI — écran multi-fichiers : sélection multiple, ajout dossier récursif, dédoublonnage, création/dissolution de groupes, un fichier = un seul groupe
- [ ] GUI — écran multi-fichiers : colonne "Séparateur" par fichier, pré-remplie via `detect_separator()`, librement éditable par l'analyste
- [ ] Gestion des erreurs par lot : boucle indépendante par groupe/fichier, `DCleanerError` capturée par élément (jamais de `raise` qui casse la boucle), traitement des suivants même en cas d'échec, résumé final succès/échecs (voir PLAN_MIGRATION_GUI.md § "Gestion des erreurs par lot")
- [ ] Résumé final formaté : un bloc par groupe/fichier hors groupe, un tiret par fichier source avec lignes/taille/statut (`Corrigé` / `Non modifié (aucune correction nécessaire)` / `Non validé`), erreur en rouge gras + suggestion en jaune gras si non validé (GUI `log_panel.py` en texte riche, `_Log_Synthèse.txt` en texte brut avec étiquettes `ERREUR :`/`SUGGESTION :`) — voir PLAN_MIGRATION_GUI.md § "Format du résumé final"

## Phase 3 — Tests

- [ ] Tests unitaires sur `core/process.py` (dont `correct_special_characters` et son garde-fou séparateur, et `correct_eof_character` avec son cas limite fin-de-fichier légitime)
- [ ] Tests unitaires sur `core/file_service.py`
- [ ] Tests unitaires sur la concaténation de groupes (`concat_service.py`, y compris `HeaderMismatchError`)
- [ ] Tests unitaires sur la gestion des erreurs par lot (un élément en échec n'interrompt pas les autres, résumé correct)

## Phase 4 — Dépendances & packaging

- [ ] `requirements.txt`
- [ ] Mise à jour du `README.md` (lancement GUI ; retrait du script console)
- [ ] Packaging en `.exe` (PyInstaller) pour déploiement sur la VM partagée — chaque Data Analyst lance l'exécutable depuis son propre dossier sans installation Python
