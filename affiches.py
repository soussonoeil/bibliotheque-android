# -*- coding: utf-8 -*-
"""Recherche d'affiches à partir d'un titre, sans clé d'API.

Deux sources publiques sont interrogées, dans cet ordre :

1. **TVMaze** (séries) : vraies affiches verticales, réponse rapide ;
2. **Wikipédia** en français puis en anglais : image d'illustration de
   l'article (l'affiche du film le plus souvent, un logo pour certaines séries).

Les images non libres de Wikipédia (affiches de films) ne sont renvoyées que si
l'on demande toutes les licences : c'est le rôle de ``pilicense=any``.

Ce module ne fait aucun réseau : il construit les adresses et lit les réponses,
ce qui le rend testable sans Kivy.
"""

import html
import json
import re
import unicodedata
from urllib.parse import quote_plus

TAILLE = 520
LIMITE = 8
LANGUES = ("fr", "en")
SOURCES = ("tvmaze", "fr", "en")

_UTM = re.compile(r"[?&]utm_[^&]*")
_ANNEE = re.compile(r"\b(19\d{2}|20\d{2})\b")
_BALISES = re.compile(r"<[^>]+>")

_MOTS_AFFICHE = ("affiche", "poster")
_MOTS_LOGO = ("logo", "wordmark", "titre_", "_titre")
_MOTS_FILM = (
    "film",
    "série",
    "serie",
    "téléfilm",
    "telefilm",
    "documentaire",
    "animation",
    "anime",
    "manga",
)
_MOTS_HORS_SUJET = ("homonymie", "album", "bande originale", "bande-originale", "single")
_ARTICLES = ("le", "la", "les", "un", "une", "des", "du", "de", "the", "a", "an", "of")


def url_recherche(titre, langue="fr", limite=LIMITE):
    """Adresse Wikipédia : pages correspondantes + image d'illustration."""
    return (
        f"https://{langue}.wikipedia.org/w/api.php?action=query&format=json&formatversion=2"
        f"&generator=search&gsrsearch={quote_plus(titre)}&gsrnamespace=0&gsrlimit={int(limite)}"
        f"&prop=pageimages|extracts&piprop=thumbnail|name"
        f"&pithumbsize={TAILLE}&pilicense=any"
        f"&exintro=1&explaintext=1&exsentences=1&redirects=1"
    )


def url_tvmaze(titre):
    """Adresse TVMaze : séries dont le nom correspond au titre."""
    return f"https://api.tvmaze.com/search/shows?q={quote_plus(titre)}"


def nettoyer(url):
    """Retire les paramètres de suivi des adresses d'images Wikimedia."""
    if not isinstance(url, str) or not url:
        return ""
    return _UTM.sub("", url).rstrip("?&")


def _texte(sans_balises):
    return re.sub(r"\s+", " ", html.unescape(_BALISES.sub(" ", str(sans_balises or "")))).strip()


def _normaliser(texte):
    texte = unicodedata.normalize("NFKD", str(texte or ""))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texte.casefold()).strip()


def _annee(texte):
    trouve = _ANNEE.search(str(texte or ""))
    return trouve.group(1) if trouve else ""


def _json(donnees):
    if isinstance(donnees, (bytes, bytearray)):
        donnees = donnees.decode("utf-8", "replace")
    if not isinstance(donnees, str):
        return None
    try:
        return json.loads(donnees)
    except ValueError:
        return None


def analyser(donnees, langue="fr"):
    """Transforme une réponse Wikipédia en liste de propositions."""
    brut = _json(donnees)
    if not isinstance(brut, dict):
        return []
    pages = (brut.get("query") or {}).get("pages") or []
    if not isinstance(pages, list):
        return []

    propositions = []
    vues = set()
    for page in pages:
        if not isinstance(page, dict):
            continue
        titre = str(page.get("title") or "").strip()
        image = nettoyer((page.get("thumbnail") or {}).get("source"))
        if not titre or not image or image in vues:
            continue
        vues.add(image)
        extrait = re.sub(r"\s+", " ", str(page.get("extract") or "")).strip()
        propositions.append(
            {
                "titre": titre,
                "annee": _annee(extrait) or _annee(titre),
                "image": image,
                "fichier": str(page.get("pageimage") or ""),
                "extrait": extrait[:160],
                "source": f"wikipedia:{langue}",
            }
        )
    return propositions


def analyser_tvmaze(donnees):
    """Transforme une réponse TVMaze en liste de propositions."""
    brut = _json(donnees)
    if not isinstance(brut, list):
        return []
    propositions = []
    vues = set()
    for entree in brut:
        if not isinstance(entree, dict):
            continue
        serie = entree.get("show")
        if not isinstance(serie, dict):
            continue
        titre = str(serie.get("name") or "").strip()
        image = serie.get("image") if isinstance(serie.get("image"), dict) else {}
        adresse = nettoyer(image.get("original") or image.get("medium"))
        if not titre or not adresse or adresse in vues:
            continue
        vues.add(adresse)
        propositions.append(
            {
                "titre": titre,
                "annee": _annee(serie.get("premiered")) or _annee(serie.get("ended")),
                "image": adresse,
                "fichier": "",
                "extrait": _texte(serie.get("summary"))[:160],
                "source": "tvmaze",
            }
        )
    return propositions


def _mots(texte):
    return [mot for mot in _normaliser(texte).split() if mot]


def _significatifs(mots):
    return [mot for mot in mots if mot not in _ARTICLES]


def priorite(proposition, recherche=""):
    """Note de tri : plus c'est petit, plus la proposition correspond au titre.

    Le titre de la page compte d'abord (correspondance exacte, mots du titre
    demandé, puis proportion de mots retrouvés), ensuite la nature de l'image
    (affiche / poster plutôt que logo) et le contexte (film ou série, pas album
    ni homonymie).
    """
    fichier = str(proposition.get("fichier") or "").casefold()
    extrait = _normaliser(proposition.get("extrait"))
    titre = _normaliser(proposition.get("titre"))
    note = 0

    demande_mots = _significatifs(_mots(recherche))
    titre_mots = _significatifs(_mots(titre))
    if demande_mots and titre_mots:
        if titre == _normaliser(recherche):
            note -= 7
        elif titre_mots == demande_mots:
            note -= 5
        elif all(mot in titre_mots for mot in demande_mots):
            note -= 3
        else:
            communs = len(set(demande_mots) & set(titre_mots))
            note += round(4 * (1 - communs / len(demande_mots)))
    elif demande_mots:
        note += 2

    if any(mot in fichier for mot in _MOTS_AFFICHE):
        note -= 3
    if any(mot in fichier for mot in _MOTS_LOGO):
        note += 1
    if demande_mots:
        # Une image dont le nom reprend le titre (Amélie…) concerne l'œuvre ;
        # une photo d'acteur, non.
        noms = _normaliser(fichier)
        retenus = sum(1 for mot in demande_mots if len(mot) >= 3 and mot in noms)
        note -= min(2, retenus)
    if any(mot in extrait for mot in _MOTS_FILM):
        note -= 1
    if any(mot in extrait for mot in _MOTS_HORS_SUJET):
        note += 3
    if "(homonymie)" in titre:
        note += 4
    if "(film" in titre or "(série" in titre or "(serie" in titre:
        note -= 1
    return note


def trier(propositions, recherche=""):
    """Trie sans perdre l'ordre de pertinence renvoyé par la recherche."""
    return sorted(propositions, key=lambda p: priorite(p, recherche))


def libelle(proposition, largeur=78):
    """Deux lignes lisibles pour un bouton : titre, puis année + contexte."""
    titre = proposition.get("titre") or ""
    details = []
    if proposition.get("annee"):
        details.append(proposition["annee"])
    extrait = (proposition.get("extrait") or "").strip()
    if extrait:
        details.append(extrait)
    resume = " · ".join(details)
    if len(resume) > largeur * 2:
        resume = resume[: largeur * 2].rstrip() + "…"
    return f"{titre}\n{resume}" if resume else titre
