import os

from decorator import timer
from pprint import pprint


class process():

    is_modified = False
    def __init__(self, file_path, log) -> None:
        self.file_path=file_path
        self.log = log
        

    def get_modified(self):
        return self.is_modified
    
    @timer("la détection du séparateur")
    def find_separator(self):
        
        '''
        Detecte automatiquement le séparateur (parmis une liste de séparateurs pré-défini) d'un fichier 
        en lisant la première ligne du fichier.
        (Possibilité de paramètrer le nombre de lignes à lire avec l'arg num_lines)

        :param filename: str - chemin du fichier d'étude.
        :param num_lines: int - nombre de lignes à lire.
        :return: str - le séparateur du fichier.
        '''
        character_counts = {"#|#": 0}
        try:
            with open(self.file_path, 'r', encoding='utf8') as file:
                header = file.readline()
        except UnicodeDecodeError:
            with open(self.file_path, 'r', encoding="ISO-8859-1") as file:
                header = file.readline()
        except:
            print(f"Impossible d'ouvrir le fichier car l'encoding n'est pas pris en compte")
            print(f"Encoding possible: [utf8, ISO-8859-1]")
            input("Appuyer sur une touche pour quitter le programme :")
            exit()
        
        
        for separator in character_counts:
            character_counts[separator] += header.count(separator)

        most_common_separator = max(character_counts, key=character_counts.get)

        if character_counts[most_common_separator] == 0:
            character_counts = {"|": 0,",": 0, ";":0, "\t": 0, "µ":0, "ù":0, "~":0, "#":0, "¤":0}
            for separator in character_counts:
                character_counts[separator] += header.count(separator)

            most_common_separator = max(character_counts, key=character_counts.get)


        print(f"Séparateur détecté : '{most_common_separator}'")       
        falg_separateur = input("Le séparateur détecté est-il correct ? (O/N) \n (pour voir l'entête, entrer: 'print') : ")
        while True:
            try:
                if falg_separateur == 'print':
                    raise NameError    
                elif falg_separateur not in ['O','o', 'n', 'N']:
                    raise AssertionError
                else:
                    break
            except NameError:
                print("Voici l'entête du fichier :")
                print(header)
                falg_separateur = input("Le séparateur détecté est-il correct ? (O/N) : ")
            except AssertionError:
                falg_separateur = input("Entrez la valeur 'O' pour Oui ou 'N' pour Non : \n (pour voir l'entête, entrer: 'print') : ")

        if falg_separateur in ['N', 'n']:
            while True:
                separator_input = input("Entrer le séparateur du fichier : ")   
                if header.count(most_common_separator) > header.count(separator_input):
                    print(f"!!!!   Attention   !!!!")
                    print(f"Nombre de séparateurs '{most_common_separator}' dans l'entête: {header.count(most_common_separator)} ")
                    print(f"Nombre de séparateurs '{separator_input}' dans l'entête: {header.count(separator_input)}")
                    flag_continued = input(f"Voulez-vous garder le séparateur '{separator_input}' ? (O/N) ")
                    while True:
                        try:
                            if flag_continued not in ['O','o', 'n', 'N']:
                                raise AssertionError
                            else:
                                break
                        except AssertionError:
                            flag_continued = input("Entrez la valeur 'O' pour Oui ou 'N' pour Non: ")
                    
                    if flag_continued in ['O', 'o']:
                        most_common_separator = separator_input
                        break
                else:
                    most_common_separator = separator_input
                    break

                
                
        
        print(f"Séparateur pris en compte: '{most_common_separator}'")
        self.log.add("synth", f"Séparateur pris en compte : '{most_common_separator}'\n")
        
        return most_common_separator, header


    @timer("la visualisation des 5 premières lignes")
    def show_first_line_old(self, num_line, separator):
        file_first_line = []
        with open(self.file_path, 'r', encoding = 'utf8') as file:
            for _ in range(num_line+1):
                file_first_line.append(file.readline())
        
        # Afficher les 5 premières lignes
        #df = pd.DataFrame(list(map(lambda x: x.split(separator), file_first_line[1:num_line+1])), columns=file_first_line[0].split(separator))
        #scroll(df)
        pprint(file_first_line)
    
    @timer("la visualisation des 5 premières lignes")
    def show_first_line(self, num_line, separator):
        print('        Affichage des 5 premières lignes')
        try:
            #https://docs.python.org/3/library/codecs.html#module-codecs
            with open(self.file_path, 'r', encoding = 'utf8') as file:
                for i in range(num_line+1):
                    line = file.readline()
                    if i == 0:
                        pprint("Entête:")
                        pprint(line)
                    else:
                        pprint(f"Ligne {i}: ")
                        pprint(line)
        except UnicodeDecodeError:
            with open(self.file_path, 'r', encoding = "ISO-8859-1") as file:
                for i in range(num_line+1):
                    line = file.readline()
                    if i == 0:
                        pprint("Entête:")
                        pprint(line)
                    else:
                        pprint(f"Ligne {i}: ")
                        pprint(line)
        except:
            print(f"Impossible d'ouvrir le fichier car l'encoding n'est pas pris en compte")
            print(f"Encoding possible: [utf8, ISO-8859-1]")
            input("Appuyer sur une touche pour quitter le programme :")
            exit()
        print("\n")
                    
        
    

    @timer("la correction des sauts de lignes")
    def correct_end_lines(self, file_list, separator):
        '''
        Detecte automatiquement un saut de ligne atypique et le corrige.
        Pour cela on concatène les lignes jusqu'à avoir un nombre de séparateur égale au nombre de séparateur de la première ligne.
        Pour detecter un saut de ligne, on compare le nombre de séparateurs

        :param file_list: list - liste contenant l'ensemble du fichier avec un élement par ligne.
        :param separator: str - le séparateur du fihcier.
        :return: list - liste corrigée du fichier.
        '''

        # compte le nombre de séparateur du header         
        header = file_list[0]
        num_separator = header.count(separator)
        print(f"num_separator : {num_separator}")

        # Initialisation de la première line à intègrer dans le resultat
        result = []
        compteur_saut_ligne = 0
        compteur = 0       
        current_concatenation = "" 
        for index, line in enumerate(file_list):
            '''
            On cacatène les lignes, jusqu'à avoir le bon nombre de séparateur

            :result: la liste corrigé du fichier
            :compteur saut de ligne: compte le nombre de saut de ligne dans le fichier
            :compteur: compte le nombre de ligne dans 1 saut de ligne            
            :current_concaténation: la concaténation des lignes en 1 seul pour la correction des sauts lignes
            '''
            #print(f"itération : {index}")
            #print(current_concatenation)
            #print(f"nb separator : {current_concatenation.count(separator) + line.count(separator)}")
            if current_concatenation.count(separator) + line.count(separator) <= num_separator:
                #print(f"compteur : {compteur}")
                if compteur == 1:
                    compteur_saut_ligne += 1
                compteur += 1
                current_concatenation += line
                #print(f"compteur après if: {compteur}")
            else:
                #print(f"compteur : {compteur}")
                result.append(''.join(current_concatenation.split('\n')) + '\n')
                #'Numero_ligne|Type_Error|Description|Original_Line'
                if compteur != 1:
                    self.log.add("detail", f"{index-(compteur)+1}#saut de ligne#la ligne à été décomposées en {compteur} lignes #{file_list[index-compteur]}")
                current_concatenation = line
                compteur = 1
            
            #print('*'*50)
        # Ajouter la dernière concaténation à la liste résultante
        if compteur != 1:
            self.log.add("detail", f"{(index+1)-(compteur)+1}#saut de ligne#la ligne à été décomposées en {compteur} lignes #{file_list[index-compteur+1]}")
            result.append(''.join(current_concatenation.split('\n')))
        else: 
            result.append(''.join(current_concatenation.split('\n')))

        self.log.add("synth", f"   - Correction saut de ligne:  {compteur_saut_ligne}" + "\n")

        if compteur_saut_ligne != 0:
            self.is_modified = True

        print(f"compteur_saut_ligne : {compteur_saut_ligne}")

        

        return result
    

    @timer("de la correction des séparateurs en trop")
    def correct_extra_separator(self, file_list, separator, col_txt):
        '''
        On supprime les lignes qui contiennent trop de séparateurs. 
        #TODO: Trouver une solution pour corriger les séparateurs en trop.
        '''
        header = file_list[0]
        num_separator = header.count(separator)

        header_list = header.split(separator)
        index_col_txt = header_list.index(col_txt)

        result = []
        compteur_separateur_en_trop = 0
        for index, line in enumerate(file_list): 
            if line.count(separator) > num_separator:
                compteur_separateur_en_trop += 1
                num_extra_separator = line.count(separator)-num_separator
                self.log.add("detail", f"{index}#separateur en trop#la ligne contient {num_extra_separator} separateur(s) en trop#{line}"+ "\n")

                # Correction des separateurs en trop
                new_line = line.split(separator)
                nouvel_element = "".join(new_line[index_col_txt:index_col_txt+num_extra_separator+1])                
                new_line[index_col_txt:index_col_txt+num_extra_separator+1] = [nouvel_element]
                new_line = separator.join(new_line)
                result.append(new_line)
            else:
                result.append(line)

        self.log.add("synth", f"   - Correction séparateur en trop: {compteur_separateur_en_trop}" + "\n")
        if compteur_separateur_en_trop!=0:
            self.is_modified = True
            
     
        return result
    
    
