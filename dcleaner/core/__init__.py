"""---------------------- LOGIQUE METIER (SANS UI) ----------------------

Logique métier pure de DCleaner : validation/lecture/écriture de fichier,
détection de séparateur et corrections, exceptions métier.

Ne dépend d'aucune interface (ni GUI, ni console) : tout ce qui nécessitait
une confirmation utilisateur devient un appel séparé côté GUI, et tout ce qui
provoquait un `exit()` devient une exception `DCleanerError` (`exceptions.py`).
C'est ce découplage qui permet au même code d'être appelé depuis la GUI.
"""
