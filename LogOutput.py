from pathlib import Path
from datetime import datetime
from time import strftime
import os

class LogOutput:
    '''
    Stokage des erreurs trouvées dans le fichier source.
    :nom_fichier_Log_Synthetique.txt: Une visions macro
    :nom_fichier_Log_Detail.csv': retrouver la ligne original avec le type de d'erreur trouvée
    '''
    def __init__(self, file_path) -> None:

        self.time_debut = datetime.now()
        self.username = os.getlogin()
        self.file_path = file_path
        self.file_synth_log_name = file_path.stem + '_Log_Synthèse.txt' #TODO: Voir comment stocké les fichier log en fin de programme
        self.file_detail_log_name = file_path.stem + '_Log_Detail.csv'

        self.file_path_synth_log = file_path.parent/self.file_synth_log_name
        self.file_path_detail_log = file_path.parent/self.file_detail_log_name

    def open(self)-> None:
        try:
            self.file_synth_log = open(self.file_path_synth_log, 'w', encoding="utf16")
        except PermissionError:
            print(f"Fermer le fichier '{self.file_synth_log_name}' avant d'éxècuter le programme")
            input("Appuyer sur une touche pour quitter le programme :")
            exit()

        try:
            self.file_detail_log = open(self.file_path_detail_log, 'w', encoding="utf16")
        except PermissionError:
            print(f"Fermer le fichier '{self.file_detail_log_name}' avant d'éxècuter le programme")
            input("Appuyer sur q pour quitter le programme :")
            exit()

        self.file_synth_log.write(f"                               ###### DCLEANER v0.1 ######"+"\n\n\n")
        date = self.time_debut
        self.file_synth_log.write(f"Synthèse d'exécution du {date.day}/{date.month}/{date.year} "+"\n")
        self.file_synth_log.write(f"Utilisateur : {self.username}" +"\n\n")
        self.file_synth_log.write(f"Nom du fichier source: '{self.file_path.name}'"+"\n")
        self.file_synth_log.write(f"Chemin du fichier source: '{self.file_path.parent}'"+"\n"+"\n")

        
        self.file_detail_log.write('Numéro_ligne#Type_Erreur#Description#Ligne_Originale' + "\n") 

    def add(self, fichier_log, row):
        if fichier_log == "detail":
            self.file_detail_log.write(row)
        if fichier_log == "synth":
            self.file_synth_log.write(row)


    def close(self) -> None:
        self.file_synth_log.close()
        self.file_detail_log.close()

