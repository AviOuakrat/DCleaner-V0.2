"""--------------- DETECTION DU SEPARATEUR ET CORRECTIONS ---------------

Détection du séparateur et corrections appliquées à un fichier déjà chargé en mémoire par `FileService.open()`.

Adapté de `process.py` (racine) : la logique de détection/correction est conservée, mais toute confirmation utilisateur (`input()`) est retirée — ces
choix deviennent des appels séparés côté GUI — et les erreurs deviennent des exceptions métier (`core/exceptions.py`) plutôt que des `print()`+`exit()`.

Position dans le projet : deuxième maillon de la chaîne, appelé par la GUI juste après `FileService.open()` avec le `file_list` obtenu. Chaque
méthode de correction (`correct_end_lines`, `correct_extra_separator`, `correct_special_characters`, `correct_eof_character`) correspond à une
case à cocher indépendante côté GUI, appliquée à la même `file_list` dans l'ordre décrit dans `Documentation/TACHES_MIGRATION_GUI.md`. Le callback
optionnel `on_progress` (`core/decorator.py`) est le point d'entrée que le futur worker GUI (Phase 2) utilisera pour alimenter sa barre de progression.
"""

from dcleaner.core.decorator import timer
from dcleaner.core.encoding import detect_encoding_candidates
from dcleaner.core.exceptions import ColumnNotFoundError, UnsupportedEncodingError
from dcleaner.core.log_output import LogEntry


class Process:
    """Détection du séparateur et corrections sur un fichier déjà chargé en
    mémoire (`file_list`, une entrée par ligne, cf. `FileService.open()`).

    Adapté de `process.py`, mais sans aucune interaction console (`input()`/
    `print()`/`exit()`) : les choix qui nécessitaient une confirmation
    deviennent des appels séparés côté GUI, et les échecs deviennent des
    exceptions métier (`core/exceptions.py`).
    """

    is_modified = False

    # Séparateur SAP prioritaire : s'il est présent, il l'emporte toujours sur
    # les candidats génériques ci-dessous (mêmes valeurs qu'auparavant, process.py:30,50).
    PRIORITY_SEPARATOR = "#|#"
    CANDIDATE_SEPARATORS = ("|", ",", ";", "\t", "µ", "ù", "~", "#", "¤")

    # Table de correspondance par défaut pour correct_special_characters() — proposition à
    # valider/ajuster avec l'usage réel, cf. PLAN_MIGRATION_GUI.md § "Nouvelle correction —
    # Caractères spéciaux". Caractères de contrôle DOS/Windows hors \t/\n/\r (déjà gérés par
    # correct_end_lines) et hors \x1A (qui a sa propre correction, correct_eof_character).
    _CONTROL_CHARACTERS = (
        list(range(0x00, 0x09)) + [0x0B, 0x0C] + list(range(0x0E, 0x1A)) + list(range(0x1B, 0x20))
    )
    SPECIAL_CHARACTERS_MAP = {
        "‘": "'", "’": "'",  # guillemets typographiques simples ‘ ’
        "“": '"', "”": '"',  # guillemets typographiques doubles “ ”
        "–": "-", "—": "-",  # tirets longs – (en dash) — (em dash)
        "…": "...",  # points de suspension …
        "\xa0": " ", " ": " ",  # espaces insécables (normal et fine)
        "﻿": "",  # BOM (marqueur d'ordre d'octets)
        " ": "", " ": "",  # séparateurs de ligne/paragraphe Unicode
        **{chr(code): "" for code in _CONTROL_CHARACTERS},
    }

    # Caractères de fin de fichier ciblés par correct_eof_character() : \x1A (Ctrl+Z/SUB, marqueur
    # DOS/Windows historique) et \x04 (EOT), pour couvrir aussi des exports issus d'autres systèmes.
    EOF_CHARACTERS = ("\x1A", "\x04")

    def __init__(self, file_path, log, on_progress=None) -> None:
        """
        file_path : chemin du fichier sur lequel opérer (déjà validé par `FileService`).
        log : instance de `LogOutput` sur laquelle écrire les entrées "synth"/"detail".
        on_progress : callback optionnel `on_progress(nom_etape, execution_time)` appelé par
        `@timer` avant (`execution_time=None`) et après chaque étape décorée — cf. `core/decorator.py`.
        """
        self.file_path = file_path
        self.log = log
        self.on_progress = on_progress

    def get_modified(self):
        return self.is_modified

    @timer("la détection du séparateur")
    def detect_separator(self):
        # Remplace find_separator() (process.py:19-104) : détecte automatiquement le séparateur en comptant les occurrences de chaque candidat sur la première
        # ligne (header) du fichier. Fonction pure — la confirmation/changement de séparateur par l'utilisateur (input(), process.py:57-101) est retirée :
        # cette confirmation devient un appel séparé côté GUI, qui peut simplement ignorer ce résultat et appeler correct_end_lines()/correct_extra_separator()
        # avec un autre séparateur.
        # Renvoie (separator, header, character_counts) : le séparateur retenu, la ligne d'entête lue, et le détail des comptages par candidat (pour que la
        # GUI puisse, par exemple, justifier le choix affiché).
        header = self._read_lines(1)[0]

        character_counts = {self.PRIORITY_SEPARATOR: header.count(self.PRIORITY_SEPARATOR)}
        most_common_separator = max(character_counts, key=character_counts.get)

        if character_counts[most_common_separator] == 0:
            character_counts = {sep: header.count(sep) for sep in self.CANDIDATE_SEPARATORS}
            most_common_separator = max(character_counts, key=character_counts.get)

        self.log.add_synth(f"Séparateur pris en compte : '{most_common_separator}'\n")
        return most_common_separator, header, character_counts

    @timer("la visualisation des premières lignes")
    def show_first_line(self, num_line) -> list:
        """
        num_line : nombre de lignes de données à lire en plus de l'entête.
        """
        # Remplace show_first_line()/show_first_line_old() (process.py:107-148) : renvoie une list[str] des num_line + 1 premières lignes (entête incluse)
        # au lieu de les afficher via pprint() — c'est à l'appelant (GUI PreviewTable) d'afficher cette liste comme il veut.
        return self._read_lines(num_line + 1)

    def _read_lines(self, count: int) -> list:
        """
        count : nombre de lignes à lire depuis le début du fichier.
        """
        # Détection d'encodage via chardet (dcleaner.core.encoding), partagée avec
        # FileService._read_lines() pour qu'un même fichier soit toujours lu avec le
        # même encodage des deux côtés. Ne lit que `count` lignes (readline() en
        # boucle), pas tout le fichier — contrairement à FileService.open() — car
        # detect_separator()/show_first_line() n'ont besoin que d'un aperçu.
        for encoding in detect_encoding_candidates(self.file_path):
            try:
                with open(self.file_path, "r", encoding=encoding) as file:
                    return [file.readline() for _ in range(count)]
            except (UnicodeDecodeError, LookupError):
                continue

        raise UnsupportedEncodingError(str(self.file_path))

    @timer("la correction des sauts de lignes")
    def correct_end_lines(self, file_list, separator):
        """
        file_list : liste contenant l'ensemble du fichier, un élément par ligne.
        separator : le séparateur du fichier.
        """
        # Détecte automatiquement un saut de ligne atypique et le corrige, en
        # concaténant les lignes jusqu'à retrouver le nombre de séparateurs de
        # l'entête. Logique inchangée par rapport à correct_end_lines()
        # (process.py:154-220), seuls les print() de debug sont retirés.
        # Renvoie la liste corrigée du fichier.

        # compte le nombre de séparateur du header
        header = file_list[0]
        num_separator = header.count(separator)

        # Initialisation de la première line à intègrer dans le resultat
        result = []
        compteur_saut_ligne = 0
        compteur = 0
        current_concatenation = ""
        for index, line in enumerate(file_list):
            # On concatène les lignes, jusqu'à avoir le bon nombre de séparateur
            if current_concatenation.count(separator) + line.count(separator) <= num_separator:
                if compteur == 1:
                    compteur_saut_ligne += 1
                compteur += 1
                current_concatenation += line
            else:
                result.append("".join(current_concatenation.split("\n")) + "\n")
                if compteur != 1:
                    self.log.add_detail(LogEntry(
                        line_no=index - compteur + 1,
                        error_type="saut de ligne",
                        description=f"la ligne à été décomposées en {compteur} lignes",
                        original_line=file_list[index - compteur].rstrip("\n"),
                    ))
                current_concatenation = line
                compteur = 1

        # Ajouter la dernière concaténation à la liste résultante
        if compteur != 1:
            self.log.add_detail(LogEntry(
                line_no=(index + 1) - compteur + 1,
                error_type="saut de ligne",
                description=f"la ligne à été décomposées en {compteur} lignes",
                original_line=file_list[index - compteur + 1].rstrip("\n"),
            ))
        result.append("".join(current_concatenation.split("\n")))

        self.log.add_synth(f"   - Correction saut de ligne:  {compteur_saut_ligne}\n")

        if compteur_saut_ligne != 0:
            self.is_modified = True

        return result

    @timer("de la correction des séparateurs en trop")
    def correct_extra_separator(self, file_list, separator, col_txt):
        """
        file_list : liste contenant l'ensemble du fichier, un élément par ligne.
        separator : le séparateur du fichier.
        col_txt : nom de la colonne dans laquelle recoller les séparateurs en trop.
        """
        # On recolle, dans la colonne indiquée, les séparateurs en trop des lignes
        # qui en contiennent plus que l'entête. Logique inchangée par rapport à
        # correct_extra_separator() (process.py:224-257). Renvoie la liste corrigée
        # du fichier.
        header = file_list[0]
        num_separator = header.count(separator)

        # rstrip("\n") avant le split : file_list[0] porte encore son saut de ligne final à ce
        # stade (seule la toute dernière ligne du fichier ne se termine pas par "\n"), sinon la
        # dernière colonne de l'entête se retrouverait nommée "<col>\n" et ne matcherait jamais
        # le nom de colonne fourni par l'appelant.
        header_list = header.rstrip("\n").split(separator)
        try:
            index_col_txt = header_list.index(col_txt)
        except ValueError:
            # Remplace le ValueError non géré de header_list.index() (process.py:233)
            # par une exception métier explicite, avec la liste des colonnes réellement
            # disponibles pour que l'appelant (GUI) puisse la proposer à nouveau.
            raise ColumnNotFoundError(col_txt, header_list)

        result = []
        compteur_separateur_en_trop = 0
        for index, line in enumerate(file_list):
            if line.count(separator) > num_separator:
                compteur_separateur_en_trop += 1
                num_extra_separator = line.count(separator) - num_separator
                self.log.add_detail(LogEntry(
                    line_no=index,
                    error_type="separateur en trop",
                    description=f"la ligne contient {num_extra_separator} separateur(s) en trop",
                    original_line=line.rstrip("\n"),
                ))

                # Correction des separateurs en trop
                new_line = line.split(separator)
                nouvel_element = "".join(new_line[index_col_txt:index_col_txt + num_extra_separator + 1])
                new_line[index_col_txt:index_col_txt + num_extra_separator + 1] = [nouvel_element]
                new_line = separator.join(new_line)
                result.append(new_line)
            else:
                result.append(line)

        self.log.add_synth(f"   - Correction séparateur en trop: {compteur_separateur_en_trop}\n")
        if compteur_separateur_en_trop != 0:
            self.is_modified = True

        return result

    @timer("la correction des caractères spéciaux")
    def correct_special_characters(self, file_list, separator):
        """
        file_list : liste contenant l'ensemble du fichier, un élément par ligne.
        separator : le séparateur du fichier, exclu de la correction (garde-fou) pour ne jamais l'altérer.
        """
        # Remplace/supprime les caractères "à problème" de SPECIAL_CHARACTERS_MAP (guillemets
        # typographiques, tirets longs, espaces insécables, BOM, caractères de contrôle...).
        # Nouvelle correction (n'existait pas dans process.py à la racine), cf. PLAN_MIGRATION_GUI.md
        # § "Structuration du log détail".
        replacements = {char: repl for char, repl in self.SPECIAL_CHARACTERS_MAP.items() if char != separator}
        translation_table = str.maketrans(replacements)

        result = []
        compteur_caracteres_speciaux = 0
        for index, line in enumerate(file_list):
            found_chars = [char for char in replacements if char in line]
            if found_chars:
                compteur_caracteres_speciaux += 1
                self.log.add_detail(LogEntry(
                    line_no=index,
                    error_type="caractère spécial",
                    description="caractère(s) remplacé(s)/supprimé(s) : " + ", ".join(repr(char) for char in found_chars),
                    original_line=line.rstrip("\n"),
                ))
                line = line.translate(translation_table)
            result.append(line)

        self.log.add_synth(f"   - Correction caractères spéciaux: {compteur_caracteres_speciaux}\n")
        if compteur_caracteres_speciaux != 0:
            self.is_modified = True

        return result

    @timer("la correction du caractère de fin de fichier")
    def correct_eof_character(self, file_list):
        """
        file_list : liste contenant l'ensemble du fichier, un élément par ligne.
        """
        # Retire un caractère de fin de fichier (EOF_CHARACTERS) trouvé en milieu de fichier, mais
        # laisse intacte une occurrence légitime en toute dernière position du fichier. Implémentation
        # dédiée (contrairement à SPECIAL_CHARACTERS_MAP, appliquée ligne par ligne sans notion de
        # position globale) : a besoin de connaître la position de la toute dernière ligne/dernier
        # caractère de file_list.
        last_index = len(file_list) - 1
        last_line = file_list[last_index]
        trailing_newline = "\n" if last_line.endswith("\n") else ""
        last_content = last_line[: len(last_line) - len(trailing_newline)]

        eof_is_legitimate = bool(last_content) and last_content[-1] in self.EOF_CHARACTERS
        legitimate_char = last_content[-1] if eof_is_legitimate else ""
        if eof_is_legitimate:
            last_content = last_content[:-1]

        result = []
        compteur_eof = 0
        for index, line in enumerate(file_list):
            content = last_content if index == last_index else line
            found_chars = [char for char in self.EOF_CHARACTERS if char in content]
            if found_chars:
                num_found = sum(content.count(char) for char in found_chars)
                compteur_eof += num_found
                self.log.add_detail(LogEntry(
                    line_no=index,
                    error_type="caractère de fin de fichier en milieu de fichier",
                    description=f"{num_found} occurrence(s) retirée(s) : " + ", ".join(repr(char) for char in found_chars),
                    original_line=line.rstrip("\n"),
                ))
                for char in found_chars:
                    content = content.replace(char, "")

            if index == last_index:
                content += legitimate_char + trailing_newline
            result.append(content)

        self.log.add_synth(f"   - Correction caractère de fin de fichier: {compteur_eof}\n")
        if compteur_eof != 0:
            self.is_modified = True

        return result
