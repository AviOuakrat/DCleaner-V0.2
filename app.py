import sys
from input import Inputs 
from process import process
from pathlib import Path
from LogOutput import LogOutput 
from time import time
from decorator import timer

version = 0.1

# E:\Sandbox\Avi\DCleaner\Paramètrage\Parametre_DCleaner.xlsx

@timer("l'application")
def all_process():

    #TODO: log pour voir l'avancement du programme en cours.
    #TODO: temps de calcul pour chaque étape du programme.
    #TODO: Structure -> class mere Process et class fille correction erreur
    
    print("\n \n \n", f"---------- Data Quality v{version} ----------- \n\n")

    file_input = Inputs()
    file_path = file_input.define_file_path()

    # Definition du chemin de output du fichier corrigé
    file_path_result = file_input.path_file_result()

    # Initialisation des logs: fichier Détail (.csv) et fichier Synthèse (.txt)
    log = LogOutput(file_path)
    # Ouverture des 2 fichiers log et écriture de l'entête du fichier
    log.open()

    # Initialisation des process
    process_file = process(file_path, log)
    separator, header = process_file.find_separator()
    process_file.show_first_line(5, separator)


    flag_end_line = file_input.user_answer_end_line()
    flag_extra_separator, col_extra_separator = file_input.user_answer_extra_separator(separator, header)


    # Stokage du fichier dans une liste tmp: 
    # Ouverture du fichier + Stokage en liste + fermeture du fichier
    file_list = file_input.open(separator, log)

    print(" ########################### Correctif(s) ########################### ")
    log.add("synth", f"\nRécapitulatif des corrections effectuées : " + "\n")

    if flag_end_line:
        print("correction des sauts de lignes")
        file_list = process_file.correct_end_lines(file_list, separator)
    
    if flag_extra_separator:
        file_list = process_file.correct_extra_separator(file_list, separator, col_txt = col_extra_separator)

    print(process_file.is_modified)
    if process_file.is_modified == True:                                                                         
        file_input.write(file_list, file_path_result, separator, log)
    else:
        print("Le fichier source n'a pas été modifié, car il ne contient aucun atypisme sur les corrections spécifiées.")
        log.add("synth", f"Le fichier source n'a pas été modifié, car il ne contient aucun atypisme sur les corrections spécifiées.")
    
    log.close()
    

if __name__ == "__main__":
    all_process()
    input("Appuyer sur une touche pour quitter le programme :")