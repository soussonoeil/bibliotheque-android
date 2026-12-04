# -*- coding: utf-8 -*-
"""Ma bibliothèque — version Android (Kivy).

Champs : titre, type, statut, informations (texte libre), résumé et vignette
(affiche facultative, récupérée depuis un lien https://).
Un bouton « Compléter la fiche automatiquement » remplit les informations
(saisons, épisodes, statut pour une série ; année, durée, genre pour un film)
et le résumé, à partir du titre.
Un écran de lecture défilable permet de lire les résumés longs, et deux
boutons Exporter/Importer sauvegardent ou restaurent les fiches (copier-coller).
"""

import json
import uuid
from pathlib import Path

from kivy.app import App
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.network.urlrequest import UrlRequest
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.image import Image as ImageKivy
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from affiches import (
    analyser,
    analyser_tvmaze,
    libelle,
    trier,
    url_recherche,
    url_tvmaze,
)
from donnees import STATUTS, TYPES, charger, element_normalise, sauvegarder
from fiches import (
    analyser_page,
    analyser_serie,
    choisir_serie,
    lignes_film,
    lignes_serie,
    resume_lisible,
    url_page,
    url_recherche_serie,
    url_serie,
)
from vignettes import chemin_cache, encoder

FOND = (0.09, 0.10, 0.13, 1)
CARTE = (0.15, 0.17, 0.22, 1)
CHAMP = (0.17, 0.19, 0.24, 1)
TEXTE = (0.95, 0.96, 0.98, 1)
GRIS = (0.63, 0.66, 0.72, 1)
RESUME = (0.80, 0.82, 0.86, 1)
ACCENT = (0.30, 0.55, 1.0, 1)
ROUGE = (0.88, 0.30, 0.30, 1)

# Certains services refusent les requêtes sans navigateur : on s'annonce.
ENTETES = {
    "User-Agent": "Mozilla/5.0 (Linux; Android) MaBibliotheque/1.1",
    "Accept": "application/json,image/*,*/*;q=0.8",
}


def etiquette(contenu, taille, couleur, hauteur, centree=False, couper=False):
    """Label à hauteur fixe, aligné à gauche (ou centré) et tronqué au besoin."""
    label = Label(
        text=contenu,
        font_size=taille,
        color=couleur,
        halign="center" if centree else "left",
        valign="middle",
        size_hint_y=None,
        height=hauteur,
        shorten=couper,
    )

    def ajuster(*_args):
        label.text_size = (max(dp(1), label.width), label.height)

    label.bind(size=ajuster)
    ajuster()
    return label


class LabelTexte(Label):
    """Label qui se replie et grandit tout seul (pour la lecture)."""

    def __init__(self, texte, taille, couleur, **kwargs):
        super().__init__(
            text=texte,
            font_size=taille,
            color=couleur,
            size_hint_y=None,
            halign="left",
            valign="top",
            **kwargs,
        )
        self.bind(width=self._sur_largeur)
        self.bind(texture_size=self._sur_texture)
        self._sur_largeur()

    def _sur_largeur(self, *_args):
        self.text_size = (max(dp(1), self.width), None)

    def _sur_texture(self, *_args):
        self.height = max(dp(1), self.texture_size[1])


class Carte(BoxLayout):
    """Une ligne de la bibliothèque : vignette, titre, type, informations, résumé."""

    def __init__(self, contenu, ouvrir, dossier_vignettes, **kwargs):
        super().__init__(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(144),
            padding=[dp(10), dp(8)],
            spacing=dp(6),
            **kwargs,
        )
        self.contenu = contenu
        with self.canvas.before:
            Color(*CARTE)
            self.fond = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
        self.bind(pos=self._placer, size=self._placer)

        vignette = chemin_cache(contenu.get("vignette", ""), dossier_vignettes)
        if vignette:
            colonne_image = BoxLayout(
                orientation="vertical",
                size_hint=(None, 1),
                width=dp(68),
                padding=[0, dp(10), 0, dp(10)],
            )
            colonne_image.add_widget(
                ImageKivy(source=str(vignette), fit_mode="cover", allow_stretch=True)
            )
            self.add_widget(colonne_image)

        colonne = BoxLayout(orientation="vertical", spacing=dp(1))
        colonne.add_widget(
            etiquette(contenu["titre"], sp(15), TEXTE, dp(26), couper=True)
        )
        colonne.add_widget(
            etiquette(
                f"{contenu['type']} · {contenu['statut']}",
                sp(12),
                GRIS,
                dp(20),
                couper=True,
            )
        )
        colonne.add_widget(
            etiquette(
                contenu["informations"] or "—",
                sp(11.5),
                GRIS,
                dp(38),
                couper=True,
            )
        )
        colonne.add_widget(
            etiquette(
                contenu["resume"] or "—",
                sp(11.5),
                RESUME,
                dp(38),
                couper=True,
            )
        )
        self.add_widget(colonne)

        bouton = Button(
            text="Lire",
            size_hint=(None, 1),
            width=dp(84),
            background_normal="",
            background_down="",
            background_color=ACCENT,
            color=(1, 1, 1, 1),
            font_size=sp(13),
        )
        bouton.bind(on_release=lambda _bouton: ouvrir(contenu))
        self.add_widget(bouton)

    def _placer(self, *_args):
        self.fond.pos = self.pos
        self.fond.size = self.size


class Lecteur(Popup):
    """Écran de lecture défilable : tout le contenu, même un long résumé."""

    def __init__(self, application, contenu, **kwargs):
        super().__init__(
            title="Lire la fiche",
            size_hint=(0.95, 0.92),
            background_color=FOND,
            separator_color=ACCENT,
            title_size=sp(16),
            **kwargs,
        )
        self.application = application
        self.contenu = contenu

        racine = BoxLayout(
            orientation="vertical", spacing=dp(6), padding=[dp(10), dp(8), dp(10), dp(8)]
        )
        scroll = ScrollView(bar_width=dp(3), bar_color=ACCENT)
        boite = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing=dp(8),
            padding=[dp(4), dp(4), dp(4), dp(4)],
        )
        boite.bind(minimum_height=boite.setter("height"))

        boite.add_widget(LabelTexte(contenu["titre"], sp(20), TEXTE))
        boite.add_widget(
            LabelTexte(f"{contenu['type']} · {contenu['statut']}", sp(13), GRIS)
        )
        vignette = chemin_cache(contenu.get("vignette", ""), application.dossier_vignettes)
        if vignette:
            boite.add_widget(
                ImageKivy(
                    source=str(vignette),
                    fit_mode="contain",
                    size_hint_y=None,
                    height=dp(240),
                )
            )
        boite.add_widget(LabelTexte("Informations", sp(12), ACCENT))
        boite.add_widget(LabelTexte(contenu["informations"] or "—", sp(13), GRIS))
        boite.add_widget(LabelTexte("Résumé", sp(12), ACCENT))
        boite.add_widget(LabelTexte(contenu["resume"] or "—", sp(14), TEXTE))
        scroll.add_widget(boite)

        barre = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(8)
        )
        fermer = Button(
            text="Fermer",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(14),
        )
        fermer.bind(on_release=lambda _bouton: self.dismiss())
        modifier = Button(
            text="Modifier",
            background_normal="",
            background_down="",
            background_color=ACCENT,
            font_size=sp(14),
        )
        modifier.bind(on_release=self._modifier)
        barre.add_widget(fermer)
        barre.add_widget(modifier)

        racine.add_widget(scroll)
        racine.add_widget(barre)
        self.content = racine

    def _modifier(self, *_args):
        self.dismiss()
        self.application._ouvrir(self.contenu)


class Confirmation(Popup):
    """Petite fenêtre « Oui / Non » avant une suppression."""

    def __init__(self, message, action, **kwargs):
        super().__init__(
            title="Supprimer ?",
            size_hint=(0.85, 0.4),
            background_color=FOND,
            separator_color=ROUGE,
            **kwargs,
        )
        racine = BoxLayout(
            orientation="vertical",
            spacing=dp(10),
            padding=[dp(12), dp(8), dp(12), dp(8)],
        )
        racine.add_widget(etiquette(message, sp(14), TEXTE, dp(64), centree=True))

        boutons = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(46), spacing=dp(8)
        )
        annuler = Button(
            text="Annuler",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(14),
        )
        annuler.bind(on_release=lambda _bouton: self.dismiss())
        supprimer = Button(
            text="Supprimer",
            background_normal="",
            background_down="",
            background_color=ROUGE,
            font_size=sp(14),
        )
        supprimer.bind(on_release=lambda _bouton: (self.dismiss(), action()))
        boutons.add_widget(annuler)
        boutons.add_widget(supprimer)
        racine.add_widget(boutons)
        self.content = racine


class Formulaire(Popup):
    """Fenêtre de saisie : ajout d'un contenu ou modification d'un existant."""

    def __init__(self, application, contenu=None, **kwargs):
        super().__init__(
            title="Modifier le contenu" if contenu else "Nouveau contenu",
            size_hint=(0.95, 0.92),
            auto_dismiss=False,
            background_color=FOND,
            separator_color=ACCENT,
            title_size=sp(16),
            **kwargs,
        )
        self.application = application
        self.contenu = contenu
        self._en_cours = False
        self.besoin_infos = True
        self.besoin_resume = True

        type_initial = contenu["type"] if contenu else TYPES[0]
        statut_initial = contenu["statut"] if contenu else STATUTS[0]

        racine = BoxLayout(orientation="vertical", spacing=dp(2))
        scroll = ScrollView(bar_width=dp(3), bar_color=ACCENT)
        champs = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing=dp(6),
            padding=[dp(12), dp(6), dp(12), dp(6)],
        )
        champs.bind(minimum_height=champs.setter("height"))

        champs.add_widget(etiquette("Titre", sp(12), GRIS, dp(18)))
        self.champ_titre = self._entree(contenu["titre"] if contenu else "")
        champs.add_widget(self.champ_titre)

        ligne = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(64), spacing=dp(8)
        )
        colonne_type = BoxLayout(orientation="vertical", spacing=dp(1))
        colonne_type.add_widget(etiquette("Type", sp(12), GRIS, dp(16)))
        self.champ_type = Spinner(
            text=type_initial,
            values=TYPES,
            size_hint_y=None,
            height=dp(44),
            font_size=sp(14),
        )
        colonne_type.add_widget(self.champ_type)
        colonne_statut = BoxLayout(orientation="vertical", spacing=dp(1))
        colonne_statut.add_widget(etiquette("Statut", sp(12), GRIS, dp(16)))
        self.champ_statut = Spinner(
            text=statut_initial,
            values=STATUTS,
            size_hint_y=None,
            height=dp(44),
            font_size=sp(14),
        )
        colonne_statut.add_widget(self.champ_statut)
        ligne.add_widget(colonne_type)
        ligne.add_widget(colonne_statut)
        champs.add_widget(ligne)

        champs.add_widget(etiquette("Informations", sp(12), GRIS, dp(18)))
        self.champ_informations = self._zone(
            contenu["informations"] if contenu else "",
            dp(96),
            "Thèmes, contexte, liens, détails…",
        )
        champs.add_widget(self.champ_informations)

        champs.add_widget(etiquette("Résumé", sp(12), GRIS, dp(18)))
        self.champ_resume = self._zone_defilante(
            contenu["resume"] if contenu else "",
            dp(180),
            "Ton résumé en quelques lignes…",
        )
        champs.add_widget(self.champ_resume)

        champs.add_widget(etiquette("Vignette", sp(12), GRIS, dp(18)))
        self.vignette = contenu.get("vignette", "") if contenu else ""
        self.apercu = BoxLayout(
            orientation="vertical", size_hint_y=None, height=dp(150)
        )
        self.apercu.add_widget(self._apercu_vignette())
        champs.add_widget(self.apercu)
        boutons_vignette = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(42), spacing=dp(8)
        )
        self.bouton_choisir = Button(
            text="Chercher l'affiche",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(13),
        )
        self.bouton_choisir.bind(on_release=self._chercher_affiche)
        self.bouton_retirer = Button(
            text="Retirer",
            size_hint=(None, 1),
            width=dp(96),
            background_normal="",
            background_down="",
            background_color=ROUGE,
            font_size=sp(13),
        )
        self.bouton_retirer.bind(
            on_release=lambda _bouton: self._definir_vignette("")
        )
        self.bouton_retirer.disabled = not self.vignette
        boutons_vignette.add_widget(self.bouton_choisir)
        boutons_vignette.add_widget(self.bouton_retirer)
        champs.add_widget(boutons_vignette)

        self.bouton_completer = Button(
            text="Compléter la fiche automatiquement",
            size_hint_y=None,
            height=dp(44),
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(13),
        )
        self.bouton_completer.bind(on_release=self._completer_fiche)
        champs.add_widget(self.bouton_completer)

        self.erreur = etiquette("", sp(12), ROUGE, dp(34))
        champs.add_widget(self.erreur)

        scroll.add_widget(champs)

        barre = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(54),
            spacing=dp(8),
            padding=[dp(10), dp(4), dp(10), dp(8)],
        )
        annuler = Button(
            text="Annuler",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(14),
        )
        annuler.bind(on_release=lambda _bouton: self.dismiss())
        barre.add_widget(annuler)
        if contenu:
            supprimer = Button(
                text="Supprimer",
                background_normal="",
                background_down="",
                background_color=ROUGE,
                font_size=sp(14),
            )
            supprimer.bind(on_release=lambda _bouton: self._demander_suppression())
            barre.add_widget(supprimer)
        enregistrer = Button(
            text="Enregistrer",
            background_normal="",
            background_down="",
            background_color=ACCENT,
            font_size=sp(14),
        )
        enregistrer.bind(on_release=self._enregistrer)
        barre.add_widget(enregistrer)

        racine.add_widget(scroll)
        racine.add_widget(barre)
        self.content = racine

    def _entree(self, texte):
        return TextInput(
            text=texte,
            multiline=False,
            size_hint_y=None,
            height=dp(44),
            font_size=sp(14),
            background_color=CHAMP,
            foreground_color=TEXTE,
            cursor_color=ACCENT,
            padding=[dp(8), dp(10)],
        )

    def _zone(self, texte, hauteur, aide):
        return TextInput(
            text=texte,
            hint_text=aide,
            multiline=True,
            size_hint_y=None,
            height=hauteur,
            font_size=sp(14),
            background_color=CHAMP,
            foreground_color=TEXTE,
            cursor_color=ACCENT,
            padding=[dp(8), dp(8)],
        )

    def _zone_defilante(self, texte, hauteur_min, aide):
        """Zone multiligne qui grandit avec le texte : on peut tout relire."""
        zone = TextInput(
            text=texte,
            hint_text=aide,
            multiline=True,
            size_hint_y=None,
            height=hauteur_min,
            font_size=sp(14),
            background_color=CHAMP,
            foreground_color=TEXTE,
            cursor_color=ACCENT,
            padding=[dp(8), dp(8)],
        )

        def ajuster(instance, minimum):
            instance.height = max(hauteur_min, minimum)

        zone.bind(minimum_height=ajuster)
        return zone

    # -- vignette ----------------------------------------------------------

    def _apercu_vignette(self):
        """Image de prévisualisation, ou une phrase d'aide si elle est absente."""
        texte = self.vignette
        chemin = chemin_cache(texte, self.application.dossier_vignettes)
        if chemin:
            return ImageKivy(source=str(chemin), fit_mode="contain")
        return etiquette(
            "Aucune vignette.\nAppuie sur « Chercher l'affiche » : le titre de la "
            "fiche sert de recherche.",
            sp(11.5),
            GRIS,
            dp(150),
            centree=True,
        )

    def _definir_vignette(self, texte):
        self.vignette = texte
        self.apercu.clear_widgets()
        self.apercu.add_widget(self._apercu_vignette())
        self.bouton_retirer.disabled = not texte

    def _chercher_affiche(self, *_args):
        """Cherche l'affiche sur Internet à partir du titre, puis la propose."""
        titre_fiche = (self.champ_titre.text or "").strip()
        sources = (
            ["tvmaze", "fr", "en"]
            if self.champ_type.text == "Série"
            else ["fr", "en"]
        )

        racine = BoxLayout(
            orientation="vertical",
            spacing=dp(6),
            padding=[dp(10), dp(8), dp(10), dp(8)],
        )
        zone = TextInput(
            text=titre_fiche,
            hint_text="Titre du film ou de la série",
            multiline=False,
            size_hint_y=None,
            height=dp(44),
            font_size=sp(13),
            background_color=CHAMP,
            foreground_color=TEXTE,
            cursor_color=ACCENT,
            padding=[dp(8), dp(10)],
        )
        racine.add_widget(zone)
        rechercher = Button(
            text="Rechercher",
            size_hint_y=None,
            height=dp(44),
            background_normal="",
            background_down="",
            background_color=ACCENT,
            font_size=sp(14),
        )
        racine.add_widget(rechercher)
        etat = etiquette("", sp(11.5), GRIS, dp(20), centree=True)
        racine.add_widget(etat)
        liste = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        liste.bind(minimum_height=liste.setter("height"))
        scroll = ScrollView(bar_width=dp(3), bar_color=ACCENT)
        scroll.add_widget(liste)
        racine.add_widget(scroll)

        pied = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8)
        )
        lien = Button(
            text="Coller un lien",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(13),
        )
        fermer = Button(
            text="Fermer",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(13),
        )
        pied.add_widget(lien)
        pied.add_widget(fermer)
        racine.add_widget(pied)

        fenetre = Popup(
            title="Chercher l'affiche",
            content=racine,
            size_hint=(0.95, 0.85),
            background_color=FOND,
            separator_color=ACCENT,
            title_size=sp(16),
        )

        def ajouter(propositions):
            liste.clear_widgets()
            for proposition in propositions[:10]:
                bouton = Button(
                    text=libelle(proposition),
                    halign="left",
                    valign="middle",
                    size_hint_y=None,
                    height=dp(66),
                    background_normal="",
                    background_down="",
                    background_color=CARTE,
                    font_size=sp(11.5),
                )

                def ajuster(instance, *_args):
                    instance.text_size = (
                        max(dp(20), instance.width - dp(16)),
                        max(dp(20), instance.height - dp(8)),
                    )

                bouton.bind(size=ajuster)
                bouton.bind(
                    on_release=lambda _bouton, p=proposition: self._apercu_affiche(
                        p, fenetre
                    )
                )
                liste.add_widget(bouton)

        def echoue(_requete, erreur):
            etat.color = ROUGE
            etat.text = f"Recherche impossible : {erreur}"

        def recu(resultat, source, position):
            if source == "tvmaze":
                propositions = analyser_tvmaze(resultat)
            else:
                propositions = analyser(resultat, source)
            propositions = [p for p in propositions if p["image"]]
            if propositions:
                propositions = trier(propositions, zone.text.strip() or titre_fiche)
                etat.color = GRIS
                etat.text = f"{len(propositions)} affiche(s) — touche pour voir"
                ajouter(propositions)
                return
            etape(position + 1)

        def etape(position):
            if position >= len(sources):
                etat.color = ROUGE
                etat.text = "Aucune affiche trouvée : essaie un autre titre."
                return
            source = sources[position]
            terme = zone.text.strip() or titre_fiche
            if not terme:
                etat.color = ROUGE
                etat.text = "Écris d'abord un titre à rechercher."
                return
            etat.color = GRIS
            etat.text = "Recherche en cours…" if position == 0 else "Recherche sur Wikipédia…"
            adresse = url_tvmaze(terme) if source == "tvmaze" else url_recherche(terme, source)
            self._requete_affiche = UrlRequest(
                adresse,
                on_success=lambda _requete, resultat: recu(resultat, source, position),
                on_failure=echoue,
                on_error=echoue,
                timeout=20,
                decode=False,
                req_headers=ENTETES,
            )

        def lancer(*_args):
            liste.clear_widgets()
            etape(0)

        def vers_lien(*_args):
            fenetre.dismiss()
            self._choisir_vignette()

        rechercher.bind(on_release=lancer)
        lien.bind(on_release=vers_lien)
        fermer.bind(on_release=lambda _bouton: fenetre.dismiss())
        fenetre.open()
        if titre_fiche:
            lancer()

    def _apercu_affiche(self, proposition, fenetre):
        """Télécharge l'affiche choisie et la montre avant de l'adopter."""
        contenu = BoxLayout(
            orientation="vertical",
            spacing=dp(8),
            padding=[dp(10), dp(8), dp(10), dp(8)],
        )
        contenu.add_widget(
            etiquette(
                proposition["titre"], sp(13), TEXTE, dp(34), centree=True, couper=True
            )
        )
        cadre = BoxLayout(orientation="vertical")
        image = ImageKivy(source="", fit_mode="contain")
        cadre.add_widget(image)
        contenu.add_widget(cadre)
        message = etiquette(
            "Téléchargement de l'affiche…", sp(11.5), GRIS, dp(20), centree=True
        )
        contenu.add_widget(message)

        boutons = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(8)
        )
        retour = Button(
            text="Autre résultat",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(13),
        )
        garder = Button(
            text="Utiliser cette affiche",
            background_normal="",
            background_down="",
            background_color=ACCENT,
            font_size=sp(13),
            disabled=True,
        )
        boutons.add_widget(retour)
        boutons.add_widget(garder)
        contenu.add_widget(boutons)

        apercu = Popup(
            title="Aperçu de l'affiche",
            content=contenu,
            size_hint=(0.92, 0.86),
            background_color=FOND,
            separator_color=ACCENT,
            title_size=sp(16),
        )
        choix = {"texte": ""}

        def reussi(_requete, resultat):
            try:
                texte = encoder(resultat)
            except ValueError as erreur:
                message.color = ROUGE
                message.text = str(erreur)
                return
            chemin = chemin_cache(texte, self.application.dossier_vignettes)
            if not chemin:
                message.color = ROUGE
                message.text = "Affiche illisible."
                return
            choix["texte"] = texte
            image.source = str(chemin)
            message.text = ""
            garder.disabled = False

        def echoue(_requete, erreur):
            message.color = ROUGE
            message.text = f"Téléchargement impossible : {erreur}"

        def adopter(*_args):
            texte = choix["texte"]
            apercu.dismiss()
            fenetre.dismiss()
            if texte:
                self._definir_vignette(texte)
                self._completer_fiche()

        garder.bind(on_release=adopter)
        retour.bind(on_release=lambda _bouton: apercu.dismiss())
        self._requete_affiche = UrlRequest(
            proposition["image"],
            on_success=reussi,
            on_failure=echoue,
            on_error=echoue,
            timeout=25,
            decode=False,
            req_headers=ENTETES,
        )
        apercu.open()

    def _choisir_vignette(self, *_args):
        racine = BoxLayout(
            orientation="vertical",
            spacing=dp(8),
            padding=[dp(10), dp(8), dp(10), dp(8)],
        )
        racine.add_widget(
            etiquette(
                "Colle l'adresse (https://) d'une affiche.\n"
                "Dans Chrome : appui long sur l'image → « Copier l'adresse de l'image ».",
                sp(11.5),
                GRIS,
                dp(52),
            )
        )
        zone = TextInput(
            text="",
            hint_text="https://…/affiche.jpg",
            multiline=False,
            size_hint_y=None,
            height=dp(44),
            font_size=sp(13),
            background_color=CHAMP,
            foreground_color=TEXTE,
            cursor_color=ACCENT,
            padding=[dp(8), dp(10)],
        )
        racine.add_widget(zone)
        etat = etiquette("", sp(12), ACCENT, dp(24), centree=True)
        racine.add_widget(etat)

        boutons = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(8)
        )
        annuler = Button(
            text="Annuler",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(14),
        )
        valider = Button(
            text="Télécharger",
            background_normal="",
            background_down="",
            background_color=ACCENT,
            font_size=sp(14),
        )
        boutons.add_widget(annuler)
        boutons.add_widget(valider)
        racine.add_widget(boutons)

        fenetre = Popup(
            title="Vignette",
            content=racine,
            size_hint=(0.95, 0.6),
            background_color=FOND,
            separator_color=ACCENT,
            title_size=sp(16),
        )

        def fermer(*_args):
            fenetre.dismiss()

        def reussi(_requete, resultat):
            try:
                texte = encoder(resultat)
            except ValueError as erreur:
                etat.color = ROUGE
                etat.text = str(erreur)
                valider.disabled = False
                return
            fenetre.dismiss()
            self._definir_vignette(texte)

        def echoue(_requete, erreur):
            etat.color = ROUGE
            etat.text = f"Téléchargement impossible : {erreur}"
            valider.disabled = False

        def telecharger(*_args):
            url = zone.text.strip()
            if not url.lower().startswith("https://"):
                etat.color = ROUGE
                etat.text = "L'adresse doit commencer par https:// (les liens http:// sont bloqués)."
                return
            etat.color = ACCENT
            etat.text = "Téléchargement en cours…"
            valider.disabled = True
            self._requete_vignette = UrlRequest(
                url,
                on_success=reussi,
                on_failure=echoue,
                on_error=echoue,
                timeout=25,
                decode=False,
                req_headers=ENTETES,
            )

        annuler.bind(on_release=fermer)
        valider.bind(on_release=telecharger)
        fenetre.open()

    # -- remplissage automatique -------------------------------------------

    def _message(self, texte, couleur=None):
        self.erreur.color = couleur or GRIS
        self.erreur.text = texte

    def _fin_demande(self, message, couleur=None):
        self._en_cours = False
        self._message(message, couleur)

    def _echec_fiche(self, _requete, erreur):
        self._fin_demande(f"Recherche impossible : {str(erreur)[:40]}", ROUGE)

    def _completer_fiche(self, *_args):
        """Remplit informations et résumé sans jamais écraser un texte existant."""
        if self._en_cours:
            return
        titre = (self.champ_titre.text or "").strip()
        if not titre:
            self._message("Écris d'abord un titre.", ROUGE)
            return
        self.besoin_infos = not (self.champ_informations.text or "").strip()
        self.besoin_resume = not (self.champ_resume.text or "").strip()
        if not self.besoin_infos and not self.besoin_resume:
            self._message("Déjà rempli : je ne touche à rien.", GRIS)
            return
        self._en_cours = True
        self._message("Recherche des informations…", GRIS)
        if self.champ_type.text == "Série":
            self._demander_serie(titre)
        else:
            self._demander_page(titre)

    def _demander_serie(self, titre):
        def reussi(_requete, resultat):
            choix = choisir_serie(resultat, titre)
            if not choix or not choix.get("id"):
                self._demander_page(titre)
                return
            self._requete_fiche = UrlRequest(
                url_serie(choix["id"]),
                on_success=lambda _r, res: self._serie_recue(res, titre),
                on_failure=self._echec_fiche,
                on_error=self._echec_fiche,
                timeout=20,
                decode=False,
                req_headers=ENTETES,
            )

        self._requete_fiche = UrlRequest(
            url_recherche_serie(titre),
            on_success=reussi,
            on_failure=self._echec_fiche,
            on_error=self._echec_fiche,
            timeout=20,
            decode=False,
            req_headers=ENTETES,
        )

    def _serie_recue(self, resultat, titre):
        fiche = analyser_serie(resultat)
        lignes = lignes_serie(fiche)
        if lignes and self.besoin_infos:
            self.champ_informations.text = "\n".join(lignes)
            self.besoin_infos = False
        if not self.besoin_resume:
            self._fin_demande("Informations complétées.", ACCENT)
            return
        self._demander_page(titre, serie=True)

    def _demander_page(self, titre, serie=False):
        def reussi(_requete, resultat):
            if analyser_page(resultat) is None and serie:
                self._requete_fiche = UrlRequest(
                    url_page(f"{titre} (série télévisée)"),
                    on_success=lambda _r, res: self._page_recue(res, serie),
                    on_failure=self._echec_fiche,
                    on_error=self._echec_fiche,
                    timeout=20,
                    decode=False,
                    req_headers=ENTETES,
                )
                return
            self._page_recue(resultat, serie)

        self._requete_fiche = UrlRequest(
            url_page(titre),
            on_success=reussi,
            on_failure=self._echec_fiche,
            on_error=self._echec_fiche,
            timeout=20,
            decode=False,
            req_headers=ENTETES,
        )

    def _page_recue(self, resultat, serie=False):
        page = analyser_page(resultat)
        if page is None:
            if serie:
                self._fin_demande("Informations complétées (pas de résumé).", ACCENT)
            else:
                self._fin_demande("Rien trouvé pour ce titre.", ROUGE)
            return
        rempli = False
        if not serie and self.besoin_infos:
            lignes = lignes_film(page)
            if lignes:
                self.champ_informations.text = "\n".join(lignes)
                self.besoin_infos = False
                rempli = True
        if self.besoin_resume:
            resume = resume_lisible(page)
            if resume:
                self.champ_resume.text = resume
                self.besoin_resume = False
                rempli = True
        if rempli:
            self._fin_demande("Fiche complétée.", ACCENT)
        elif serie:
            self._fin_demande("Informations complétées (pas de résumé).", ACCENT)
        else:
            self._fin_demande("Aucune information trouvée pour ce titre.", ROUGE)

    def _enregistrer(self, *_args):
        titre = self.champ_titre.text.strip()
        if not titre:
            self.erreur.text = "Le titre est obligatoire : écris au moins un mot."
            return
        type_choisi = self.champ_type.text
        statut_choisi = self.champ_statut.text
        donnees = {
            "titre": titre,
            "type": type_choisi if type_choisi in TYPES else TYPES[0],
            "statut": statut_choisi if statut_choisi in STATUTS else STATUTS[0],
            "informations": self.champ_informations.text.strip(),
            "resume": self.champ_resume.text.strip(),
            "vignette": self.vignette,
        }
        self.dismiss()
        self.application.enregistrer(donnees, self.contenu)

    def _demander_suppression(self):
        def confirmer():
            self.dismiss()
            self.application.supprimer(self.contenu)

        Confirmation(f"Supprimer « {self.contenu['titre']} » ?", confirmer).open()


class Bibliotheque(App):
    """Application principale."""

    def build(self):
        self.title = "Ma bibliothèque"
        Window.clearcolor = FOND
        try:
            Window.softinput_mode = "below_target"
        except Exception:  # pas grave si le système ne gère pas l'option
            pass

        base = self.user_data_dir or str(Path.home())
        self.chemin = Path(base) / "bibliotheque.json"
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        self.dossier_vignettes = Path(base) / "vignettes"
        self.dossier_vignettes.mkdir(parents=True, exist_ok=True)
        self.contenus = charger(self.chemin)
        self.filtre_type = "Tous"
        self.filtre_statut = "Tous"

        self.racine = BoxLayout(
            orientation="vertical",
            padding=[dp(12), dp(10), dp(12), dp(8)],
            spacing=dp(6),
        )

        entete = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(44))
        entete.add_widget(etiquette("Ma bibliothèque", sp(22), TEXTE, dp(30)))
        entete.add_widget(etiquette("séries · articles · vidéos", sp(11), GRIS, dp(16)))
        self.racine.add_widget(entete)

        self.champ_recherche = TextInput(
            hint_text="Rechercher (titre, informations, résumé)",
            multiline=False,
            size_hint_y=None,
            height=dp(46),
            font_size=sp(14),
            background_color=CHAMP,
            foreground_color=TEXTE,
            cursor_color=ACCENT,
            padding=[dp(10), dp(12)],
        )
        self.champ_recherche.bind(text=lambda *_args: self._rafraichir())
        self.racine.add_widget(self.champ_recherche)

        filtres = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(60), spacing=dp(8)
        )
        colonne_type = BoxLayout(orientation="vertical", spacing=dp(1))
        colonne_type.add_widget(etiquette("Type", sp(11), GRIS, dp(16)))
        self.spinner_type = Spinner(
            text="Tous",
            values=["Tous"] + TYPES,
            size_hint_y=None,
            height=dp(42),
            font_size=sp(13),
        )
        self.spinner_type.bind(text=self._sur_type)
        colonne_type.add_widget(self.spinner_type)
        colonne_statut = BoxLayout(orientation="vertical", spacing=dp(1))
        colonne_statut.add_widget(etiquette("Statut", sp(11), GRIS, dp(16)))
        self.spinner_statut = Spinner(
            text="Tous",
            values=["Tous"] + STATUTS,
            size_hint_y=None,
            height=dp(42),
            font_size=sp(13),
        )
        self.spinner_statut.bind(text=self._sur_statut)
        colonne_statut.add_widget(self.spinner_statut)
        filtres.add_widget(colonne_type)
        filtres.add_widget(colonne_statut)
        self.racine.add_widget(filtres)

        self.liste = ScrollView(
            size_hint=(1, 1), do_scroll_x=False, bar_width=dp(3), bar_color=ACCENT
        )
        self.conteneur = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        self.conteneur.bind(minimum_height=self.conteneur.setter("height"))
        self.liste.add_widget(self.conteneur)
        self.racine.add_widget(self.liste)

        self.barre_stats = etiquette("", sp(11.5), GRIS, dp(20))
        self.racine.add_widget(self.barre_stats)

        outils = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(42), spacing=dp(8)
        )
        bouton_export = Button(
            text="Exporter",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(13),
        )
        bouton_export.bind(on_release=self.exporter)
        bouton_import = Button(
            text="Importer",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(13),
        )
        bouton_import.bind(on_release=self._ouvrir_import)
        outils.add_widget(bouton_export)
        outils.add_widget(bouton_import)
        self.racine.add_widget(outils)

        self.bouton_ajouter = Button(
            text="+ Ajouter un contenu",
            size_hint_y=None,
            height=dp(50),
            background_normal="",
            background_down="",
            background_color=ACCENT,
            color=(1, 1, 1, 1),
            font_size=sp(16),
        )
        self.bouton_ajouter.bind(on_release=lambda _bouton: Formulaire(self).open())
        self.racine.add_widget(self.bouton_ajouter)

        self._rafraichir()
        return self.racine

    # -- filtres -----------------------------------------------------------

    def _sur_type(self, _spinner, valeur):
        self.filtre_type = valeur
        self._rafraichir()

    def _sur_statut(self, _spinner, valeur):
        self.filtre_statut = valeur
        self._rafraichir()

    # -- affichage ---------------------------------------------------------

    def _rafraichir(self, *_args):
        requete = self.champ_recherche.text.strip().casefold()
        affiches = []
        for contenu in self.contenus:
            if self.filtre_type != "Tous" and contenu["type"] != self.filtre_type:
                continue
            if self.filtre_statut != "Tous" and contenu["statut"] != self.filtre_statut:
                continue
            if requete:
                texte = " ".join(
                    (
                        contenu["titre"],
                        contenu["informations"],
                        contenu["resume"],
                        contenu["type"],
                        contenu["statut"],
                    )
                ).casefold()
                if requete not in texte:
                    continue
            affiches.append(contenu)

        affiches.sort(key=lambda element: element["titre"].casefold())

        self.conteneur.clear_widgets()
        if affiches:
            for contenu in affiches:
                self.conteneur.add_widget(
                    Carte(contenu, self._lire, self.dossier_vignettes)
                )
        else:
            if self.contenus:
                message = (
                    "Aucun résultat avec ces filtres.\n"
                    "Change la recherche ou choisis « Tous »."
                )
            else:
                message = (
                    "Aucun contenu pour le moment.\n"
                    "Appuie sur « + Ajouter un contenu »."
                )
            self.conteneur.add_widget(etiquette(message, sp(14), GRIS, dp(120), centree=True))

        self._maj_stats()

    def _maj_stats(self):
        total = len(self.contenus)
        termines = sum(1 for contenu in self.contenus if contenu["statut"] == "Terminé")
        self.barre_stats.text = (
            f"{total} contenu{'s' if total != 1 else ''} · "
            f"{termines} terminé{'s' if termines != 1 else ''}"
        )

    def _lire(self, contenu):
        Lecteur(self, contenu).open()

    def _ouvrir(self, contenu):
        Formulaire(self, contenu).open()

    # -- données -----------------------------------------------------------

    def enregistrer(self, donnees, contenu=None):
        if contenu is None:
            donnees = dict(donnees)
            donnees["id"] = uuid.uuid4().hex
            self.contenus.append(donnees)
        else:
            contenu.update(donnees)
        self._sauvegarder()

    def supprimer(self, contenu):
        self.contenus = [
            element for element in self.contenus if element["id"] != contenu["id"]
        ]
        self._sauvegarder()

    def _sauvegarder(self):
        try:
            sauvegarder(self.contenus, self.chemin)
        except OSError as erreur:
            Popup(
                title="Enregistrement impossible",
                content=etiquette(
                    f"Tes données n'ont pas pu être enregistrées :\n{erreur}",
                    sp(13),
                    TEXTE,
                    dp(90),
                    centree=True,
                ),
                size_hint=(0.85, 0.38),
                background_color=FOND,
                separator_color=ROUGE,
            ).open()
        self._rafraichir()

    # -- sauvegarde / restauration -----------------------------------------

    def sauvegarde_texte(self):
        return json.dumps(self.contenus, ensure_ascii=False, indent=2)

    def exporter(self, *_args):
        texte = self.sauvegarde_texte()
        Clipboard.copy(texte)
        self._info(
            "Exporter",
            "La sauvegarde a été copiée dans le presse-papiers.\n\n"
            "Colle-la (appui long → Coller, ou Ctrl+V) dans une note, "
            "un brouillon d'e-mail ou un fichier pour la conserver.\n\n"
            f"{len(self.contenus)} fiche(s) sauvegardée(s).",
        )

    def importer_texte(self, texte):
        """Restaure des fiches depuis un texte JSON. Renvoie le nombre importé."""
        try:
            brut = json.loads(texte)
        except ValueError as erreur:
            raise ValueError("Le texte n'est pas une sauvegarde valide (JSON).") from erreur
        if isinstance(brut, dict):
            brut = brut.get("contenus", [])
        if not isinstance(brut, list):
            raise ValueError("La sauvegarde n'a pas le format attendu.")
        nouveaux = [element_normalise(element) for element in brut]
        nouveaux = [element for element in nouveaux if element]
        if not nouveaux:
            raise ValueError("Aucune fiche lisible dans cette sauvegarde.")
        index = {
            contenu["id"]: position for position, contenu in enumerate(self.contenus)
        }
        for contenu in nouveaux:
            if contenu["id"] in index:
                self.contenus[index[contenu["id"]]] = contenu
            else:
                index[contenu["id"]] = len(self.contenus)
                self.contenus.append(contenu)
        self._sauvegarder()
        return len(nouveaux)

    def _ouvrir_import(self, *_args):
        racine = BoxLayout(
            orientation="vertical",
            spacing=dp(8),
            padding=[dp(10), dp(8), dp(10), dp(8)],
        )
        zone = TextInput(
            hint_text="Colle ici la sauvegarde (texte JSON)…",
            multiline=True,
            size_hint_y=None,
            height=dp(220),
            font_size=sp(13),
            background_color=CHAMP,
            foreground_color=TEXTE,
            cursor_color=ACCENT,
            padding=[dp(8), dp(8)],
        )
        erreur = etiquette("", sp(12), ROUGE, dp(22))
        boutons = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(8)
        )
        annuler = Button(
            text="Annuler",
            background_normal="",
            background_down="",
            background_color=CARTE,
            font_size=sp(14),
        )
        valider = Button(
            text="Importer",
            background_normal="",
            background_down="",
            background_color=ACCENT,
            font_size=sp(14),
        )
        boite = Popup(
            title="Importer une sauvegarde",
            content=racine,
            size_hint=(0.95, 0.85),
            background_color=FOND,
            separator_color=ACCENT,
        )

        def fermer(*_args):
            boite.dismiss()

        def importer(*_args):
            try:
                nombre = self.importer_texte(zone.text)
            except ValueError as erreur_texte:
                erreur.text = str(erreur_texte)
                return
            boite.dismiss()
            self._info("Import terminé", f"{nombre} fiche(s) importée(s).")

        annuler.bind(on_release=fermer)
        valider.bind(on_release=importer)
        boutons.add_widget(annuler)
        boutons.add_widget(valider)
        racine.add_widget(zone)
        racine.add_widget(erreur)
        racine.add_widget(boutons)
        boite.open()

    def _info(self, titre, message):
        Popup(
            title=titre,
            content=etiquette(message, sp(13), TEXTE, dp(180), centree=True),
            size_hint=(0.9, 0.45),
            background_color=FOND,
            separator_color=ACCENT,
        ).open()


if __name__ == "__main__":
    Bibliotheque().run()
