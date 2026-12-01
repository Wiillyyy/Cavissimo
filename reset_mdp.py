"""Réinitialise le mot de passe d’un compte dans la base locale de Cavissimo."""

import argparse
import getpass
import sqlite3
import sys
import warnings
from pathlib import Path

import database
from models import Utilisateur


def reinitialiser(chemin, identifiant, nouveau):
    if not chemin.is_file():
        raise ValueError(f"Base locale introuvable ({chemin}).")

    with database.connexion(chemin) as base:
        base.execute("BEGIN IMMEDIATE")
        ligne = base.execute(
            "SELECT id, identifiant, email FROM utilisateurs WHERE identifiant_cle = ?",
            (database.normaliser(identifiant),),
        ).fetchone()
        if ligne is None:
            raise ValueError("Aucun compte ne correspond à cet identifiant.")

        # On réutilise la même règle de longueur et le même hachage qu’à l’inscription.
        utilisateur = Utilisateur.creer(ligne["identifiant"], ligne["email"], nouveau)
        base.execute(
            "UPDATE utilisateurs SET mot_de_passe_hash = ? WHERE id = ?",
            (utilisateur.mot_de_passe_hash, ligne["id"]),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identifiant", help="Identifiant du compte Cavissimo")
    args = parser.parse_args()
    chemin = Path(__file__).resolve().parent / "instance" / "cavissimo.sqlite3"

    try:
        # Si le terminal ne peut pas masquer la saisie, on annule l’opération.
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            nouveau = getpass.getpass("Nouveau mot de passe (12 à 128 caractères) : ")
            confirmation = getpass.getpass("Confirme le nouveau mot de passe : ")
        if nouveau != confirmation:
            raise ValueError("Les deux mots de passe ne correspondent pas.")
        reinitialiser(chemin, args.identifiant, nouveau)
    except ValueError as erreur:
        print(erreur, file=sys.stderr)
        return 1
    except sqlite3.Error as erreur:
        print(f"SQLite a refusé la mise à jour ({erreur}).", file=sys.stderr)
        return 1
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        print("\nRéinitialisation annulée. Utilise un terminal interactif.", file=sys.stderr)
        return 1

    print("Mot de passe réinitialisé.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
