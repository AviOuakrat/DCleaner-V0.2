"""----------------- ACCES FICHIER (LECTURE / ECRITURE) -----------------

Accès disque du fichier de paramétrage : validation du chemin, lecture en mémoire (avec détection automatique d'encodage) et écriture du résultat.

Remplace `input.py` (classe `Inputs`) : aucune interaction console, tout échec devient une exception métier (`core/exceptions.py`) plutôt qu'un `exit()`. Utile en tant que point
d'entrée unique pour l'accès fichier, que ce soit depuis le pipeline mono-fichier ou depuis le traitement multi-fichiers.

Position dans le projet : premier maillon de la chaîne que la GUI appelle pour un fichier sélectionné par l'utilisateur (équivalent du rôle
de `Inputs` dans `app.py`) — `FileService.open()` fournit le `file_list` que `Process` consomme ensuite, et `FileService.write()` est appelé en dernier,
une fois les corrections appliquées, pour écrire le fichier résultat, à l'emplacement calculé par `path_file_result(destination_folder)` (dossier de
destination choisi par l'utilisateur, un seul choix pour tout le run — sinon replié sur le dossier du fichier source). Le callback optionnel
`on_progress` (`core/decorator.py`) est le point d'entrée que le futur worker GUI (Phase 2) utilisera pour alimenter sa barre de progression.
"""

import os
from pathlib import Path

from dcleaner.core.decorator import timer
from dcleaner.core.encoding import detect_encoding_candidates
from dcleaner.core.exceptions import (
    EmptyFileError,
    FileNotFoundErrorCustom,
    FilePermissionError,
    UnsupportedEncodingError,
)
from dcleaner.core.log_output import LogEntry


class FileService:
    """Encapsule les accès disque au fichier de paramétrage : validation du
    chemin, lecture en mémoire et écriture du fichier corrigé.

    Remplace `input.py` (classe `Inputs`), mais sans les méthodes interactives
    (`input()`/`exit()`) : toute erreur devient une exception métier
    (`core/exceptions.py`) que la GUI affiche comme elle veut.
    """

    def __init__(self, file_path, on_progress=None) -> None:
        """
        file_path : chemin fourni par l'appelant (déjà saisi/sélectionné côté
        GUI, ex. via QFileDialog) ; peut être un str ou un Path.
        on_progress : callback optionnel `on_progress(nom_etape, execution_time)` appelé par
        `@timer` avant (`execution_time=None`) et après chaque étape décorée — cf. `core/decorator.py`.
        """
        # Validé dès la construction (au lieu de la boucle input.py:19-31) :
        # si le chemin n'existe pas, on lève immédiatement plutôt que de reboucler sur une saisie.
        self.file_path = self._validate_file_path(file_path)
        self.on_progress = on_progress

    @staticmethod
    def _validate_file_path(file_path) -> Path:
        """
        file_path : chemin à vérifier, converti en Path avant le contrôle d'existence.
        """
        # Remplace input.py:22-31 (os.path.exists + boucle input()/exit() si invalide) :
        # ici on lève FileNotFoundErrorCustom au lieu d'imprimer des conseils et de exit().
        file_path = Path(file_path)
        if not os.path.exists(file_path):
            raise FileNotFoundErrorCustom(str(file_path))
        return file_path

    def path_file_result(self, destination_folder=None) -> Path:
        """
        destination_folder : dossier choisi par l'utilisateur pour les fichiers résultats
        (str ou Path, optionnel). Si fourni, créé s'il n'existe pas encore ; sinon le fichier
        corrigé reste à côté du fichier source (comportement historique).
        """
        # Construit le nom du fichier résultat en ajoutant '_corrected' avant l'extension
        self.file_name_result = self.file_path.stem + "_corrected" + self.file_path.suffix
        if destination_folder is not None:
            destination_folder = Path(destination_folder)
            destination_folder.mkdir(parents=True, exist_ok=True)
            return destination_folder / self.file_name_result
        # Retourne le chemin complet du fichier résultat (même dossier que le fichier source)
        return self.file_path.parent / self.file_name_result

    @timer("l'ouverture du fichier en stockage temporel")
    def open(self, separator, log) -> list:
        """
        separator : séparateur déjà détecté/choisi (ex. ';'), utilisé uniquement
        pour compter les colonnes dans les messages de log ci-dessous.
        log : instance de LogOutput sur laquelle écrire les entrées "synth"/"detail".
        """
        file_list = self._read_lines()

        # Nouveau contrôle (absent d'input.py) : un fichier lu avec succès mais
        # sans aucune ligne doit être signalé avant de tenter la détection du séparateur.
        if not file_list:
            raise EmptyFileError(str(self.file_path))

        # Mise à jour du log synthétique et log détaillé
        log.add_synth(f"Taille du fichier source : {os.path.getsize(self.file_path)/1000} KB\n")
        log.add_synth(f"Le fichier source contient {file_list[0].count(separator)+1} colonnes et {len(file_list)} lignes avant traitement.\n")
        # Pour le fichier log_detail, on ajoute la première ligne pour le header du fichier à traité
        log.add_detail(LogEntry(line_no=0, error_type="", description="Entête du fichier", original_line=file_list[0].rstrip("\n")))
        return file_list

    def _read_lines(self) -> list:
        # Remplace le fallback UTF-8 puis ISO-8859-1 codé en dur par la détection
        # via chardet (dcleaner.core.encoding, cf. README.md), partagée avec
        # Process._read_lines() pour que les deux lisent un même fichier avec
        # le même encodage.
        for encoding in detect_encoding_candidates(self.file_path):
            try:
                with open(self.file_path, "r", encoding=encoding) as file_input:
                    return file_input.readlines()
            except (UnicodeDecodeError, LookupError):
                continue

        raise UnsupportedEncodingError(str(self.file_path))

    @timer("l'écriture du fichier corrigé")
    def write(self, file_list, file_path_result, separator, log):
        """
        file_list : lignes corrigées à écrire, dans le même format que celui
        renvoyé par open() (list[str], une entrée par ligne).
        file_path_result : chemin de destination (calculé via path_file_result()).
        separator : séparateur courant, utilisé ici seulement pour le comptage de colonnes du log.
        log : instance de LogOutput sur laquelle écrire l'entrée "synth" finale.
        """
        log.add_synth(f"Le fichier corrigé contient {file_list[0].count(separator)+1} colonnes et {len(file_list)} lignes après traitement.\n")
        try:
            with open(file_path_result, "w", encoding="utf8") as file:
                file.writelines(file_list)
        except PermissionError:
            # Remplace input.py:161-165 (print + input() + exit() si le fichier est verrouillé,
            # ex. ouvert dans Excel) : on lève FilePermissionError avec le chemin concerné.
            raise FilePermissionError(str(file_path_result))
