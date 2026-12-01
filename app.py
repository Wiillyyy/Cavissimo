"""Flask reçoit les formulaires ; database.py enregistre les objets métier."""

import json
import os
from base64 import b64decode, b64encode
import secrets
from decimal import Decimal, InvalidOperation
from datetime import date, timedelta
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

import database


# Les champs arrivent sous forme de texte. On les convertit ici avant de les passer à SQLite.
def entier_positif(valeur):
    try:
        nombre = int(valeur)
    except (ValueError, TypeError):
        raise ValueError("La capacité, les identifiants, le millésime et la quantité doivent être des entiers.") from None
    # Cette borne est commune aux identifiants, quantités, capacités et millésimes des formulaires.
    if not 1 <= nombre <= 1_000_000:
        raise ValueError("Saisis un entier compris entre 1 et 1 000 000.")
    return nombre


# Decimal garde la valeur exacte, même quand le prix est saisi avec une virgule.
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
    # On refuse la saisie si elle change en passant à deux décimales. Le prix stocké est en centimes.
    if prix != arrondi:
        raise ValueError("Le prix doit comporter au maximum deux décimales.")
    return int(prix * 100)


# Le prix dépend de chaque exemplaire, donc cette colonne ne figure que dans les tris du stock.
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

    # On met les valeurs manquantes de côté avant le tri pour qu’elles restent à la fin même en décroissant.
    presentes = [ligne for ligne in lignes if ligne[colonne] is not None]
    absentes = [ligne for ligne in lignes if ligne[colonne] is None]
    presentes.sort(key=valeur, reverse=ordre == "desc")
    return presentes + absentes


# Ici on vérifie la conversion. La classe Evaluation contrôle ensuite l’intervalle de 0 à 20.
def lire_note(texte):
    try:
        return int(texte)
    except ValueError:
        raise ValueError("La note doit être un entier de 0 à 20.") from None


# La démo et les tests peuvent fournir leur propre base sans toucher à la cave normale.
def creer_app(config=None):
    app = Flask(__name__)
    # Sans clé fournie par l’environnement, chaque redémarrage invalide les anciennes sessions.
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
    # SQLite peut créer le fichier, mais le dossier parent doit déjà exister.
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    database.initialiser(app.config["DATABASE"])

    # Gunicorn précharge l’application pour partager cette clé entre ses workers.
    cle_connexion = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cle_publique_connexion = b64encode(cle_connexion.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo,
    )).decode("ascii")
    protection_cle = padding.OAEP(padding.MGF1(hashes.SHA256()), hashes.SHA256(), None)

    # Ce bloc tourne avant la route. Il prépare le compte courant et vérifie les formulaires POST.
    @app.before_request
    def verifier_formulaire():
        # On recharge le compte à chaque requête pour récupérer son identifiant et son profil actuels.
        g.utilisateur = database.charger_utilisateur(app.config["DATABASE"], session.get("utilisateur_id"))
        # Connexion, inscription et fichiers statiques restent accessibles avant de se connecter.
        publics = ("connexion", "inscription", "static", None)
        if request.endpoint not in publics and g.utilisateur is None:
            session.clear()
            return redirect(url_for("connexion"))
        # Une page de connexion a aussi besoin d’un jeton, même pour un visiteur anonyme.
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        if request.method == "POST":
            jeton = request.form.get("csrf_token", "")
            # compare_digest attend ici deux chaînes ASCII. On rejette le jeton avant la comparaison s’il ne l’est pas.
            if not jeton.isascii() or not secrets.compare_digest(jeton, session["csrf_token"]):
                abort(400, description="Formulaire expiré : recharge la page avant de réessayer.")

    # Le navigateur peut garder les fichiers statiques en cache. Les pages peuvent contenir des données privées.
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
        # La durée de la session vient de la config Flask au-dessus.
        session.permanent = True

    def dechiffrer_formulaire(taille_max):
        try:
            cle_chiffree = b64decode(request.form.get("cle_connexion", ""), validate=True)
            iv = b64decode(request.form.get("iv_connexion", ""), validate=True)
            chiffre = b64decode(request.form.get("connexion_chiffree", ""), validate=True)
            if len(iv) != 12 or not 17 <= len(chiffre) <= taille_max:
                raise ValueError
            cle = cle_connexion.decrypt(cle_chiffree, protection_cle)
            return AESGCM(cle).decrypt(
                iv, chiffre, session["csrf_token"].encode("ascii"),
            ).decode("utf-8")
        except (ValueError, InvalidTag):
            raise ValueError("Formulaire chiffré invalide. Saisis à nouveau ton mot de passe.") from None

    def lire_mots_de_passe(nombre):
        try:
            saisies = json.loads(dechiffrer_formulaire(taille_max=nombre * 768 + 32))
        except (json.JSONDecodeError, RecursionError):
            saisies = None
        if (not isinstance(saisies, list) or len(saisies) != nombre
                or not all(isinstance(saisie, str) for saisie in saisies)):
            raise ValueError("Formulaire chiffré invalide.")
        return saisies

    # GET affiche la page. POST vérifie la confirmation et demande à SQLite de créer le compte et sa cave.
    @app.route("/inscription", methods=["GET", "POST"])
    def inscription():
        if g.utilisateur is not None:
            return redirect(url_for("accueil"))
        if request.method == "POST":
            try:
                # Le navigateur chiffre les deux saisies ensemble dans un tableau JSON.
                mot_de_passe, confirmation = lire_mots_de_passe(2)
                if mot_de_passe != confirmation:
                    raise ValueError("Les deux mots de passe ne correspondent pas.")
                utilisateur = database.inscrire(
                    app.config["DATABASE"], request.form.get("identifiant", ""),
                    request.form.get("email", ""), mot_de_passe,
                )
            except ValueError as erreur:
                flash(str(erreur), "erreur")
                return render_template("inscription.html", cle_connexion=cle_publique_connexion), 400
            # Après l’inscription, on ouvre directement la session du nouveau compte.
            ouvrir_session(utilisateur)
            flash("Compte créé ! Bienvenue dans votre cave.", "succes")
            return redirect(url_for("accueil"))
        return render_template("inscription.html", cle_connexion=cle_publique_connexion)

    # La base vérifie le mot de passe. Flask ouvre la session seulement si elle renvoie un utilisateur.
    @app.route("/connexion", methods=["GET", "POST"])
    def connexion():
        if g.utilisateur is not None:
            return redirect(url_for("accueil"))
        if request.method == "POST":
            try:
                # Jusqu’à 512 octets UTF-8 pour le mot de passe, plus 16 pour le tag AES.
                mot_de_passe = dechiffrer_formulaire(taille_max=528)
            except ValueError as erreur:
                flash(str(erreur), "erreur")
                return render_template("connexion.html", cle_connexion=cle_publique_connexion), 400
            utilisateur = database.authentifier(
                app.config["DATABASE"], request.form.get("identifiant", ""), mot_de_passe,
            )
            # Même message si le compte est inconnu ou si le mot de passe est faux.
            if utilisateur is None:
                flash("Identifiant ou mot de passe incorrect.", "erreur")
                return render_template("connexion.html", cle_connexion=cle_publique_connexion), 401
            ouvrir_session(utilisateur)
            return redirect(url_for("accueil"))
        return render_template("connexion.html", cle_connexion=cle_publique_connexion)

    # La déconnexion passe par un formulaire POST et reçoit donc le même contrôle du jeton.
    @app.post("/deconnexion")
    def deconnexion():
        session.clear()
        return redirect(url_for("connexion"))

    # Les templates utilisent le filtre euros pour afficher les centimes à la française.
    @app.template_filter("date_fr")
    def date_fr(valeur):
        try:
            return date.fromisoformat(valeur).strftime("%d/%m/%Y")
        except (TypeError, ValueError):
            return valeur if valeur is not None else ""

    @app.template_filter("euros")
    def euros(centimes):
        return f"{centimes / 100:,.2f}".replace(",", " ").replace(".", ",") + " €"

    # Cette fonction sert aussi quand un formulaire échoue et qu’on doit réafficher la page avec une 400.
    def afficher_cave(code=200):
        cave = database.consulter_cave(app.config["DATABASE"], g.utilisateur.id)
        # Les critères viennent de l’URL, donc ils peuvent être conservés au rechargement.
        recherche = database.normaliser(request.args.get("recherche", ""))
        type_vin = request.args.get("type", "")
        etagere_id = request.args.get("etagere", type=int)
        tri = request.args.get("tri", "")
        ordre = request.args.get("ordre", "asc")

        # Le même filtre nom, domaine et type s’applique au catalogue et aux bouteilles.
        def correspond(ligne):
            texte = database.normaliser(ligne["nom_cuvee"] + " " + ligne["domaine"])
            return recherche in texte and (not type_vin or ligne["type"] == type_vin)

        vins = [vin for vin in cave["vins"] if correspond(vin)]
        bouteilles = [bouteille for bouteille in cave["bouteilles"] if correspond(bouteille)]
        # Le lien d’une étagère ne filtre que le stock. Le catalogue est commun.
        if etagere_id is not None:
            bouteilles = [bouteille for bouteille in bouteilles if bouteille["etagere_id"] == etagere_id]
        # Les listes de colonnes servent aussi à ignorer un tri inconnu envoyé dans l’URL.
        if tri in TRIS_VINS:
            vins = trier_lignes(vins, tri, ordre)
        if tri in TRIS_STOCK:
            bouteilles = trier_lignes(bouteilles, tri, ordre)
        # Le formulaire d’ajout garde la liste complète des vins, même si la recherche masque des résultats.
        cave.update(catalogue=cave["vins"], vins=vins, bouteilles=bouteilles, tris=TRIS_STOCK, types_vins=TYPES_VINS)
        return render_template("index.html", **cave), code

    @app.get("/")
    def accueil():
        return afficher_cave()

    # La route lit la capacité. La limite d’étagères et l’unicité du nom sont vérifiées dans la base.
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

    # Il faut la confirmation du formulaire. La base vérifie ensuite que l’étagère appartient au compte et qu’elle est vide.
    @app.post("/etageres/<int:etagere_id>/supprimer")
    def supprimer_etagere(etagere_id):
        try:
            if request.form.get("confirmation") != "oui":
                raise ValueError("Confirmez la suppression de l'étagère.")
            database.supprimer_etagere(app.config["DATABASE"], g.utilisateur.id, etagere_id)
        # On renvoie aussi 404 pour l’étagère d’un autre compte, sans révéler qu’elle existe.
        except PermissionError:
            abort(404)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return afficher_cave(400)
        flash("Étagère supprimée. Son emplacement est de nouveau disponible.", "succes")
        return redirect(url_for("accueil", _anchor="etageres"))

    # Nom et capacité partent ensemble dans la même opération. Une erreur laisse l’étagère telle quelle.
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

    # Cette route change la capacité toute seule, l’autre formulaire modifie aussi le nom.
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

    # Cette action ajoute une référence au catalogue. Le rangement des bouteilles se fait dans un autre formulaire.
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
        # Si la référence existe déja, on indique à l’utilisateur qu’il peut la sélectionner.
        flash("Vin ajouté au catalogue !" if nouveau else "Ce vin existe déjà : sélectionne-le pour ajouter tes bouteilles.", "succes")
        return redirect(url_for("accueil", _anchor="catalogue"))

    # Le compte vient de la session. Le formulaire fournit l’étagère, le vin, la quantité et le prix.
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
        # La redirection revient à la section stock et évite de renvoyer le POST en actualisant la page.
        flash("Bouteilles rangées dans la cave !", "succes")
        return redirect(url_for("accueil", _anchor="stock"))

    # On modifie le prix d’une bouteille précise, même si d’autres exemplaires ont le même vin.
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

    # Le retrait est définitif. Pour garder une trace avec une note, on utilise la route d’archivage.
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


    # Le paramètre utilisateur vient de la requête en cours. Le formulaire ne choisit pas le compte à modifier.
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
                return render_template("profil.html", cle_connexion=cle_publique_connexion), 400
            flash("Profil mis à jour !", "succes")
            return redirect(url_for("profil"))
        return render_template("profil.html", cle_connexion=cle_publique_connexion)

    # Cette route prend le compte de la session et vérifie le mot de passe actuel avant le changement.
    @app.post("/profil/mot-de-passe")
    def changer_mot_de_passe():
        try:
            actuel, nouveau, confirmation = lire_mots_de_passe(3)
            if nouveau != confirmation:
                raise ValueError("Les deux nouveaux mots de passe ne correspondent pas.")
            database.changer_mot_de_passe(app.config["DATABASE"], g.utilisateur, actuel, nouveau)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            return render_template("profil.html", cle_connexion=cle_publique_connexion), 400
        ouvrir_session(g.utilisateur)
        flash("Mot de passe modifié !", "succes")
        return redirect(url_for("profil"))

    # La fiche affiche le vin et les avis des membres. Les prix d’achat restent dans les caves.
    @app.get("/vins/<int:vin_id>")
    def fiche_vin(vin_id):
        try:
            vin, evaluations, moyenne = database.consulter_vin(app.config["DATABASE"], vin_id)
        except LookupError:
            abort(404)
        return render_template("vin.html", vin=vin, evaluations=evaluations, moyenne=moyenne)

    # On charge les dégustations du compte connecté et on transmet le sens du tri par note.
    @app.get("/historique")
    def historique():
        degustations = database.consulter_historique(
            app.config["DATABASE"], g.utilisateur.id, request.args.get("ordre")
        )
        return render_template("historique.html", degustations=degustations)

    # Le formulaire indique la destination. La base vérifie à qui elle appartient et s’il reste de la place.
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

    # La note est obligatoire, le commentaire peut rester vide. Après l’archivage, on arrive dans l’historique.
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

    # L’identifiant de la bouteille sert à retrouver l’avis. Seul l’auteur peut le modifier.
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


# Ce serveur se lance quand on exécute app.py. Les tests importent seulement creer_app.
if __name__ == "__main__":
    creer_app().run(host="127.0.0.1", port=5000)
