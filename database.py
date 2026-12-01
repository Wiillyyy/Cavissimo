"""Requêtes SQLite et opérations métier, sans dépendance à Flask."""

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

from models import Bouteille, Cave, Etagere, Evaluation, Utilisateur, Vin


# Vérifier aussi un hash pour un identifiant inconnu évite une réponse immédiate
# qui permettrait de distinguer facilement les comptes existants.
HASH_FACTICE = generate_password_hash("mot-de-passe-factice-inutilisable")

#Le calcul qui vérifie un mot de passe prend volontairement du temps. Si Cavissimo répondait immédiatement quand l’identifiant
# est inconnu, quelqu’un pourrait comparer les temps de réponse pour deviner quels comptes existent, 
# même si le message affiché est identique.
#C’est là que HASH_FACTICE intervient. Si le compte existe, Cavissimo vérifie le mot de passe contre le hash du compte. 
#Si le compte est inconnu, il fait quand même une vérification contre le hash factice, 
#puis renvoie toujours un échec. Les deux chemins font ainsi un travail similaire.
#La chaîne "mot-de-passe-factice-inutilisable" peut être publique. 
#Même si quelqu’un la saisit, le code ignore le résultat de cette vérification et refuse la connexion pour un identifiant inconnu.


# Ce bloc gère la connexion SQLite du début à la fin. Il valide les écritures à la sortie du with et les annule si une exception remonte.
@contextmanager
def connexion(chemin):
    base = sqlite3.connect(chemin)
    # On peut lire une colonne par son nom, et SQLite vérifie les liens entre les tables.
    base.row_factory = sqlite3.Row
    base.execute("PRAGMA foreign_keys = ON")
    try:
        # Le code appelant utilise la connexion ici. Si une étape échoue, tout ce qui est en cours est annulé.
        yield base
        base.commit()
    except Exception:
        base.rollback()
        raise
    finally:
        base.close()


# Au démarrage, on crée les tables qui manquent et on met les anciennes bases au format actuel.
def initialiser(chemin):
    # Sauvegarde SQLite avant la migration de la première version, sans comptes.
    # backup() copie aussi les données éventuellement présentes dans le journal.
    with connexion(chemin) as base:
        colonnes = {ligne["name"] for ligne in base.execute("PRAGMA table_info(etageres)")}
        ancienne_version = bool(colonnes) and "cave_id" not in colonnes
        # Cette sauvegarde ne concerne que le schéma d’avant les comptes.
        if ancienne_version:
            sauvegarde = Path(chemin).with_name(
                "cavissimo-avant-comptes-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".sqlite3"
            )
            with closing(sqlite3.connect(sauvegarde)) as copie:
                base.backup(copie)

    with connexion(chemin) as base:
        # Seule cette migration désactive les clés étrangères, avant d'ouvrir
        # la transaction, pour reconstruire la contrainte d'unicité des étagères.
        base.execute("PRAGMA foreign_keys = OFF")
        base.execute("BEGIN IMMEDIATE")
        base.execute("""
            CREATE TABLE IF NOT EXISTS utilisateurs (
                id INTEGER PRIMARY KEY,
                identifiant TEXT NOT NULL,
                identifiant_cle TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL,
                mot_de_passe_hash TEXT NOT NULL
            )
        """)
        base.execute("""
            CREATE TABLE IF NOT EXISTS caves (
                id INTEGER PRIMARY KEY,
                utilisateur_id INTEGER NOT NULL UNIQUE REFERENCES utilisateurs(id)
            )
        """)
        if ancienne_version:
            base.execute("""
                CREATE TABLE etageres_comptes (
                    id INTEGER PRIMARY KEY,
                    cave_id INTEGER REFERENCES caves(id),
                    nom TEXT NOT NULL,
                    nom_cle TEXT NOT NULL,
                    capacite_max INTEGER NOT NULL CHECK(capacite_max > 0),
                    UNIQUE(cave_id, nom_cle)
                )
            """)
            base.execute("""
                INSERT INTO etageres_comptes (id, nom, nom_cle, capacite_max)
                SELECT id, nom, nom_cle, capacite_max FROM etageres
            """)
            base.execute("DROP TABLE etageres")
            base.execute("ALTER TABLE etageres_comptes RENAME TO etageres")
        base.execute("""
            CREATE TABLE IF NOT EXISTS etageres (
                id INTEGER PRIMARY KEY,
                cave_id INTEGER REFERENCES caves(id),
                nom TEXT NOT NULL,
                nom_cle TEXT NOT NULL,
                capacite_max INTEGER NOT NULL CHECK(capacite_max > 0),
                UNIQUE(cave_id, nom_cle)
            )
        """)
        base.execute("""
            CREATE TABLE IF NOT EXISTS vins (
                id INTEGER PRIMARY KEY,
                domaine TEXT NOT NULL,
                nom_cuvee TEXT NOT NULL,
                type TEXT NOT NULL CHECK(type IN ('rouge', 'blanc', 'rosé', 'effervescent')),
                millesime INTEGER NOT NULL CHECK(millesime > 0),
                region TEXT NOT NULL,
                identite TEXT NOT NULL UNIQUE
            )
        """)
        base.execute("""
            CREATE TABLE IF NOT EXISTS bouteilles (
                id INTEGER PRIMARY KEY,
                vin_id INTEGER NOT NULL REFERENCES vins(id),
                etagere_id INTEGER NOT NULL REFERENCES etageres(id),
                prix_centimes INTEGER NOT NULL CHECK(prix_centimes >= 0),
                date_ajout TEXT NOT NULL
            )
        """)
        # user_version évite de rejouer les changements de colonnes à chaque démarrage.
        version = base.execute("PRAGMA user_version").fetchone()[0]
        if version < 3:
            migrer_degustations(base)
        # On vérifie que les relations sont encore valides avant de valider la migration.
        if base.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise RuntimeError("La migration a été annulée : relations SQLite invalides.")
        base.execute("PRAGMA user_version = 3")


# La version 3 ajoute la fiche détaillée du vin et rattache chaque dégustation à un exemplaire physique.
def migrer_degustations(base):
    """Conserve les bouteilles et permet une bouteille archivée sans étagère."""
    base.execute("ALTER TABLE vins ADD COLUMN description TEXT NOT NULL DEFAULT ''")
    base.execute("ALTER TABLE vins ADD COLUMN photo TEXT NOT NULL DEFAULT ''")
    base.execute("""
        CREATE TABLE bouteilles_v3 (
            id INTEGER PRIMARY KEY,
            vin_id INTEGER NOT NULL REFERENCES vins(id),
            etagere_id INTEGER REFERENCES etageres(id),
            prix_centimes INTEGER NOT NULL CHECK(prix_centimes >= 0),
            date_ajout TEXT NOT NULL
        )
    """)
    base.execute("""
        INSERT INTO bouteilles_v3 (id, vin_id, etagere_id, prix_centimes, date_ajout)
        SELECT id, vin_id, etagere_id, prix_centimes, date_ajout FROM bouteilles
    """)
    # On a recopié les identifiants, donc les exemplaires restent les mêmes dans la nouvelle table.
    base.execute("DROP TABLE bouteilles")
    base.execute("ALTER TABLE bouteilles_v3 RENAME TO bouteilles")
    base.execute("""
        CREATE TABLE evaluations (
            bouteille_id INTEGER PRIMARY KEY REFERENCES bouteilles(id),
            utilisateur_id INTEGER NOT NULL REFERENCES utilisateurs(id),
            date_sortie TEXT NOT NULL,
            note INTEGER NOT NULL CHECK(note BETWEEN 0 AND 20),
            commentaire TEXT NOT NULL
        )
    """)


# Cette forme sert à comparer ou à rechercher du texte. Les valeurs d’origine restent disponibles pour l’affichage.
def normaliser(texte):
    """Ignore la casse et les espaces répétés pour identifier les doublons."""
    return " ".join(texte.split()).casefold()


# Le reste du code manipule un objet Utilisateur. Quand la requête ne trouve personne, on propage None.
def utilisateur_depuis_ligne(ligne):
    if ligne is None:
        return None
    return Utilisateur(ligne["identifiant"], ligne["email"], ligne["mot_de_passe_hash"], ligne["id"])


# Flask appelle cette fonction avec l’identifiant de la session pour retrouver le compte courant.
def charger_utilisateur(chemin, utilisateur_id):
    with connexion(chemin) as base:
        ligne = base.execute("SELECT * FROM utilisateurs WHERE id = ?", (utilisateur_id,)).fetchone()
    return utilisateur_depuis_ligne(ligne)


# La création du compte et de la cave se valide en une fois.
def inscrire(chemin, identifiant, email, mot_de_passe):
    utilisateur = Utilisateur.creer(identifiant, email, mot_de_passe)
    try:
        with connexion(chemin) as base:
            base.execute("BEGIN IMMEDIATE")
            # Ce test est fait dans la transaction pour qu’un seul compte récupère les anciennes étagères.
            premier_compte = base.execute("SELECT COUNT(*) FROM utilisateurs").fetchone()[0] == 0
            resultat = base.execute("""
                INSERT INTO utilisateurs (identifiant, identifiant_cle, email, mot_de_passe_hash)
                VALUES (?, ?, ?, ?)
            """, (utilisateur.identifiant, normaliser(utilisateur.identifiant),
                  utilisateur.email, utilisateur.mot_de_passe_hash))
            utilisateur.id = resultat.lastrowid
            cave_id = base.execute("INSERT INTO caves (utilisateur_id) VALUES (?)", (utilisateur.id,)).lastrowid
            if premier_compte:
                # Les anciennes étagères, et donc leurs bouteilles, sont conservées.
                base.execute("UPDATE etageres SET cave_id = ? WHERE cave_id IS NULL", (cave_id,))
    except sqlite3.IntegrityError:
        raise ValueError("Cet identifiant est déjà utilisé.") from None
    return utilisateur


# On réutilise la validation du modèle en conservant le hash du mot de passe actuel.
def modifier_profil(chemin, utilisateur, identifiant, email):
    profil = Utilisateur(identifiant, email, utilisateur.mot_de_passe_hash, utilisateur.id)
    try:
        with connexion(chemin) as base:
            base.execute("""
                UPDATE utilisateurs SET identifiant = ?, identifiant_cle = ?, email = ? WHERE id = ?
            """, (profil.identifiant, normaliser(profil.identifiant), profil.email, profil.id))
    except sqlite3.IntegrityError:
        raise ValueError("Cet identifiant est déjà utilisé.") from None


def changer_mot_de_passe(chemin, utilisateur, actuel, nouveau):
    if not 1 <= len(actuel) <= 128 or not utilisateur.verifier_mot_de_passe(actuel):
        raise ValueError("Mot de passe actuel incorrect.")
    compte = Utilisateur.creer(utilisateur.identifiant, utilisateur.email, nouveau)
    with connexion(chemin) as base:
        # Si un autre changement a déjà remplacé le hash, cette demande ne peut plus l’écraser.
        resultat = base.execute(
            "UPDATE utilisateurs SET mot_de_passe_hash = ? WHERE id = ? AND mot_de_passe_hash = ?",
            (compte.mot_de_passe_hash, utilisateur.id, utilisateur.mot_de_passe_hash),
        )
        if resultat.rowcount != 1:
            raise ValueError("Le mot de passe a changé. Réessaie avec le mot de passe actuel.")


# On cherche le compte avec la clé normalisée, puis on demande à Werkzeug de vérifier le mot de passe.
def authentifier(chemin, identifiant, mot_de_passe):
    with connexion(chemin) as base:
        ligne = base.execute("SELECT * FROM utilisateurs WHERE identifiant_cle = ?", (normaliser(identifiant),)).fetchone()
    utilisateur = utilisateur_depuis_ligne(ligne)
    if not 1 <= len(mot_de_passe) <= 128:
        return None
    if utilisateur is None:
        check_password_hash(HASH_FACTICE, mot_de_passe)
        return None
    return utilisateur if utilisateur.verifier_mot_de_passe(mot_de_passe) else None


# Les fonctions de stock repartent de l’identifiant du compte connecté pour retrouver sa cave dans SQLite.
def obtenir_cave(base, utilisateur_id):
    ligne = base.execute("SELECT * FROM caves WHERE utilisateur_id = ?", (utilisateur_id,)).fetchone()
    if ligne is None:
        raise PermissionError("Cave inaccessible.")
    cave = Cave(ligne["id"], ligne["utilisateur_id"])
    cave.verifier_proprietaire(utilisateur_id)
    return cave


# On compte les étagères de la cave avant d’ajouter la suivante. SQLite vérifie aussi l’unicité du nom dans cette cave.
def creer_etagere(chemin, utilisateur_id, nom, capacite):
    etagere = Etagere(nom, capacite)
    try:
        with connexion(chemin) as base:
            base.execute("BEGIN IMMEDIATE")
            cave = obtenir_cave(base, utilisateur_id)
            # On compte les étagères de la cave avant l’insertion, pendant que la transaction est ouverte.
            nombre = base.execute("SELECT COUNT(*) FROM etageres WHERE cave_id = ?", (cave.id,)).fetchone()[0]
            cave.verifier_ajout_etagere(nombre)
            base.execute(
                "INSERT INTO etageres (cave_id, nom, nom_cle, capacite_max) VALUES (?, ?, ?, ?)",
                (cave.id, etagere.nom, normaliser(etagere.nom), etagere.capacite_max),
            )
    except sqlite3.IntegrityError:
        raise ValueError("Une étagère porte déjà ce nom.") from None


# Le catalogue contient les références de vin. La valeur de retour indique si une nouvelle référence a été créée.
def creer_vin(chemin, domaine, nom_cuvee, type_vin, millesime, region, description="", photo=""):
    vin = Vin(domaine, nom_cuvee, type_vin, millesime, region)
    description, photo = Vin.valider_fiche(description, photo)
    # La clé combine les infos de la référence. Elle sert à retrouver un vin malgré la casse ou les espaces.
    identite = json.dumps([
        normaliser(vin.domaine), normaliser(vin.nom_cuvee), vin.type,
        vin.millesime, normaliser(vin.region),
    ], ensure_ascii=False)
    with connexion(chemin) as base:
        # Une référence existante est réutilisée, sans écraser ses informations.
        resultat = base.execute(
            """INSERT INTO vins (domaine, nom_cuvee, type, millesime, region, identite, description, photo)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(identite) DO NOTHING""",
            (vin.domaine, vin.nom_cuvee, vin.type, vin.millesime, vin.region, identite, description, photo),
        )
        return resultat.rowcount == 1


# On charge l’étagère et son stock sur la connexion déjà ouverte pour appliquer les règles métier dans la même transaction.
def charger_etagere(base, utilisateur_id, etagere_id):
    """Reconstitue une étagère et ses objets après contrôle du propriétaire."""
    cave = obtenir_cave(base, utilisateur_id)
    ligne_etagere = base.execute(
        "SELECT * FROM etageres WHERE id = ? AND cave_id = ?", (etagere_id, cave.id),
    ).fetchone()
    if ligne_etagere is None:
        raise PermissionError("Étagère inaccessible.")
    etagere = Etagere(ligne_etagere["nom"], ligne_etagere["capacite_max"])
    # On recrée les objets Bouteille pour que le modèle puisse calculer l’occupation réelle.
    stock = base.execute("""
        SELECT b.prix_centimes, v.* FROM bouteilles b
        JOIN vins v ON v.id = b.vin_id WHERE b.etagere_id = ?
    """, (etagere_id,)).fetchall()
    for ligne in stock:
        vin = Vin(ligne["domaine"], ligne["nom_cuvee"], ligne["type"], ligne["millesime"], ligne["region"])
        etagere.ajouter_bouteille(Bouteille(vin, ligne["prix_centimes"] / 100))
    return etagere


# Une étagère vide peut être supprimée. Le contrôle utilise les bouteilles encore présentes en base.
def supprimer_etagere(chemin, utilisateur_id, etagere_id):
    with connexion(chemin) as base:
        # Aucun ajout ne peut se glisser entre le contrôle et la suppression.
        base.execute("BEGIN IMMEDIATE")
        etagere = charger_etagere(base, utilisateur_id, etagere_id)
        etagere.verifier_suppression()
        base.execute("DELETE FROM etageres WHERE id = ?", (etagere_id,))


# Ce formulaire peut changer le nom et la capacité en une seule fois.
def modifier_etagere(chemin, utilisateur_id, etagere_id, nom, capacite):
    try:
        with connexion(chemin) as base:
            base.execute("BEGIN IMMEDIATE")
            etagere = charger_etagere(base, utilisateur_id, etagere_id)
            etagere.renommer(nom)
            etagere.changer_capacite(capacite)
            # Le nom et la capacité sont enregistrés ensemble ou pas du tout.
            base.execute("""
                UPDATE etageres SET nom = ?, nom_cle = ?, capacite_max = ? WHERE id = ?
            """, (etagere.nom, normaliser(etagere.nom), etagere.capacite_max, etagere_id))
    except sqlite3.IntegrityError:
        raise ValueError("Une étagère porte déjà ce nom dans votre cave.") from None


# Cette opération ne touche qu’à la capacité. Le modèle vérifie qu’il reste assez de place pour le stock actuel.
def changer_capacite(chemin, utilisateur_id, etagere_id, nouvelle):
    with connexion(chemin) as base:
        # Le stock reste stable pendant la vérification et la modification.
        base.execute("BEGIN IMMEDIATE")
        etagere = charger_etagere(base, utilisateur_id, etagere_id)
        etagere.changer_capacite(nouvelle)
        base.execute("UPDATE etageres SET capacite_max = ? WHERE id = ?", (etagere.capacite_max, etagere_id))


# Le lot utilise une seule référence de vin. S’il ne tient pas en entier, la transaction ne laisse aucune bouteille ajoutée.
def ajouter_bouteilles(chemin, utilisateur_id, etagere_id, vin_id, quantite, prix_centimes):
    Etagere._verifier_entier_positif(quantite)
    if (not isinstance(prix_centimes, int) or isinstance(prix_centimes, bool)
            or prix_centimes < 0):
        raise ValueError("Le prix doit être positif ou nul, exprimé en centimes.")

    with connexion(chemin) as base:
        # Le verrou couvre la lecture du stock ET les insertions : deux requêtes
        # simultanées ne peuvent pas réserver la même place.
        base.execute("BEGIN IMMEDIATE")
        etagere = charger_etagere(base, utilisateur_id, etagere_id)
        ligne_vin = base.execute("SELECT * FROM vins WHERE id = ?", (vin_id,)).fetchone()
        # Une référence peut manquer si le formulaire contient un ancien identifiant. Le lot est alors refusé.
        if ligne_vin is None:
            raise ValueError("Sélectionne une étagère et un vin existants.")

        vin = Vin(ligne_vin["domaine"], ligne_vin["nom_cuvee"], ligne_vin["type"],
                  ligne_vin["millesime"], ligne_vin["region"])

        # On vérifie la place pour tout le lot avant la première insertion.
        if not etagere.peut_accueillir(quantite):
            places = etagere.capacite_max - etagere.occupation()
            raise ValueError(f"Pas assez de place : {places} place(s) disponible(s). Aucun ajout effectué.")

        # Une ligne par exemplaire permet ensuite de déplacer ou retirer une seule bouteille.
        for _ in range(quantite):
            bouteille = Bouteille(vin, prix_centimes / 100)
            etagere.ajouter_bouteille(bouteille)
            base.execute("""
                INSERT INTO bouteilles (vin_id, etagere_id, prix_centimes, date_ajout)
                VALUES (?, ?, ?, ?)
            """, (vin_id, etagere_id, prix_centimes, bouteille.date_ajout.isoformat()))


# La jointure avec les étagères écarte aussi les bouteilles archivées, dont l’étagère vaut NULL.
def consulter_bouteille_active(base, utilisateur_id, bouteille_id):
    ligne = base.execute("""
        SELECT b.*, v.domaine, v.nom_cuvee, v.type, v.millesime, v.region FROM bouteilles b
        JOIN vins v ON v.id = b.vin_id
        JOIN etageres e ON e.id = b.etagere_id
        JOIN caves c ON c.id = e.cave_id
        WHERE b.id = ? AND c.utilisateur_id = ?
    """, (bouteille_id, utilisateur_id)).fetchone()
    if ligne is None:
        raise PermissionError("Bouteille inaccessible.")
    return ligne


# On reconstruit un objet Bouteille à partir d’une ligne qui a déjà passé le contrôle d’accès.
def charger_bouteille(base, utilisateur_id, bouteille_id):
    ligne = consulter_bouteille_active(base, utilisateur_id, bouteille_id)
    vin = Vin(ligne["domaine"], ligne["nom_cuvee"], ligne["type"], ligne["millesime"], ligne["region"])
    return Bouteille(vin, ligne["prix_centimes"] / 100)


# Le prix concerne un exemplaire précis. En base, on garde les centimes entiers pour éviter les erreurs d’arrondi.
def modifier_prix_bouteille(chemin, utilisateur_id, bouteille_id, prix_centimes):
    if (not isinstance(prix_centimes, int) or isinstance(prix_centimes, bool)
            or prix_centimes < 0):
        raise ValueError("Le prix doit être positif ou nul, exprimé en centimes.")
    with connexion(chemin) as base:
        base.execute("BEGIN IMMEDIATE")
        bouteille = charger_bouteille(base, utilisateur_id, bouteille_id)
        bouteille.modifier_prix(prix_centimes / 100)
        base.execute("UPDATE bouteilles SET prix_centimes = ? WHERE id = ?", (prix_centimes, bouteille_id))


# Le retrait efface la ligne de stock et libère la place sur l’étagère. La fiche du vin reste dans le catalogue.
def retirer_bouteille(chemin, utilisateur_id, bouteille_id):
    """Retire un exemplaire physique en conservant sa référence de vin."""
    with connexion(chemin) as base:
        base.execute("BEGIN IMMEDIATE")
        charger_bouteille(base, utilisateur_id, bouteille_id)
        base.execute("DELETE FROM bouteilles WHERE id = ?", (bouteille_id,))


# Un déplacement change l’étagère de rattachement. L’exemplaire garde son prix et sa date d’ajout.
def deplacer_bouteille(chemin, utilisateur_id, bouteille_id, destination_id):
    with connexion(chemin) as base:
        base.execute("BEGIN IMMEDIATE")
        bouteille = consulter_bouteille_active(base, utilisateur_id, bouteille_id)
        # On refuse un déplacement vers l’étagère actuelle avant de vérifier la capacité de destination.
        if bouteille["etagere_id"] == destination_id:
            raise ValueError("Choisis une autre étagère.")
        # Cet appel vérifie le propriétaire de la destination et charge son stock actuel.
        destination = charger_etagere(base, utilisateur_id, destination_id)
        if not destination.peut_accueillir(1):
            raise ValueError("L’étagère de destination est pleine.")
        base.execute("UPDATE bouteilles SET etagere_id = ? WHERE id = ?", (destination_id, bouteille_id))


# L’archivage garde l’exemplaire pour l’historique et libère sa place en mettant son étagère à NULL.
def archiver_bouteille(chemin, utilisateur_id, bouteille_id, note, commentaire):
    evaluation = Evaluation(note, commentaire)
    with connexion(chemin) as base:
        base.execute("BEGIN IMMEDIATE")
        consulter_bouteille_active(base, utilisateur_id, bouteille_id)
        # La bouteille quitte le stock et son évaluation est ajoutée dans la même transaction.
        base.execute("UPDATE bouteilles SET etagere_id = NULL WHERE id = ?", (bouteille_id,))
        base.execute("""
            INSERT INTO evaluations (bouteille_id, utilisateur_id, date_sortie, note, commentaire)
            VALUES (?, ?, ?, ?, ?)
        """, (bouteille_id, utilisateur_id, date.today().isoformat(), evaluation.note, evaluation.commentaire))


# La mise à jour vise à la fois la bouteille et l’auteur de l’avis.
def modifier_evaluation(chemin, utilisateur_id, bouteille_id, note, commentaire):
    evaluation = Evaluation(note, commentaire)
    with connexion(chemin) as base:
        resultat = base.execute("""
            UPDATE evaluations SET note = ?, commentaire = ?
            WHERE bouteille_id = ? AND utilisateur_id = ?
        """, (evaluation.note, evaluation.commentaire, bouteille_id, utilisateur_id))
        # Le filtre exige aussi le bon auteur, donc zéro ligne modifiée revient à un avis inaccessible.
        if resultat.rowcount == 0:
            raise PermissionError("Évaluation inaccessible.")


# La fiche rassemble les avis des différents comptes qui ont dégusté ce vin.
def consulter_vin(chemin, vin_id):
    with connexion(chemin) as base:
        vin = base.execute("SELECT * FROM vins WHERE id = ?", (vin_id,)).fetchone()
        if vin is None:
            raise LookupError("Vin introuvable.")
        evaluations = base.execute("""
            SELECT u.identifiant, e.note, e.commentaire
            FROM evaluations e JOIN utilisateurs u ON u.id = e.utilisateur_id
            JOIN bouteilles b ON b.id = e.bouteille_id WHERE b.vin_id = ?
            ORDER BY e.date_sortie DESC, e.bouteille_id DESC
        """, (vin_id,)).fetchall()
    # Quand il n’y a aucun avis, le template affiche « Non évalué ».
    moyenne = None
    if evaluations:
        total = sum(evaluation["note"] for evaluation in evaluations)
        moyenne = total / len(evaluations)
    return vin, evaluations, moyenne


# Cette liste est privée. Le filtre sur l’auteur limite les résultats au compte connecté.
def consulter_historique(chemin, utilisateur_id, ordre):
    with connexion(chemin) as base:
        historique = base.execute("""
            SELECT e.*, v.nom_cuvee, v.domaine FROM evaluations e
            JOIN bouteilles b ON b.id = e.bouteille_id JOIN vins v ON v.id = b.vin_id
            WHERE e.utilisateur_id = ? ORDER BY e.date_sortie DESC, e.bouteille_id DESC
        """, (utilisateur_id,)).fetchall()
    # Sans tri explicite, l’historique garde l’ordre décroissant des dates de dégustation.
    if ordre in ("asc", "desc"):
        historique.sort(key=lambda evaluation: evaluation["note"], reverse=ordre == "desc")
    return historique


# On prépare les étagères et le stock du compte, le catalogue commun et les indicateurs du tableau de bord.
def consulter_cave(chemin, utilisateur_id):
    with connexion(chemin) as base:
        # Les lectures du tableau de bord utilisent le même état de la base.
        base.execute("BEGIN")
        cave = obtenir_cave(base, utilisateur_id)
        # Le LEFT JOIN garde les étagères vides dans le résultat. COUNT(b.id) leur donne une occupation de zéro.
        etageres = base.execute("""
            SELECT e.*, COUNT(b.id) AS occupation FROM etageres e
            LEFT JOIN bouteilles b ON b.etagere_id = e.id
            WHERE e.cave_id = ? GROUP BY e.id ORDER BY e.id
        """, (cave.id,)).fetchall()
        # Cette requête lit le catalogue et les moyennes de tous les membres.
        vins = base.execute("""
            SELECT v.*, AVG(e.note) AS moyenne FROM vins v
            LEFT JOIN bouteilles b ON b.vin_id = v.id
            LEFT JOIN evaluations e ON e.bouteille_id = b.id
            GROUP BY v.id ORDER BY v.domaine, v.nom_cuvee, v.millesime
        """).fetchall()
        # La liste de stock est séparée du catalogue et limitée à la cave connectée.
        bouteilles = base.execute("""
            SELECT b.*, v.domaine, v.nom_cuvee, v.type, v.millesime, v.region, e.nom AS etagere
            FROM bouteilles b JOIN vins v ON v.id = b.vin_id
            JOIN etageres e ON e.id = b.etagere_id WHERE e.cave_id = ? ORDER BY b.id DESC
        """, (cave.id,)).fetchall()
    # Les bouteilles récupèrent la moyenne de leur référence pour pouvoir être triées par note.
    moyennes = {vin["id"]: vin["moyenne"] for vin in vins}
    bouteilles = [dict(bouteille, moyenne=moyennes[bouteille["vin_id"]]) for bouteille in bouteilles]
    # La capacité totale additionne les places de toutes les étagères installées.
    capacite = sum(e["capacite_max"] for e in etageres)
    # Pour une cave vide, on laisse le pourcentage d’occupation absent et on évite la division par zéro.
    stats = {
        "bouteilles": len(bouteilles), "references": len({b["vin_id"] for b in bouteilles}),
        "etageres": len(etageres), "capacite": capacite,
        "occupation": round(len(bouteilles) / capacite * 100) if capacite else None,
        "valeur_centimes": sum(b["prix_centimes"] for b in bouteilles),
    }
    return {
        "etageres": etageres, "vins": vins, "bouteilles": bouteilles, "stats": stats,
        "max_etageres": Cave.MAX_ETAGERES,
        # Conserve aussi l'affichage des anciennes caves qui auraient plus de 5 étagères.
        "emplacements_etageres": max(Cave.MAX_ETAGERES, len(etageres)),
    }
