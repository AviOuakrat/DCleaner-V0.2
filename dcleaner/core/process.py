"""--------------- DETECTION DU SEPARATEUR ET CORRECTIONS ---------------

Détection du séparateur et corrections appliquées à un fichier déjà chargé en mémoire par `FileService.open()`.

Adapté de `process.py` (racine) : la logique de détection/correction est conservée, mais toute confirmation utilisateur (`input()`) est retirée — ces
choix deviennent des appels séparés côté GUI — et les erreurs deviennent des exceptions métier (`core/exceptions.py`) plutôt que des `print()`+`exit()`.
"""

from decorator import timer

from dcleaner.core.encoding import detect_encoding_candidates
from dcleaner.core.exceptions import ColumnNotFoundError, UnsupportedEncodingError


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

    def __init__(self, file_path, log) -> None:
        """
        file_path : chemin du fichier sur lequel opérer (déjà validé par `FileService`).
        log : instance de `LogOutput` sur laquelle écrire les entrées "synth"/"detail".
        """
        self.file_path = file_path
        self.log = log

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

        self.log.add("synth", f"Séparateur pris en compte : '{most_common_separator}'\n")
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
                    self.log.add("detail", f"{index-(compteur)+1}#saut de ligne#la ligne à été décomposées en {compteur} lignes #{file_list[index-compteur]}")
                current_concatenation = line
                compteur = 1

        # Ajouter la dernière concaténation à la liste résultante
        if compteur != 1:
            self.log.add("detail", f"{(index+1)-(compteur)+1}#saut de ligne#la ligne à été décomposées en {compteur} lignes #{file_list[index-compteur+1]}")
        result.append("".join(current_concatenation.split("\n")))

        self.log.add("synth", f"   - Correction saut de ligne:  {compteur_saut_ligne}" + "\n")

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

        header_list = header.split(separator)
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
                self.log.add("detail", f"{index}#separateur en trop#la ligne contient {num_extra_separator} separateur(s) en trop#{line}" + "\n")

                # Correction des separateurs en trop
                new_line = line.split(separator)
                nouvel_element = "".join(new_line[index_col_txt:index_col_txt + num_extra_separator + 1])
                new_line[index_col_txt:index_col_txt + num_extra_separator + 1] = [nouvel_element]
                new_line = separator.join(new_line)
                result.append(new_line)
            else:
                result.append(line)

        self.log.add("synth", f"   - Correction séparateur en trop: {compteur_separateur_en_trop}" + "\n")
        if compteur_separateur_en_trop != 0:
            self.is_modified = True

        return result
