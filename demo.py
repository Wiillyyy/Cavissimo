"""Lance Cavissimo avec un jeu de démonstration dans une base temporaire."""

from pathlib import Path
from tempfile import TemporaryDirectory

import database
from app import creer_app


MOT_DE_PASSE_DEMO = "cavissimo-demo-2026"


# Les deux comptes ont des étagères séparées et utilisent les mêmes références de vins.
def peupler_demo(chemin):
    alice = database.inscrire(chemin, "Alice", "alice@example.com", MOT_DE_PASSE_DEMO)
    bob = database.inscrire(chemin, "Bob", "bob@example.com", MOT_DE_PASSE_DEMO)
    database.creer_etagere(chemin, alice.id, "Rouges", 10)
    database.creer_etagere(chemin, alice.id, "À déguster", 4)
    database.creer_etagere(chemin, bob.id, "Blancs", 8)

    database.creer_vin(chemin, "Domaine des amis", "Cuvée du partage", "rouge", 2022, "Savoie",
                       description="Un rouge à découvrir entre amis.",
                       photo="/static/etiquettes/cuvee-du-partage.webp")
    database.creer_vin(chemin, "Domaine du lac", "Les coteaux", "blanc", 2023, "Alsace",
                       description="Un blanc frais et floral.",
                       photo="/static/etiquettes/les-coteaux.webp")

    cave_alice = database.consulter_cave(chemin, alice.id)
    cave_bob = database.consulter_cave(chemin, bob.id)
    rouges, degustation = cave_alice["etageres"]
    blancs = cave_bob["etageres"][0]
    vins = {vin["nom_cuvee"]: vin["id"] for vin in cave_alice["vins"]}
    rouge = vins["Cuvée du partage"]
    database.ajouter_bouteilles(chemin, alice.id, rouges["id"], rouge, 5, 1250)
    database.ajouter_bouteilles(chemin, alice.id, degustation["id"], rouge, 3, 1250)
    database.ajouter_bouteilles(chemin, bob.id, blancs["id"], vins["Les coteaux"], 2, 975)

    bouteilles = database.consulter_cave(chemin, alice.id)["bouteilles"]
    # On prépare trois dégustations pour Alice afin que sa page Historique ait déjà des exemples.
    a_archiver = [bouteille for bouteille in bouteilles if bouteille["etagere_id"] == degustation["id"]]
    notes = [(16, "Bien équilibré."), (12, "Finale courte."), (17, "Souple et fruité.")]
    for bouteille, (note, commentaire) in zip(a_archiver, notes):
        database.archiver_bouteille(chemin, alice.id, bouteille["id"], note, commentaire)


def main(port=5000):
    # Répertoire jetable pour essayer le site sans modifier la vraie cave.
    with TemporaryDirectory() as dossier:
        chemin = str(Path(dossier) / "demo.sqlite3")
        app = creer_app({"DATABASE": chemin})
        peupler_demo(chemin)
        print("Comptes de démonstration : Alice et Bob. Mot de passe :", MOT_DE_PASSE_DEMO)
        app.run(host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
