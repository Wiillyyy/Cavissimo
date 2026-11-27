"""Flask reçoit les formulaires ; database.py enregistre les objets métier."""

import os
import secrets
from decimal import Decimal, InvalidOperation
from datetime import timedelta
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

import database


def entier_positif(valeur):
    try:
        nombre = int(valeur)
    except (ValueError, TypeError):
        raise ValueError("La capacité, les identifiants, le millésime et la quantité doivent être des entiers.") from None
    if not 1 <= nombre <= 1_000_000:
        raise ValueError("Saisis un entier compris entre 1 et 1 000 000.")
    return nombre


def convertir_prix(valeur):
    try:
        prix = Decimal(valeur.strip().replace(",", "."))
    except (InvalidOperation, AttributeError):
        raise ValueError("Saisis un prix valide, par exemple 12,50.") from None
    if not prix.is_finite() or not 0 <= prix <= 1_000_000:
        raise ValueError("Le prix doit être compris entre 0 et 1 000 000 euros.")
    try:
        arrondi = prix.quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError("Saisis un prix comportant au maximum deux décimales.") from None
    if prix != arrondi:
        raise ValueError("Le prix doit comporter au maximum deux décimales.")
    return int(prix * 100)


TRIS_VINS = {
    "domaine": "Domaine", "nom_cuvee": "Nom", "type": "Type",
    "millesime": "Millésime", "region": "Région", "moyenne": "Note communautaire",
}
TRIS_STOCK = {**TRIS_VINS, "prix_centimes": "Prix d’achat"}
TYPES_VINS = ("rouge", "blanc", "rosé", "effervescent")


def trier_lignes(lignes, colonne, ordre):
    """Les valeurs absentes restent en fin de liste, dans les deux sens."""
    def valeur(ligne):
        contenu = ligne[colonne]
        return database.normaliser(contenu) if isinstance(contenu, str) else contenu

    presentes = [ligne for ligne in lignes if ligne[colonne] is not None]
    absentes = [ligne for ligne in lignes if ligne[colonne] is None]
    presentes.sort(key=valeur, reverse=ordre == "desc")
    return presentes + absentes


def lire_note(texte):
    try:
        return int(texte)
    except ValueError:
        raise ValueError("La note doit être un entier de 0 à 20.") from None


def creer_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("CAVISSIMO_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(Path(app.instance_path) / "cavissimo.sqlite3"),
        MAX_CONTENT_LENGTH=32_768,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    if config:
        app.config.update(config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    database.initialiser(app.config["DATABASE"])

    @app.before_request
    def verifier_formulaire():
        g.utilisateur = database.charger_utilisateur(app.config["DATABASE"], session.get("utilisateur_id"))
        publics = ("connexion", "inscription", "static", None)
        if request.endpoint not in publics and g.utilisateur is None:
            session.clear()
            return redirect(url_for("connexion"))
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        if request.method == "POST":
            jeton = request.form.get("csrf_token", "")
            if not jeton.isascii() or not secrets.compare_digest(jeton, session["csrf_token"]):
                abort(400, description="Formulaire expiré : recharge la page avant de réessayer.")

    @app.after_request
    def proteger_cache(reponse):
        if request.endpoint != "static":
            reponse.headers["Cache-Control"] = "no-store"
        return reponse

    def ouvrir_session(utilisateur):
        # Élimine l'ancienne session et renouvelle aussi le jeton du formulaire.
        session.clear()
        session["utilisateur_id"] = utilisateur.id
        session["csrf_token"] = secrets.token_hex(32)
        session.permanent = True

    @app.route("/inscription", methods=["GET", "POST"])
    def inscription():
        if g.utilisateur is not None:
            return redirect(url_for("accueil"))
        if request.method == "POST":
            try:
                mot_de_passe = request.form.get("mot_de_passe", "")
                if mot_de_passe != request.form.get("confirmation", ""):
                    raise ValueError("Les deux mots de passe ne correspondent pas.")
                utilisateur = database.inscrire(
                    app.config["DATABASE"], request.form.get("identifiant", ""),
                    request.form.get("email", ""), mot_de_passe,
                )
            except ValueError as erreur:
                flash(str(erreur), "erreur")
                return render_template("inscription.html"), 400
            ouvrir_session(utilisateur)
            flash("Compte créé ! Bienvenue dans votre cave.", "succes")
            return redirect(url_for("accueil"))
        return render_template("inscription.html")

    @app.route("/connexion", methods=["GET", "POST"])
    def connexion():
        if g.utilisateur is not None:
            return redirect(url_for("accueil"))
        if request.method == "POST":
            utilisateur = database.authentifier(
                app.config["DATABASE"], request.form.get("identifiant", ""),
                request.form.get("mot_de_passe", ""),
            )
            if utilisateur is None:
                flash("Identifiant ou mot de passe incorrect.", "erreur")
                return render_template("connexion.html"), 401
            ouvrir_session(utilisateur)
            return redirect(url_for("accueil"))
        return render_template("connexion.html")

    @app.post("/deconnexion")
    def deconnexion():
        session.clear()
        return redirect(url_for("connexion"))

    @app.template_filter("euros")
    def euros(centimes):
        return f"{centimes / 100:,.2f}".replace(",", " ").replace(".", ",") + " €"

    def afficher_cave(code=200):
        cave = database.consulter_cave(app.config["DATABASE"], g.utilisateur.id)
        recherche = database.normaliser(request.args.get("recherche", ""))
        type_vin = request.args.get("type", "")
        etagere_id = request.args.get("etagere", type=int)
        tri = request.args.get("tri", "")
        ordre = request.args.get("ordre", "asc")

        def correspond(ligne):
            texte = database.normaliser(ligne["nom_cuvee"] + " " + ligne["domaine"])
            return recherche in texte and (not type_vin or ligne["type"] == type_vin)

        vins = [vin for vin in cave["vins"] if correspond(vin)]
        bouteilles = [bouteille for bouteille in cave["bouteilles"] if correspond(bouteille)]
        if etagere_id is not None:
            bouteilles = [bouteille for bouteille in bouteilles if bouteille["etagere_id"] == etagere_id]
        if tri in TRIS_VINS:
            vins = trier_lignes(vins, tri, ordre)
        if tri in TRIS_STOCK:
            bouteilles = trier_lignes(bouteilles, tri, ordre)
        cave.update(catalogue=cave["vins"], vins=vins, bouteilles=bouteilles, tris=TRIS_STOCK, types_vins=TYPES_VINS)
        return render_template("index.html", **cave), code

    @app.get("/")
    def accueil():
        return afficher_cave()

    @app.post("/etageres")
    def creer_etagere():
        try:
            database.creer_etagere(app.config["DATABASE"], g.utilisateur.id, request.form.get("nom", ""),
                                   entier_positif(request.form.get("capacite")))
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Étagère créée !", "succes")
        return redirect(url_for("accueil", _anchor="etageres"))

    @app.post("/etageres/<int:etagere_id>/supprimer")
    def supprimer_etagere(etagere_id):
        try:
            if request.form.get("confirmation") != "oui":
                raise ValueError("Confirmez la suppression de l'étagère.")
            database.supprimer_etagere(app.config["DATABASE"], g.utilisateur.id, etagere_id)
        except PermissionError:
            abort(404)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Étagère supprimée. Son emplacement est de nouveau disponible.", "succes")
        return redirect(url_for("accueil", _anchor="etageres"))

    @app.post("/etageres/<int:etagere_id>/modifier")
    def modifier_etagere(etagere_id):
        try:
            database.modifier_etagere(
                app.config["DATABASE"], g.utilisateur.id, etagere_id,
                request.form.get("nom", ""), entier_positif(request.form.get("capacite")),
            )
        except PermissionError:
            abort(404)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Étagère mise à jour !", "succes")
        return redirect(url_for("accueil", _anchor="etageres"))

    @app.post("/etageres/<int:etagere_id>/capacite")
    def changer_capacite(etagere_id):
        try:
            database.changer_capacite(
                app.config["DATABASE"], g.utilisateur.id, etagere_id,
                entier_positif(request.form.get("capacite")),
            )
        except PermissionError:
            abort(404)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Capacité mise à jour !", "succes")
        return redirect(url_for("accueil", _anchor="etageres"))

    @app.post("/vins")
    def creer_vin():
        try:
            nouveau = database.creer_vin(
                app.config["DATABASE"], request.form.get("domaine", ""),
                request.form.get("nom_cuvee", ""), request.form.get("type", ""),
                entier_positif(request.form.get("millesime")), request.form.get("region", ""),
                request.form.get("description", ""), request.form.get("photo", ""),
            )
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Vin ajouté au catalogue !" if nouveau else "Ce vin existe déjà : sélectionne-le pour ajouter tes bouteilles.", "succes")
        return redirect(url_for("accueil", _anchor="catalogue"))

    @app.post("/bouteilles")
    def ajouter_bouteilles():
        try:
            database.ajouter_bouteilles(
                app.config["DATABASE"], g.utilisateur.id, entier_positif(request.form.get("etagere_id")),
                entier_positif(request.form.get("vin_id")), entier_positif(request.form.get("quantite")),
                convertir_prix(request.form.get("prix_achat", "")),
            )
        except PermissionError:
            abort(404)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Bouteilles rangées dans la cave !", "succes")
        return redirect(url_for("accueil", _anchor="stock"))

    @app.post("/bouteilles/<int:bouteille_id>/prix")
    def modifier_prix_bouteille(bouteille_id):
        try:
            database.modifier_prix_bouteille(
                app.config["DATABASE"], g.utilisateur.id, bouteille_id,
                convertir_prix(request.form.get("prix_achat", "")),
            )
        except PermissionError:
            abort(404)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Prix d'achat mis à jour !", "succes")
        return redirect(url_for("accueil", _anchor="stock"))

    @app.post("/bouteilles/<int:bouteille_id>/retirer")
    def retirer_bouteille(bouteille_id):
        try:
            if request.form.get("confirmation") != "oui":
                raise ValueError("Confirmez le retrait définitif de cette bouteille.")
            database.retirer_bouteille(app.config["DATABASE"], g.utilisateur.id, bouteille_id)
        except PermissionError:
            abort(404)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Bouteille retirée. Une place est libérée sur son étagère.", "succes")
        return redirect(url_for("accueil", _anchor="stock"))


    @app.route("/profil", methods=["GET", "POST"])
    def profil():
        if request.method == "POST":
            try:
                database.modifier_profil(
                    app.config["DATABASE"], g.utilisateur,
                    request.form.get("identifiant", ""), request.form.get("email", ""),
                )
            except ValueError as erreur:
                flash(str(erreur), "erreur")
                return render_template("profil.html"), 400
            flash("Profil mis à jour !", "succes")
            return redirect(url_for("profil"))
        return render_template("profil.html")

    @app.get("/vins/<int:vin_id>")
    def fiche_vin(vin_id):
        try:
            vin, evaluations, moyenne = database.consulter_vin(app.config["DATABASE"], vin_id)
        except LookupError:
            abort(404)
        return render_template("vin.html", vin=vin, evaluations=evaluations, moyenne=moyenne)

    @app.get("/historique")
    def historique():
        degustations = database.consulter_historique(
            app.config["DATABASE"], g.utilisateur.id, request.args.get("ordre")
        )
        return render_template("historique.html", degustations=degustations)

    @app.post("/bouteilles/<int:bouteille_id>/deplacer")
    def deplacer_bouteille(bouteille_id):
        try:
            database.deplacer_bouteille(
                app.config["DATABASE"], g.utilisateur.id, bouteille_id,
                entier_positif(request.form.get("destination")),
            )
        except PermissionError:
            abort(404)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Bouteille déplacée !", "succes")
        return redirect(url_for("accueil", _anchor="stock"))

    @app.post("/bouteilles/<int:bouteille_id>/archiver")
    def archiver_bouteille(bouteille_id):
        try:
            database.archiver_bouteille(
                app.config["DATABASE"], g.utilisateur.id, bouteille_id,
                lire_note(request.form.get("note", "")), request.form.get("commentaire", ""),
            )
        except PermissionError:
            abort(404)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Dégustation enregistrée ! La bouteille a quitté le stock.", "succes")
        return redirect(url_for("historique"))

    @app.post("/historique/<int:bouteille_id>/evaluation")
    def modifier_evaluation(bouteille_id):
        try:
            database.modifier_evaluation(
                app.config["DATABASE"], g.utilisateur.id, bouteille_id,
                lire_note(request.form.get("note", "")), request.form.get("commentaire", ""),
            )
        except PermissionError:
            abort(404)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return historique(), 400
        flash("Évaluation mise à jour !", "succes")
        return redirect(url_for("historique"))

    return app


if __name__ == "__main__":
    creer_app().run(host="127.0.0.1", port=5000)
