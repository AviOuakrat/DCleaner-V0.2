"""---------------------- LOGIQUE METIER (SANS UI) ----------------------

Logique métier pure de DCleaner : validation/lecture/écriture de fichier,
détection de séparateur et corrections, exceptions métier.

Ne dépend d'aucune interface (ni GUI, ni console) : tout ce qui nécessitait une confirmation utilisateur devient un appel séparé côté GUI, et tout ce qui
provoquait un `exit()` devient une exception `DCleanerError` (`exceptions.py`). C'est ce découplage qui permet au même code d'être appelé depuis la GUI.

Position dans le projet : `dcleaner/core/` est le point d'appel unique de la GUI PySide6 (`dcleaner/gui/`), sans aucun `cli.py` — ce choix architectural
signifie que c'est le code GUI qui instancie et enchaîne ces classes, exactement comme `app.py` enchaîne `Inputs` → `LogOutput` → `process` dans
l'ancien outil console. Ce package remplace les fichiers historiques à la racine (`app.py`, `input.py`, `process.py`, `LogOutput.py`, `decorator.py`),
qui ne doivent plus être modifiés (cf. CLAUDE.md).
"""
