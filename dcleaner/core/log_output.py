"""----------------- JOURNALISATION (SYNTHESE + DETAIL) -----------------

Écriture des deux fichiers de log livrés à l'analyste à côté du fichier source : une synthèse lisible (texte libre) et un détail structuré (une
ligne par anomalie/référence rencontrée pendant le traitement).

Adapté de `LogOutput.py` (racine) : mêmes deux fichiers et même cycle de vie (`open()`/`close()`), mais le détail est désormais écrit via `LogEntry` +
`csv.writer` (échappement automatique) au lieu de chaînes `#`-jointes à la main, et une erreur d'ouverture devient `FilePermissionError` plutôt qu'un
`exit()`. Un callback optionnel permet à la GUI d'afficher chaque entrée en direct pendant le traitement.

Position dans le projet : instancié en parallèle de `FileService`/`Process` par la GUI, avec le même `destination_folder` que celui passé à
`FileService.path_file_result()` — `open()` est appelé avant tout traitement, `add_synth()`/`add_detail()` reçoivent les entrées produites au fil
de l'eau par `FileService` et `Process` (via `self.log`), et `close()` est appelé en tout dernier, une fois le fichier corrigé écrit par
`FileService.write()`.
"""

import csv
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dcleaner.core.exceptions import FilePermissionError


@dataclass
class LogEntry:
    """
    line_no : numéro de la ligne concernée dans le fichier source.
    error_type : type d'anomalie détectée (ex. "saut de ligne", "separateur en trop") ;
    chaîne vide pour une ligne de référence plutôt qu'une anomalie (ex. l'entête).
    description : explication en une phrase de ce qui a été détecté/corrigé.
    original_line : contenu de la ligne source concernée, sans le saut de ligne final
    (le retour à la ligne de chaque ligne du log est géré par csv.writer, pas par ce champ).
    """

    line_no: int
    error_type: str
    description: str
    original_line: str


class LogOutput:
    """Encapsule l'écriture des fichiers `_Log_Synthèse.txt`/`_Log_Detail.csv`
    associés à un fichier source.
    """

    DETAIL_DELIMITER = "#"
    DETAIL_HEADER = ("Numero_ligne", "Type_Erreur", "Description", "Ligne_Originale")

    def __init__(self, file_path, destination_folder=None, on_message=None) -> None:
        """
        file_path : chemin du fichier source, utilisé pour nommer les 2 fichiers de log
        (même nom de base).
        destination_folder : dossier de destination choisi par l'utilisateur (str ou Path,
        optionnel, même valeur que celle passée à `FileService.path_file_result()`). Si fourni,
        les logs sont écrits dans un sous-dossier `LOG/` créé à sa racine ; sinon ils restent
        à côté du fichier source (comportement historique).
        on_message : callback optionnel `on_message(fichier_log, payload)` déclenché
        à chaque écriture (fichier_log = "synth" ou "detail" ; payload = str pour
        "synth", LogEntry pour "detail") — point d'entrée pour l'affichage en direct
        côté GUI (`LogPanel`).
        """
        self.time_debut = datetime.now()
        self.username = os.getlogin()
        self.file_path = file_path
        self.on_message = on_message

        if destination_folder is not None:
            log_folder = Path(destination_folder) / "LOG"
            log_folder.mkdir(parents=True, exist_ok=True)
        else:
            log_folder = file_path.parent

        self.file_synth_log_name = file_path.stem + "_Log_Synthèse.txt"
        self.file_detail_log_name = file_path.stem + "_Log_Detail.csv"
        self.file_path_synth_log = log_folder / self.file_synth_log_name
        self.file_path_detail_log = log_folder / self.file_detail_log_name

    def open(self) -> None:
        # Remplace LogOutput.py:24-36 (print + input() + exit() si l'un des 2 fichiers de
        # log est déjà ouvert ailleurs, ex. dans Excel) : on lève FilePermissionError avec
        # le chemin du fichier concerné, au lieu de bloquer sur une saisie console.
        try:
            self.file_synth_log = open(self.file_path_synth_log, "w", encoding="utf16")
        except PermissionError:
            raise FilePermissionError(str(self.file_path_synth_log))

        try:
            self.file_detail_log = open(self.file_path_detail_log, "w", encoding="utf16")
        except PermissionError:
            raise FilePermissionError(str(self.file_path_detail_log))

        self._detail_writer = csv.writer(self.file_detail_log, delimiter=self.DETAIL_DELIMITER, lineterminator="\n")

        date = self.time_debut
        self.file_synth_log.write("                               ###### DCLEANER v0.1 ######\n\n\n")
        self.file_synth_log.write(f"Synthèse d'exécution du {date.day}/{date.month}/{date.year}\n")
        self.file_synth_log.write(f"Utilisateur : {self.username}\n\n")
        self.file_synth_log.write(f"Nom du fichier source: '{self.file_path.name}'\n")
        self.file_synth_log.write(f"Chemin du fichier source: '{self.file_path.parent}'\n\n")

        self._detail_writer.writerow(self.DETAIL_HEADER)

    def add_synth(self, text: str) -> None:
        """
        text : ligne de texte libre à ajouter au log de synthèse.
        """
        self.file_synth_log.write(text)
        if self.on_message:
            self.on_message("synth", text)

    def add_detail(self, entry: LogEntry) -> None:
        """
        entry : anomalie ou ligne de référence à consigner dans le log détail.
        """
        # csv.writer échappe automatiquement (entre guillemets) tout champ contenant le
        # délimiteur ou un saut de ligne, contrairement à l'ancien join manuel par "#"
        # (LogOutput.py:48-52), qui aurait cassé le format si "#" apparaissait dans une donnée.
        self._detail_writer.writerow([entry.line_no, entry.error_type, entry.description, entry.original_line])
        if self.on_message:
            self.on_message("detail", entry)

    def close(self) -> None:
        self.file_synth_log.close()
        self.file_detail_log.close()
