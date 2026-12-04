# -*- coding: utf-8 -*-
"""Vignettes (affiches) des fiches.

Une vignette est enregistrée **dans le fichier JSON** sous forme d'URI de
données : ``data:image/jpeg;base64,…``. Elle est donc transportée par les
boutons Exporter / Importer, comme le reste des fiches.

L'image est réduite à l'enregistrement (largeur 360 px au maximum) quand
Pillow est disponible ; sinon elle est conservée telle quelle.

Pour l'affichage, Kivy a besoin d'un fichier : :func:`chemin_cache` dépose les
octets une fois dans le dossier de l'application, sous un nom tiré de leur
empreinte, et renvoie le chemin.
"""

import base64
import binascii
import hashlib
import io
import os
from pathlib import Path

PREFIXE = "data:image/"

# Réduction appliquée aux images un peu lourdes (affiches de site web).
LARGEUR_MAX = 360
HAUTEUR_MAX = 540
QUALITE = 78
OCTETS_MAXIMUM = 8_000_000

_SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)

_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
}

# Mémoire courte : évite de redécoder la même image à chaque rafraîchissement.
_MEMO = {}


def type_image(octets):
    """Devine le type d'image d'après ses premiers octets (None si inconnu)."""
    if not octets:
        return None
    for signature, mime in _SIGNATURES:
        if octets.startswith(signature):
            return mime
    if octets[:4] == b"RIFF" and octets[8:12] == b"WEBP":
        return "image/webp"
    return None


def _reduire(octets):
    """Réduit une image avec Pillow. Renvoie (octets, mime) ou None."""
    try:
        from PIL import Image
    except Exception:  # Pillow absent : on garde l'image d'origine
        return None
    try:
        image = Image.open(io.BytesIO(octets))
        image.load()
        if getattr(image, "is_animated", False):
            return None  # une image animée perdrait ses images
        if image.mode in ("RGBA", "LA", "P"):
            # Un fond blanc évite un aplat noir à la place de la transparence.
            fond = Image.new("RGB", image.size, (255, 255, 255))
            image = image.convert("RGBA")
            fond.paste(image, mask=image.split()[-1])
            image = fond
        elif image.mode != "RGB":
            image = image.convert("RGB")
        image.thumbnail((LARGEUR_MAX, HAUTEUR_MAX), Image.LANCZOS)
        tampon = io.BytesIO()
        image.save(tampon, format="JPEG", quality=QUALITE, optimize=True)
    except Exception:
        return None
    reduits = tampon.getvalue()
    if len(reduits) >= len(octets):
        return None
    return reduits, "image/jpeg"


def encoder(octets):
    """Transforme des octets d'image en URI de données prête à enregistrer.

    Lève ``ValueError`` si les octets ne sont pas une image reconnue.
    """
    if not isinstance(octets, (bytes, bytearray)):
        raise ValueError("Le téléchargement n'a rien renvoyé d'exploitable.")
    octets = bytes(octets)
    if len(octets) > OCTETS_MAXIMUM:
        raise ValueError("Cette image est trop lourde (8 Mo maximum).")
    mime = type_image(octets)
    if mime is None:
        raise ValueError(
            "Ce lien ne pointe pas vers une image (JPEG, PNG, GIF ou WEBP). "
            "Vérifie que l'adresse se termine bien par .jpg, .png…"
        )
    reduction = _reduire(octets)
    if reduction is not None:
        octets, mime = reduction
    return f"data:{mime};base64," + base64.b64encode(octets).decode("ascii")


def decoder(texte):
    """Renvoie les octets d'une vignette enregistrée (None si illisible)."""
    if not isinstance(texte, str) or not texte.startswith(PREFIXE):
        return None
    entete, _, contenu = texte.partition(",")
    if ";base64" not in entete or not contenu:
        return None
    try:
        octets = base64.b64decode(contenu, validate=False)
    except (binascii.Error, ValueError):
        return None
    return octets or None


def est_valide(texte):
    """Vrai si le texte est une vignette complète et reconnue."""
    octets = decoder(texte)
    return bool(octets) and type_image(octets) is not None


def chemin_cache(texte, dossier):
    """Écrit la vignette dans ``dossier`` et renvoie son chemin (ou None).

    Le nom du fichier est l'empreinte de l'image : une vignette remplacée prend
    donc un nouveau nom et Kivy ne ressert pas l'ancienne.
    """
    octets = decoder(texte)
    if not octets:
        return None
    mime = type_image(octets)
    if mime is None:
        return None
    dossier = Path(dossier)
    empreinte = hashlib.sha1(octets).hexdigest()
    cle = (str(dossier), empreinte)
    if cle in _MEMO:
        return _MEMO[cle]
    chemin = dossier / (empreinte + _EXTENSIONS.get(mime, ".jpg"))
    if not chemin.exists():
        try:
            dossier.mkdir(parents=True, exist_ok=True)
            temporaire = chemin.with_name(chemin.name + ".tmp")
            temporaire.write_bytes(octets)
            os.replace(temporaire, chemin)
        except OSError:
            return None
    _MEMO[cle] = chemin
    return chemin


def poids(texte):
    """Poids approximatif de la vignette, en kilo-octets (pour les messages)."""
    octets = decoder(texte)
    if not octets:
        return 0
    return max(1, round(len(octets) / 1024))
