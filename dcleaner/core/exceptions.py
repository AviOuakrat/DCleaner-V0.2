"""------------------------- EXCEPTIONS METIER --------------------------

Exceptions métier de DCleaner.

Remplace les `exit()`/`print()` de l'ancien code console (`input.py`,`process.py` à la racine) : chaque cas d'erreur devient une exception dédiée,
avec un message et une suggestion de correction en langage clair, que la GUI peut afficher sans jamais montrer de trace Python brute à l'utilisateur.

Position dans le projet : module transversal et indépendant (aucune dépendance vers les autres fichiers de `core/`) importé par `file_service.py`,
`process.py` et `log_output.py` — c'est ce qui permet à la GUI de n'écrire qu'un seul `except DCleanerError` autour de tout l'enchaînement
`FileService` → `Process` → `LogOutput`, plutôt qu'un bloc par module.
"""


class DCleanerError(Exception):
    """Classe de base pour toutes les erreurs métier de DCleaner.

    Porte deux attributs distincts pour que la GUI puisse
    toujours afficher une erreur en langage clair, sans trace Python brute :
    - message : ce qui s'est passé
    - suggestion : l'action concrète à faire pour corriger
    """

    def __init__(self, message: str, suggestion: str):
        """
        message : ce qui s'est passé, fourni par la sous-classe concrète (ex. FileNotFoundErrorCustom).
        suggestion : l'action concrète à faire pour corriger, fournie par la sous-classe concrète.
        """
        # cette classe de base ne fait qu'imposer que tout DCleanerError les porte tous les deux.
        self.message = message  # stocké comme attribut pour être lu directement par la GUI (ex. err.message)
        self.suggestion = suggestion  # idem, pour l'action corrective, affichée séparément (ex. en gras dans la GUI)
        # super().__init__() appelle le constructeur de la classe parente Exception (built-in Python).
        # Cet appel construit l'attribut standard `args` de l'exception (utilisé par exemple si un code
        # appelle str(exception) ou l'affiche via un traceback classique) à partir du message et de la
        # suggestion concaténés en une seule chaîne, pour garder un fallback lisible même si l'appelant
        # ne connaît pas les attributs .message/.suggestion spécifiques à DCleanerError.
        super().__init__(f"{message} {suggestion}")


class FileNotFoundErrorCustom(DCleanerError):
    # Remplace le exit() de input.py:26-31 (os.path.exists(self.file_path) == False).
    # A lever quand le chemin saisi/sélectionné par l'utilisateur n'existe pas sur le
    # système de fichiers (déconnexion VM/lecteur réseau, faute de frappe, etc.).
    def __init__(self, path: str):
        """
        path : chemin de fichier renseigné par l'utilisateur via l'interface
        (QFileDialog/glisser-déposer côté GUI) et qui s'est révélé introuvable.
        """
        # super().__init__(message=..., suggestion=...) appelle le constructeur de DCleanerError ci-dessus :
        # celui-ci va lui-même stocker message/suggestion sur self et appeler Exception.__init__ derrière.
        # C'est ici que le texte affiché à l'utilisateur est composé, avec `path` inséré via f-string.
        super().__init__(
            message=f"Le chemin indiqué est introuvable : '{path}'.",
            suggestion="Vérifiez que le fichier existe, que vous êtes bien connecté sur la VM DataPrep, et que le chemin ne contient pas de caractères spéciaux.",
        )
        self.path = path  # conservé tel quel (en plus de message/suggestion) pour que la GUI
        # puisse le réutiliser programmatiquement (ex. pré-remplir à nouveau le champ de saisie du chemin)


class UnsupportedEncodingError(DCleanerError):
    # Remplace le except générique + exit() de input.py:139-144. A lever quand la lecture
    # du fichier échoue à la fois en UTF-8 et en ISO-8859-1 (les deux seuls essayés
    # aujourd'hui par Inputs.open()) : l'encodage réel n'est pas reconnu par ces deux essais.
    def __init__(self, path: str):
        """
        path : chemin du fichier que file_service a tenté d'ouvrir (open(path, encoding=...))
        avant que les deux tentatives d'encodage échouent avec UnicodeDecodeError.
        """
        # super().__init__(...) délègue à DCleanerError.__init__ : celui-ci fixe self.message/self.suggestion
        # puis appelle Exception.__init__ pour que l'objet reste un objet exception Python standard
        # (utilisable avec `raise`, `except UnsupportedEncodingError`, `except DCleanerError`, etc.).
        super().__init__(
            message=f"Le fichier '{path}' n'a pas pu être lu car son encodage n'est pas reconnu.",
            suggestion="Ouvrez le fichier dans un éditeur de texte (ex. Notepad++) et enregistrez-le en UTF-8, puis relancez le traitement.",
        )
        self.path = path  # gardé pour que l'appelant puisse afficher/loguer précisément quel fichier a échoué


class FilePermissionError(DCleanerError):
    # Remplace le except PermissionError + exit() de input.py:161-165, levé par le open()
    # natif Python quand l'OS refuse l'écriture (verrou système, ex. fichier ouvert dans Excel).
    def __init__(self, path: str):
        """
        path : chemin du fichier de sortie (le fichier corrigé) que file_service.write()
        tentait de créer/écraser au moment où l'OS a levé un PermissionError natif.
        """
        # super().__init__(...) transmet message/suggestion à DCleanerError.__init__, qui les stocke sur
        # self puis appelle Exception.__init__(f"{message} {suggestion}") pour construire l'exception standard.
        super().__init__(
            message=f"Impossible d'écrire le fichier '{path}' : il est probablement déjà ouvert dans un autre programme.",
            suggestion=f"Fermez le fichier '{path}' (Excel ou autre) puis relancez le traitement.",
        )
        self.path = path  # permet à l'appelant de rappeler write() sur le même chemin une fois le fichier fermé


class ColumnNotFoundError(DCleanerError):
    # Anticipe le ValueError non géré de header_list.index(col_txt) dans process.py:233
    # (list.index() lève ValueError si l'élément est absent). A lever quand le nom de
    # colonne fourni pour la correction des séparateurs en trop n'existe pas dans le header.
    def __init__(self, column: str, available_columns: list):
        """
        column : nom de colonne saisi/choisi par l'utilisateur (ex. dans le QComboBox de la GUI)
        pour appliquer la correction des séparateurs en trop.
        available_columns : liste réelle des colonnes du fichier (obtenue via header.split(separator)),
        utilisée ici uniquement pour composer un message d'erreur actionnable, sans deviner la bonne colonne.
        """
        # super().__init__(...) construit message/suggestion via f-string en insérant `column` et
        # `available_columns`, puis délègue à DCleanerError.__init__ (stockage + appel à Exception.__init__).
        super().__init__(
            message=f"La colonne '{column}' n'existe pas dans l'entête du fichier.",
            suggestion=f"Vérifiez l'orthographe exacte parmi les colonnes disponibles : {available_columns}.",
        )
        self.column = column  # gardé pour que l'appelant sache quelle saisie était fautive
        self.available_columns = available_columns  # gardé pour que la GUI puisse repeupler le QComboBox par exemple


class EmptyFileError(DCleanerError):
    # Nouveau cas (non géré dans le code console actuel). A lever quand file_list
    # (résultat de readlines()) est vide ou ne contient qu'une ligne d'entête sans données,
    # avant même de tenter la détection du séparateur.
    def __init__(self, path: str):
        """
        path : chemin du fichier que l'utilisateur a sélectionné et qui s'est révélé vide
        après lecture (readlines() renvoie une liste vide ou réduite au header).
        """
        # super().__init__(...) transmet message/suggestion à DCleanerError.__init__, qui exécute
        # self.message = message ; self.suggestion = suggestion ; super().__init__(f"{message} {suggestion}")
        # (cette dernière ligne remonte jusqu'à Exception.__init__, la classe native de Python).
        super().__init__(
            message=f"Le fichier sélectionné '{path}' est vide.",
            suggestion="Choisissez un autre fichier contenant des données.",
        )
        self.path = path  # conservé pour affichage/log, au même titre que dans les autres exceptions ci-dessus


class HeaderMismatchError(DCleanerError):
    # Prévue pour core/concat_service.py (évolution multi-fichiers, pas encore implémentée).
    # A lever quand concatenate_group() compare le header (nombre/noms de colonnes) d'un
    # fichier du groupe à celui du premier fichier et détecte une divergence.
    def __init__(self, group: str, file: str, column: str):
        """
        group : nom du groupe de fichiers créé par l'utilisateur dans la GUI (ex. "BKPF").
        file : chemin du fichier du groupe dont l'entête diverge de celui du premier fichier du groupe.
        column : nom de la colonne précise sur laquelle porte la divergence détectée par la comparaison.
        """
        # super().__init__(...) compose message/suggestion en insérant ces trois valeurs via f-string,
        # puis délègue à DCleanerError.__init__ qui les stocke sur self et appelle Exception.__init__.
        super().__init__(
            message=f"Les fichiers du groupe '{group}' n'ont pas la même structure de colonnes.",
            suggestion=f"Le fichier '{file}' diverge sur la colonne '{column}' : retirez-le du groupe ou vérifiez qu'il provient bien du même export.",
        )
        self.group = group  # conservé pour que la GUI identifie quel groupe est concerné
        self.file = file  # conservé pour que la GUI mette en évidence le fichier fautif dans le tableau
        self.column = column  # conservé pour que la GUI pointe la colonne exacte en cause
