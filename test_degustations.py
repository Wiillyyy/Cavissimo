# On teste le déplacement et l'archivage des bouteilles, puis le calcul des notes du catalogue.
# On vérifie aussi la modification du profil, la recherche et le tri du stock via Flask.
"""Parcours demandés par le sujet, sur une base SQLite temporaire."""

import unittest

import database
from test_web import ScenarioWeb


class TestDegustations(ScenarioWeb):
    def setUp(self):
        super().setUp()
        self.inscrire()
        self.autre = self.app.test_client()
        self.inscrire("Camille", self.autre)
        for nom, capacite in (("Source", 10), ("Destination", 1)):
            self.envoyer("/etageres", {"nom": nom, "capacite": str(capacite)})
        self.envoyer("/etageres", {"nom": "Privée", "capacite": "5"}, self.autre)
        self.envoyer("/vins", {
            "domaine": "Domaine du Parc", "nom_cuvee": "Premier rouge",
            "type": "rouge", "millesime": "2022", "region": "Savoie",
            "description": "Vin du projet", "photo": "https://example.com/etiquette.jpg",
        })
        self.envoyer("/bouteilles", {
            "vin_id": "1", "etagere_id": "1", "quantite": "5", "prix_achat": "12.50",
        })

    def occupations(self):
        cave = database.consulter_cave(self.chemin, 1)
        return [etagere["occupation"] for etagere in cave["etageres"]]

    # On vérifie la place disponible et le propriétaire de l’étagère de destination.
    def test_deplacement_controle_destination_et_proprietaire(self):
        print("[Test] On déplace une bouteille et on essaie aussi des destinations interdites ou pleines.", flush=True)
        self.assertEqual(self.occupations(), [5, 0])
        self.assertEqual(self.envoyer("/bouteilles/1/deplacer", {"destination": "3"}).status_code, 404)
        self.assertEqual(self.envoyer("/bouteilles/1/deplacer", {"destination": "3"}, self.autre).status_code, 404)
        self.assertEqual(self.envoyer("/bouteilles/1/deplacer", {"destination": "2"}).status_code, 200)
        self.assertEqual(self.occupations(), [4, 1])
        self.assertEqual(self.envoyer("/bouteilles/2/deplacer", {"destination": "2"}).status_code, 400)
        self.assertEqual(self.occupations(), [4, 1])
        stock = self.client.get("/?etagere=2").get_data(as_text=True)
        self.assertIn("#1</td>", stock)
        self.assertNotIn("#2</td>", stock)

    # On contrôle le stock et l’historique pour vérifier que l’archivage a bien deux effets.
    def test_archivage_libere_une_place_et_reste_prive(self):
        print("[Test] On archive une bouteille et on vérifie la place libérée et la confidentialité de l'historique.", flush=True)
        url = "/bouteilles/1/archiver"
        self.assertEqual(self.envoyer(url, {"note": "21"}).status_code, 400)
        self.assertEqual(self.envoyer(url, {"note": "16"}, self.autre).status_code, 404)
        self.assertEqual(self.occupations(), [5, 0])
        self.assertEqual(self.envoyer(url, {"note": "16", "commentaire": "Souple"}).status_code, 200)
        self.assertEqual(self.occupations(), [4, 0])
        self.assertIn("Bouteille #1", self.client.get("/historique").get_data(as_text=True))
        self.assertIn("Votre historique est vide", self.autre.get("/historique").get_data(as_text=True))
        self.assertEqual(self.envoyer(url, {"note": "10"}).status_code, 404)
        self.assertEqual(self.envoyer("/bouteilles/1/retirer", {"confirmation": "oui"}).status_code, 404)
        self.assertEqual(len(database.consulter_historique(self.chemin, 1, None)), 1)

    # Les dégustations d’un même compte comptent chacune dans la moyenne.
    def test_moyenne_et_modification_de_l_evaluation(self):
        print("[Test] On enregistre trois notes, puis on en change une pour vérifier que la moyenne suit.", flush=True)
        self.assertIn("Non évalué", self.client.get("/vins/1").get_data(as_text=True))
        for bouteille_id, note in ((1, 16), (2, 12), (3, 17)):
            self.assertEqual(
                self.envoyer(f"/bouteilles/{bouteille_id}/archiver", {"note": str(note)}).status_code, 200
            )
        for client in (self.client, self.autre):
            fiche = client.get("/vins/1").get_data(as_text=True)
            self.assertIn('class="wine-score-value">15/20<', fiche)
            self.assertIn("Vin du projet", fiche)
            self.assertIn("https://example.com/etiquette.jpg", fiche)
        self.assertEqual(self.envoyer("/historique/1/evaluation", {"note": "19"}, self.autre).status_code, 404)
        self.assertEqual(self.envoyer("/historique/1/evaluation", {"note": "19"}).status_code, 200)
        self.assertIn('class="wine-score-value">16/20<', self.autre.get("/vins/1").get_data(as_text=True))
        historique = database.consulter_historique(self.chemin, 1, "asc")
        self.assertEqual([evaluation["note"] for evaluation in historique], [12, 17, 19])

    def test_profil_recherche_et_tri_du_stock(self):
        print("[Test] On modifie le profil, puis on vérifie la recherche et le tri du stock par prix.", flush=True)
        self.assertEqual(self.envoyer("/profil", {"identifiant": "Camille", "email": "w@example.fr"}).status_code, 400)
        self.assertEqual(self.envoyer("/profil", {"identifiant": "Will", "email": "w@example.fr"}).status_code, 200)
        self.assertIsNotNone(database.authentifier(self.chemin, "Will", "une phrase de test 123"))
        self.envoyer("/bouteilles/2/prix", {"prix_achat": "1.30"})
        croissant = self.client.get("/?recherche=PARC&type=rouge&tri=prix_centimes").get_data(as_text=True)
        decroissant = self.client.get("/?tri=prix_centimes&ordre=desc").get_data(as_text=True)
        self.assertLess(croissant.index("#2</td>"), croissant.index("#1</td>"))
        self.assertLess(decroissant.index("#1</td>"), decroissant.index("#2</td>"))
        self.assertIn("Aucun vin ne correspond", self.client.get("/?type=blanc").get_data(as_text=True))
