"""------------------------- MESURE DE TEMPS -----------------------------

Mesure le temps d'exécution de chaque étape décorée (`@timer("...")`) et l'affiche via `print()`, comme le fait déjà `decorator.py` à la racine.

Position dans le projet : `FileService` et `Process` importent `timer` d'ici (et non plus du `decorator.py` racine) pour chacune de leurs méthodes
principales (`open`/`write`, `detect_separator`/`show_first_line`/`correct_end_lines`/`correct_extra_separator`/`correct_special_characters`/
`correct_eof_character`) — ce qui ferme la dernière dépendance croisée entre `dcleaner/core/` et les fichiers racine. En plus du `print()`, `timer`
notifie un callback optionnel `on_progress(nom_etape, execution_time)` porté par l'instance (`self.on_progress`, même pattern que
`LogOutput.on_message`) : appelé une première fois avant l'étape (`execution_time=None`, pour afficher le libellé en direct côté GUI) et une seconde
fois juste après (`execution_time` renseigné). Ce module reste volontairement agnostique du nombre total d'étapes et de tout calcul de pourcentage :
c'est au futur worker GUI (Phase 2, `workers.py`) de compter les étapes qu'il enchaîne et d'en déduire la progression de sa barre.
"""

from time import time


def timer(nom_etape):
    """
    nom_etape : libellé de l'étape mesurée (ex. "la détection du séparateur"), affiché dans le
    print() de debug et transmis tel quel au callback on_progress, avant et après l'exécution.
    """
    def log_timer(funct):
        def wrapper(*args, **kwargs):
            # args[0] est l'instance (self) pour toutes les méthodes décorées de FileService/Process ;
            # on_progress est optionnel (None par défaut) — cf. Position dans le projet ci-dessus.
            instance = args[0] if args else None
            on_progress = getattr(instance, "on_progress", None)
            if on_progress:
                on_progress(nom_etape, None)

            t1 = time()
            result = funct(*args, **kwargs)
            execution_time = round(time() - t1, 2)
            print(f"Temps d'exécution de {nom_etape}: {execution_time} secondes \n ")

            if on_progress:
                on_progress(nom_etape, execution_time)

            return result
        return wrapper
    return log_timer
