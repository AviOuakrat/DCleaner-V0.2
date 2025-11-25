from pathlib import Path
import os
from decorator import timer

# Classe qui encapsule toutes les interactions d'entrée/sortie pour le traitement
# du fichier : lecture, écriture, et questions utilisateur.
class Inputs:

    user_end_line = None
    def __init__(self) -> None:
        # Initialise l'objet Inputs.
        # Affiche un message demandant à l'utilisateur de saisir le chemin du fichier
        print("Veuillez saisir le chemin du fichier de paramètrage : ")
    
    def define_file_path(self):
        # Boucle jusqu'à obtenir un chemin existant
        # Utilise pathlib.Path pour normaliser le chemin saisi par l'utilisateur
        continued = True
        while continued: 
            self.file_path = Path( input().replace('"',''))
            # Vérifie que le fichier ou dossier existe sur le système de fichiers
            if os.path.exists(self.file_path):
                continued = False
                return self.file_path
            else:
                # Si le chemin est invalide, affiche des conseils et termine le programme
                print("\n Chemin non reconnu, vérifiez que:") 
                print("   1.vous êtes bien sur la VM DataPrep")
                print("   2.le chemin ne contient pas d'espaces ou de caractères spéciaux")
                input("Appuyer sur une touche pour quitter le programme :")
                exit()


    def path_file_result(self):
        # Construit le nom du fichier résultat en ajoutant '_corrected' avant l'extension
        self.file_name_result = self.file_path.stem + '_corrected' + self.file_path.suffix
        # Retourne le chemin complet du fichier résultat (même dossier que le fichier source)
        return self.file_path.parent/self.file_name_result

    def get_path(self):
        # Renvoie le chemin du fichier saisi par l'utilisateur
        return self.file_path
    # def is_folder(self):
    #     return self.file_path + self.file_name

    def user_answer_end_line(self):
        # Demande à l'utilisateur s'il souhaite corriger les sauts de ligne
        # Valide la saisie et renvoie 1 pour Oui, 0 pour Non
        user_end_line = input("Correction des sauts de lignes ? (O/N) ")
        while True:        
            try:        
                if user_end_line not in ['O','o', 'n', 'N']:
                    # Force la répétition tant que la réponse n'est pas valide
                    raise AssertionError
                else:
                    if user_end_line in ['O', 'o']:
                        return 1
                    else:
                        return 0
            except AssertionError:
                user_end_line = input("Entrez la valeur 'O' pour Oui ou 'N' pour Non: ")

    def user_answer_extra_separator(self, separator, header):

        #         falg_separateur = input("Le séparateur détecté est-il correct ? (O/N) \n (pour voir l'entête, entrer: 'print') : ")
        #         while True:
        #             try:
        #                 if falg_separateur == 'print':
        #                     raise NameError    
        #                 elif falg_separateur not in ['O','o', 'n', 'N']:
        #                     raise AssertionError
        #                 else:
        #                     break
        #             except NameError:
        #                 print("Voici l'entête du fichier :")
        #                 print(header)
        #                 falg_separateur = input("Le séparateur détecté est-il correct ? (O/N) : ")
        #             except AssertionError:
        #                 falg_separateur = input("Entrez la valeur 'O' pour Oui ou 'N' pour Non : \n (pour voir l'entête, entrer: 'print') : ")
        #         
        #         if falg_separateur in ['N', 'n']:


        user_extra_separator = input("Correction des séparateurs en trop dans une colonne spécifique ? (O/N) ")
        while True:       
            try:    
                if user_extra_separator not in ['O', 'o', 'n', 'N']:
                    # Répète la question tant que la réponse n'est pas valide
                    raise AssertionError
                else:
                    break
            except AssertionError:
                user_extra_separator = input("Entrez la valeur 'O' pour Oui ou 'N' pour Non: ")       
            
        if user_extra_separator in ['O', 'o']:
            # Si l'utilisateur veut corriger une colonne, on lui demande laquelle
            colonne_error = input("Indiquer le nom de la colonne à traiter :\n (pour voir les colonnes, entrer: 'print') ")
            while True:                
                try:  
                    if colonne_error == 'print':
                        # Affiche la liste des colonnes et redemande
                        print('Voici les colonnes du fichier :')
                        print(header.split(separator))
                        raise NameError                               
                    elif colonne_error not in header.split(separator):
                        # Si la colonne n'existe pas dans l'entête, on notifie et redemande
                        raise PermissionError
                    else:
                        # Retourne (1, nom_colonne) pour indiquer qu'il faut traiter cette colonne
                        return 1, colonne_error
                except NameError:
                    colonne_error = input("Indiquer le nom de la colonne à traiter : ")
                except PermissionError: 
                    print("Nom de la colonne absente, veuillez renseigner un nom de colonne appartenant à la table") 
                    colonne_error = input("Indiquer le nom de la colonne à traiter :\n(pour voir les colonnes, entrer 'print') ")                     
        else:
            # Pas de correction à faire pour les séparateurs en trop
            return 0, None


    @timer("l'ouverture du fichier en stockage temporel")
    def open(self, separator, log) -> list:
        # Ouvre le fichier en mémoire temporaire (list de lignes)
        # Tente d'abord l'encodage UTF-8 puis ISO-8859-1 si nécessaire
        print("ouverture du fichier en stockage temporaire...")
        try:
            self.file_input = open(self.file_path, 'r', encoding="utf8")
            file_list = self.file_input.readlines()
            #file_list = [line.decode("utf8", "replace") for line in file_list]
            self.file_input.close()
            
        except UnicodeDecodeError:
            # Si UTF-8 échoue, on retente avec ISO-8859-1
            print("ISO-8859-1")
            self.file_input = open(self.file_path, 'r', encoding="ISO-8859-1")
            file_list = self.file_input.readlines()
            self.file_input.close()
            
        except:
            # Si aucun encodage géré ne fonctionne, on affiche un message et on quitte
            print(f"Impossible d'ouvrir le fichier car l'encoding n'est pas pris en compte")
            print(f"Encoding possible: [utf8, ISO-8859-1]")
            input("Appuyer sur une touche pour quitter le programme :")
            exit()

        # Mise à jour du log synthétique et log détaillé
        log.add("synth", f"Taille du fichier source : {os.path.getsize(self.file_path)/1000} KB\n")
        log.add("synth", f"Le fichier source contient {file_list[0].count(separator)+1} colonnes et {len(file_list)} lignes avant traitement.\n")
        # Pour le fichier log_detail, on ajoute la première ligne pour le header du fichier à traité
        log.add("detail", f"0##Entête du fichier#{file_list[0]}")
        print(f"Le fichier contient {file_list[0].count(separator)+1} colonnes et {len(file_list)} lignes avant traitement.")
        return file_list
    
    @timer("l'écriture du fichier corrigé")
    def write(self, file_list, file_path_result, separator, log):
        # Ecrit le fichier corrigé en UTF-8 et met à jour le log synthétique
        log.add("synth", f"Le fichier corrigé contient {file_list[0].count(separator)+1} colonnes et {len(file_list)} lignes après traitement.\n")
        try:
            with open(file_path_result, 'w', encoding="utf8") as file:
                file.writelines(file_list)
        except PermissionError:
            # Gestion d'erreur si le fichier est ouvert ailleurs
            print(f"Fermer le fichier '{self.file_name_result}' avant d'éxècuter le programme")
            input("Appuyer sur une touche pour quitter le programme :")
            exit()


