# -*- coding: utf-8 -*-
"""Remplissage automatique des fiches : informations et résumé.

Deux sources publiques, sans clé :

- **TVMaze** pour les séries : nombre de saisons, épisodes par saison, statut
  et prochaine saison annoncée ;
- **Wikipédia en français** pour le résumé (début de l'article) et, pour un
  film, pour l'année, la durée et le genre (encadré de l'article).

Ce module ne fait aucun réseau : il construit les adresses et lit les réponses,
ce qui le rend testable hors de l'application.
"""

import html
import json
import re
import unicodedata
from urllib.parse import quote_plus

LANGUE = "fr"
PHRASES_RESUME = 3
GENRES_MAXIMUM = 3

_STATUTS = {
    "running": "En cours",
    "ended": "Terminée",
    "canceled": "Annulée",
    "cancelled": "Annulée",
    "in development": "En développement",
    "to be determined": "À déterminer",
}

_MOIS = {
    "01": "janvier", "02": "février", "03": "mars", "04": "avril",
    "05": "mai", "06": "juin", "07": "juillet", "08": "août",
    "09": "septembre", "10": "octobre", "11": "novembre", "12": "décembre",
}


# --------------------------------------------------------------------------
# Adresses
# --------------------------------------------------------------------------
def url_recherche_serie(titre):
    return "https://api.tvmaze.com/search/shows?q=" + quote_plus(titre)


def url_serie(identifiant):
    return f"https://api.tvmaze.com/shows/{int(identifiant)}?embed[]=seasons&embed[]=nextepisode"


def url_page(titre, langue=LANGUE):
    """Page Wikipédia : résumé (3 phrases) + texte wiki pour l'encadré."""
    return (
        f"https://{langue}.wikipedia.org/w/api.php?action=query&format=json&formatversion=2"
        f"&titles={quote_plus(titre)}&redirects=1"
        f"&prop=extracts|revisions&exintro=1&explaintext=1&exsentences={PHRASES_RESUME}"
        f"&rvprop=content&rvslots=main"
    )


# --------------------------------------------------------------------------
# Lecture des réponses
# --------------------------------------------------------------------------
def _charger(donnees):
    if isinstance(donnees, (bytes, bytearray)):
        donnees = donnees.decode("utf-8", "replace")
    if not isinstance(donnees, str):
        return None
    try:
        return json.loads(donnees)
    except ValueError:
        return None


def _normaliser(texte):
    return re.sub(r"[^a-z0-9]+", " ", str(texte or "").casefold()).strip()


def _cle(texte):
    """« Année de sortie » → « annee_de_sortie » (accents repliés)."""
    texte = unicodedata.normalize("NFKD", str(texte or ""))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = re.sub(r"[^a-z0-9]+", "_", texte.casefold()).strip("_")
    return texte


def choisir_serie(donnees, titre):
    """Renvoie la série TVMaze la plus proche du titre (dict réduit) ou None."""
    brut = _charger(donnees)
    if not isinstance(brut, list):
        return None
    souhaite = _normaliser(titre)
    meilleure = None
    meilleure_note = 99
    for entree in brut:
        serie = (entree or {}).get("show") if isinstance(entree, dict) else None
        if not isinstance(serie, dict):
            continue
        nom = str(serie.get("name") or "")
        if not nom:
            continue
        propre = _normaliser(nom)
        if propre == souhaite:
            note = 0
        elif propre.startswith(souhaite) or souhaite in propre:
            note = 1
        else:
            note = 2
        if note < meilleure_note:
            meilleure, meilleure_note = serie, note
    if not meilleure:
        return None
    return {
        "id": meilleure.get("id"),
        "nom": str(meilleure.get("name") or ""),
        "statut": str(meilleure.get("status") or ""),
        "premiere": str(meilleure.get("premiered") or ""),
    }


def _date_francaise(texte):
    """« 2026-01-05 » → « 5 janvier 2026 »."""
    trouve = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(texte or ""))
    if not trouve:
        return ""
    annee, mois, jour = trouve.groups()
    return f"{int(jour)} {_MOIS.get(mois, mois)} {annee}"


def analyser_serie(donnees):
    """Lit la fiche TVMaze (saisons + prochain épisode) et renvoie un résumé."""
    brut = _charger(donnees)
    if not isinstance(brut, dict):
        return None
    saisons = (brut.get("_embedded") or {}).get("seasons") or []
    utiles = []
    for saison in saisons:
        if not isinstance(saison, dict):
            continue
        numero = saison.get("number")
        if not isinstance(numero, int) or numero < 1:
            continue
        utiles.append(
            {
                "numero": numero,
                "episodes": saison.get("episodeOrder"),
                "premiere": str(saison.get("premiereDate") or ""),
            }
        )
    utiles.sort(key=lambda element: element["numero"])
    prochain = (brut.get("_embedded") or {}).get("nextepisode") or {}
    return {
        "titre": str(brut.get("name") or ""),
        "annee": (str(brut.get("premiered") or "")[:4]),
        "saisons": utiles,
        "statut": str(brut.get("status") or ""),
        "prochain": {
            "date": str(prochain.get("airdate") or ""),
            "saison": prochain.get("season"),
            "episode": prochain.get("number"),
        },
        "genre": [str(g) for g in (brut.get("genres") or [])],
    }


def analyser_page(donnees):
    """Lit une réponse Wikipédia : résumé + encadré (infobox)."""
    brut = _charger(donnees)
    if not isinstance(brut, dict):
        return None
    pages = (brut.get("query") or {}).get("pages") or []
    if not pages or not isinstance(pages, list):
        return None
    page = pages[0]
    if not isinstance(page, dict) or page.get("missing"):
        return None
    contenu = ""
    revisions = page.get("revisions") or []
    if revisions:
        contenu = ((revisions[0].get("slots") or {}).get("main") or {}).get("content") or ""
    return {
        "titre": str(page.get("title") or ""),
        "resume": re.sub(r"\s+", " ", str(page.get("extract") or "")).strip(),
        "infobox": parametres_infobox(_bloc_infobox(contenu)),
        "texte": contenu,
    }


# --------------------------------------------------------------------------
# Nettoyage du texte wiki
# --------------------------------------------------------------------------
def _bloc_infobox(texte):
    """Extrait le premier modèle d'encadré, en équilibrant les accolades."""
    debut = texte.find("{{Infobox")
    if debut < 0:
        return ""
    profondeur = 0
    position = debut
    while position < len(texte) - 1:
        if texte[position:position + 2] == "{{":
            profondeur += 1
            position += 2
            continue
        if texte[position:position + 2] == "}}":
            profondeur -= 1
            position += 2
            if profondeur <= 0:
                return texte[debut:position]
            continue
        position += 1
    return texte[debut:]


def parametres_infobox(bloc):
    """Transforme un modèle en dictionnaire de paramètres."""
    parametres = {}
    for ligne in bloc.splitlines():
        trouve = re.match(r"\s*\|\s*([^=|]+?)\s*=\s*(.*)$", ligne)
        if trouve:
            parametres[_cle(trouve.group(1))] = trouve.group(2).strip()
    return parametres


def _valeur(parametres, *mots):
    """Premier paramètre dont le nom contient l'un des mots cherchés."""
    for cle, valeur in parametres.items():
        for mot in mots:
            if mot in cle:
                return valeur
    return ""


def _sans_balises(texte):
    texte = re.sub(r"<!--.*?-->", "", texte, flags=re.S)
    texte = re.sub(r"<ref[^>]*/\s*>", "", texte)
    texte = re.sub(r"<ref.*?</ref>", "", texte, flags=re.S)
    texte = re.sub(r"<br\s*/?>", ", ", texte, flags=re.I)
    texte = re.sub(r"<[^>]+>", " ", texte)
    return texte


def _liens(texte):
    def remplacer(trouve):
        contenu = trouve.group(1)
        return contenu.split("|")[-1].strip()

    precedent = None
    while precedent != texte:
        precedent = texte
        texte = re.sub(r"\[\[([^\[\]]+)\]\]", remplacer, texte)
    return texte


def _modeles(texte):
    """Retire les modèles les plus courants : {{unité}}, {{lang}}, {{date}}…"""
    motif = re.compile(r"\{\{([^{}]*?)\}\}")

    def remplacer(trouve):
        morceaux = [m.strip() for m in trouve.group(1).split("|")]
        nom = morceaux[0].casefold() if morceaux else ""
        valeurs = [m for m in morceaux[1:] if "=" not in m]
        if nom in (",", "·", "•"):
            return ","
        if nom in ("unité", "unite", "nombre", "formatnum"):
            return " ".join(valeurs)
        if nom in ("lang", "langue", "lang-en", "langue_en"):
            return valeurs[-1] if valeurs else ""
        if nom in ("date", "dt", "date-", "date de sortie"):
            for valeur in valeurs:
                if re.fullmatch(r"\d{4}", valeur):
                    return valeur
            return valeurs[0] if valeurs else ""
        if nom in ("drapeau", "flag", "drapeau pays"):
            return ""
        return valeurs[-1] if valeurs else ""

    precedent = None
    while precedent != texte:
        precedent = texte
        texte = motif.sub(remplacer, texte)
    return texte


def nettoyer(texte):
    """Rend lisible un extrait de texte wiki (durée, genre, année…)."""
    texte = _sans_balises(str(texte or ""))
    texte = _liens(texte)
    texte = _modeles(texte)
    texte = _sans_balises(texte)
    texte = html.unescape(texte)
    texte = re.sub(r"\s+", " ", texte).strip()
    return texte.strip(" ,;.:")


# --------------------------------------------------------------------------
# Mise en forme
# --------------------------------------------------------------------------
def duree_lisible(minutes):
    """163 → « 2 h 43 »."""
    if not isinstance(minutes, int) or minutes <= 0:
        return ""
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60:02d}"


def _minutes(texte):
    propre = nettoyer(texte)
    trouve = re.search(r"(\d+)\s*(?:minutes?|min)\b", propre, re.I)
    if trouve:
        return int(trouve.group(1))
    trouve = re.search(r"(\d+)\s*h\s*(\d{1,2})", propre, re.I)
    if trouve:
        return int(trouve.group(1)) * 60 + int(trouve.group(2))
    trouve = re.search(r"\b(\d{1,3})\s*min", propre, re.I)
    return int(trouve.group(1)) if trouve else 0


def _annee(texte, exclues=()):
    """Première année trouvée, en évitant celles du titre (Blade Runner 2049)."""
    for trouve in re.finditer(r"\b(18\d{2}|19\d{2}|20\d{2})\b", nettoyer(texte)):
        valeur = trouve.group(1)
        if valeur not in exclues:
            return valeur
    return ""


def _genres(texte):
    propre = nettoyer(texte)
    morceaux = [m.strip() for m in re.split(r"[,;/]| et ", propre) if m.strip()]
    gardes = []
    for morceau in morceaux:
        if len(morceau) < 3:
            continue
        morceau = morceau[0].upper() + morceau[1:]
        if morceau.casefold() not in {g.casefold() for g in gardes}:
            gardes.append(morceau)
    return gardes[:GENRES_MAXIMUM]


def statut_francais(statut):
    return _STATUTS.get(_normaliser(statut), "")


def suite_serie(fiche):
    """Phrase sur la suite : saison annoncée, épisode à venir, fin de série."""
    statut = statut_francais(fiche.get("statut"))
    saisons = fiche.get("saisons") or []
    prochain = fiche.get("prochain") or {}
    if statut == "En cours":
        derniere = saisons[-1] if saisons else None
        if derniere and not derniere.get("premiere"):
            return f"Saison {derniere['numero']} à venir (pas encore de date)"
        if prochain.get("date"):
            return "Prochain épisode le " + _date_francaise(prochain["date"])
        return "En cours de diffusion"
    if statut in ("Terminée", "Annulée"):
        fin = ""
        if saisons:
            fin = str(saisons[-1].get("premiere") or "")[:4]
        return f"Série terminée en {fin}" if fin else "Série terminée"
    if statut == "En développement":
        return "En développement"
    if statut == "À déterminer":
        return "Suite à déterminer"
    return ""


def lignes_serie(fiche):
    """Lignes d'informations pour une série (une information par ligne)."""
    if not fiche:
        return []
    saisons = fiche.get("saisons") or []
    lignes = []
    if saisons:
        lignes.append(f"Saisons : {len(saisons)}")
        episodes = [
            str(s.get("episodes")) if s.get("episodes") else "?"
            for s in saisons
        ]
        lignes.append("Épisodes par saison : " + ", ".join(episodes))
    statut = statut_francais(fiche.get("statut"))
    if statut:
        lignes.append(f"Statut : {statut}")
    suite = suite_serie(fiche)
    if suite:
        lignes.append(f"Suite : {suite}")
    return lignes


def lignes_film(page):
    """Lignes d'informations pour un film : année, durée, genre."""
    if not page:
        return []
    infobox = page.get("infobox") or {}
    lignes = []
    exclusions = set(re.findall(r"\b(18\d{2}|19\d{2}|20\d{2})\b", str(page.get("titre") or "")))
    valeur_annee = _valeur(infobox, "annee_de_sortie", "annee", "date_de_sortie", "sortie", "date")
    annee = _annee(valeur_annee, exclusions) or _annee(page.get("resume"), exclusions)
    if annee:
        lignes.append(f"Année : {annee}")
    minutes = _minutes(_valeur(infobox, "duree"))
    if minutes:
        lignes.append(f"Durée : {duree_lisible(minutes)}")
    genres = _genres(_valeur(infobox, "genre"))
    if genres:
        lignes.append("Genre : " + ", ".join(genres))
    return lignes


def resume_lisible(page, maximum=700):
    """Résumé du début d'article, nettoyé et borné."""
    resume = re.sub(r"\s+", " ", str((page or {}).get("resume") or "")).strip()
    if len(resume) > maximum:
        coupe = resume[:maximum]
        point = coupe.rfind(".")
        resume = (coupe[:point + 1] if point > maximum // 2 else coupe).strip()
    return resume
