DCleaner - README

But du projet

DCleaner est un utilitaire simple de « data cleaning » conçu pour détecter et corriger deux types d'anomalies dans des fichiers plat (CSV/texte) :
- Sauts de ligne non attendus au sein d'enregistrements ;
- Séparateurs en trop dans une colonne donnée.

Le programme propose une interaction console guidée : détection du séparateur, affichage de l'entête, option de correction (sauts de lignes et/ou colonnes spécifiques) et génération de fichiers logs détaillés.

Prérequis

- Python 3.8+
- Packages : tqdm (pour l'affichage de la progression)
- Optionnel (pour detection automatique d'encodage recommandée) : chardet ou charset-normalizer

Installation rapide

1. Créer un environnement virtuel (recommandé)
   python -m venv venv
   venv\Scripts\activate (Windows)
2. Installer les dépendances
   pip install tqdm chardet

Utilisation

1. Placer le fichier source accessible depuis la VM.
2. Lancer le script principal : python app.py
3. Suivre les questions affichées : chemin du fichier, validation du séparateur, corrections souhaitées.
4. Si des corrections sont appliquées, un fichier *_corrected.* est créé dans le même dossier, ainsi que deux logs : *_Log_Synthèse.txt et *_Log_Detail.csv.

Structure des fichiers

- app.py : point d'entrée. Orchestration du flux (saisie, détection, corrections, écriture des résultats et logs).
- input.py : gestion des interactions utilisateur et lecture/écriture de fichiers.
- process.py : logique de détection du séparateur, affichage des premières lignes et corrections (sauts de ligne, séparateurs en trop).
- LogOutput.py : génération et écriture des fichiers de log synthétique et détaillé.
- decorator.py : décorateur simple pour mesurer et afficher le temps d'exécution des étapes.

Fichiers de sortie

- <source>_corrected.<ext> : fichier corrigé (si modifications réalisées).
- <source>_Log_Synthèse.txt : synthèse d'exécution.
- <source>_Log_Detail.csv : log détaillé des erreurs/corrections.

Détection automatique d'encodage (recommandation)

Le code actuel tente UTF-8 puis ISO-8859-1. Pour une détection plus robuste, il est recommandé d'utiliser la librairie "chardet" (ou "charset-normalizer") pour déterminer l'encodage du fichier avant de l'ouvrir.

Méthode recommandée (résumé) :
- Lire un échantillon binaire en tête de fichier (par ex. 32 KB).
- Appeler chardet.detect(sample) pour obtenir l'encodage probable et la confiance.
- Si la confiance est suffisante (ex. > 0.6) ouvrir le fichier avec cet encodage, sinon retomber sur une stratégie de secours (utf-8 puis ISO-8859-1).

Exemple (à intégrer dans input.open et nelle detection dans process.find_separator) :
- Installer chardet : pip install chardet
- Avant d'ouvrir en texte, faire :
  with open(path, 'rb') as f:
      sample = f.read(32768)
  detected = chardet.detect(sample)
  encoding = detected.get('encoding')
  confidence = detected.get('confidence', 0)
  if encoding and confidence > 0.6:
      open(..., encoding=encoding)
  else:
      essayer utf-8 puis iso-8859-1

Remarques et bonnes pratiques

- Tester sur des copies des fichiers sources avant d'exécuter sur les originaux.
- Si le fichier est volumineux, vérifier la mémoire disponible : le programme charge le fichier en mémoire (list de lignes).
- Adapter la confiance seuil ou le sample size si nécessaire selon la diversité des fichiers rencontrés.

Support

Pour toute question sur l'usage ou proposition d'amélioration (détection d'autres anomalies, prise en charge d'entrées plus volumineuses, encodages additionnels), ouvrir une issue ou me demander directement les modifications.
