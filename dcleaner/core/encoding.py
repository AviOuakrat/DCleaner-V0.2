"""---------------------- DETECTION D'ENCODAGE ----------------------

Position dans le projet : `encoding.py` est une fonction indépendante (`detect_encoding_candidates`) qui sert à détecter l'encodage des fichiers
input fournis par l'utilisateur dans la GUI, avant leur lecture. Elle ne dépend d'aucun autre module de `core/` et ne connaît ni `FileService` ni
`Process` — ce sont eux qui l'appellent, pas l'inverse.

Détection automatique d'encodage via chardet, partagée entre `file_service.py` (lecture complète du fichier) et `process.py` (lecture partielle pour la
détection du séparateur et l'aperçu) — pour que les deux lisent toujours un même fichier avec le même encodage, plutôt que de dupliquer cette logique
à deux endroits et risquer qu'ils divergent.
"""

import chardet

# Méthode recommandée par README.md ("Détection automatique d'encodage") :
# un échantillon de 32 Ko en tête de fichier suffit à chardet pour détecter
# l'encodage sans avoir à lire tout le fichier juste pour ça.
SAMPLE_SIZE = 32768
CONFIDENCE_THRESHOLD = 0.6


def detect_encoding_candidates(file_path) -> list:
    """
    file_path : chemin du fichier à analyser.
    """
    # Retient l'encodage détecté par chardet en premier candidat s'il est
    # assez fiable, puis ajoute le repli utf8/ISO-8859-1 pour les cas où la
    # confiance est insuffisante ou où l'encodage détecté échoue quand même
    # à la lecture réelle (l'échantillon ne couvre pas tout le fichier).
    with open(file_path, "rb") as file_input:
        sample = file_input.read(SAMPLE_SIZE)

    detected = chardet.detect(sample)
    detected_encoding = detected.get("encoding")
    confidence = detected.get("confidence") or 0

    candidates = []
    if detected_encoding and confidence > CONFIDENCE_THRESHOLD:
        candidates.append(detected_encoding)
    for fallback_encoding in ("utf8", "ISO-8859-1"):
        if fallback_encoding not in candidates:
            candidates.append(fallback_encoding)
    return candidates
