# Cavissimo

Application web de gestion d’une cave à vin, réalisée dans le cadre du module ETRS711 de Master Informatique. Le projet utilise Python, Flask et SQLite et s’exécute localement.

Chaque utilisateur possède une cave privée. Les références du catalogue de vins sont partagées entre les comptes connectés.

[Dépôt GitHub](https://github.com/Wiillyyy/Cavissimo)

## Démarrage rapide sous Windows

Il faut **Python 3.10 ou supérieur** et un navigateur. Si tu utilises le ZIP, extrais-le dans `C:\Projet`. Si tu utilises Git, ouvre le dossier de ton checkout. Dans les deux cas, place-toi dans le dossier qui contient `app.py`, `demo.py` et `requirements.txt`.

### 1. Ouvrir PowerShell et vérifier Python

Pour le ZIP extrait dans `C:\Projet`, tape les commandes suivantes. Adapte le chemin si ton dossier se trouve ailleurs.

```powershell
Set-Location C:\Projet\Cavissimo-test
python --version
```

Si `python` n’est pas reconnu, essaie `py -3 --version`. Si cette commande fonctionne, utilise `py -3` à la place de `python` à l’étape suivante.

### 2. Installer les dépendances

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Le premier appel crée l’environnement Python du projet. Le second installe Flask dedans. Par la suite, tu peux utiliser directement le Python de `.venv` dans les commandes.

### 3. Lancer la démo ou ouvrir une cave vide

Lance la **démo avec des données déjà en place**.

```powershell
.\.venv\Scripts\python.exe demo.py
```

Ouvre [http://127.0.0.1:5000](http://127.0.0.1:5000). Connecte-toi avec **Alice** ou **Bob** et le mot de passe affiché dans le terminal. Laisse PowerShell ouvert pendant la visite. Pour arrêter le serveur, appuie sur **Ctrl+C** dans PowerShell.

Pour utiliser **ta propre cave**, arrête la démo, puis lance le serveur normal.

```powershell
.\.venv\Scripts\python.exe app.py
```

Ouvre la même adresse et clique sur **Créer un compte**. Crée ensuite une étagère, ajoute un vin au catalogue et range un exemplaire depuis **Mes bouteilles**. Les tables SQLite sont créées automatiquement au premier lancement. En mode normal, les données sont enregistrées dans `instance/cavissimo.sqlite3`.

### Dépannage rapide

| Message ou symptôme | Action |
| --- | --- |
| `No module named 'flask'` | Relancer `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` dans le dossier du projet. |
| `No Python at …` | L’ancien `.venv` pointe vers une installation Python déplacée. Dans un nouveau PowerShell, exécuter `Rename-Item .venv .venv-ancien`, puis reprendre à l’étape 2. |
| Le port 5000 est déjà utilisé | Arrêter le serveur déjà ouvert avec **Ctrl+C**, puis relancer la commande souhaitée. |
| Les anciens styles s’affichent après une mise à jour | Actualiser la page avec **Ctrl+F5**. Après une modification Python, relancer le serveur. |

### Équivalent sous Linux ou macOS

Exécute les commandes suivantes depuis le dossier du projet.

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python demo.py
```

Pour ouvrir ta propre cave, lancer `.venv/bin/python app.py` après avoir arrêté la démo.

## Données de démonstration

La démo utilise une base temporaire recréée à chaque lancement. Alice possède deux étagères, cinq bouteilles actives de la **Cuvée du partage** et trois dégustations. Bob possède sa propre cave. Les deux comptes partagent le même catalogue et les deux étiquettes de démo s’affichent hors ligne.

Les commandes de lancement et de connexion figurent dans le [démarrage rapide](#démarrage-rapide-sous-windows).

## Cahier des charges et preuves

Les références ci-dessous reprennent les sections et les règles **R1 à R12** du sujet ETRS711 « MaCave ». Une coche indique que la fonctionnalité est présente dans cette version. La dernière colonne donne un test, un fichier ou une manipulation pour la vérifier.

| Consigne | État | Preuve dans Cavissimo |
| --- | :---: | --- |
| §2 · Proposer une interface locale lisible et utilisable | ✅ | Vérifier la navigation, les libellés des champs et le message de refus en suivant la [démo avec les comptes Alice et Bob](#données-de-démonstration). [Templates](templates/). |
| §3.1 · Compte unique, connexion, déconnexion, profil et mot de passe haché | ✅ | Créer un compte, puis cliquer sur son nom pour modifier l’identifiant ou l’email. Le hachage, l’unicité et le profil sont vérifiés par des tests. [Comptes](test_comptes.py#L12) · [Session](test_comptes.py#L37) · [Profil](test_degustations.py#L73). |
| §3.1 et §3.3 · **R1** · Protéger la cave, les prix et l’historique. Partager le catalogue et les avis entre les membres. | ✅ | Les [tests d’isolation](test_comptes.py#L89) utilisent deux comptes. Les [tests de dégustation](test_degustations.py#L43) vérifient aussi la séparation de l’historique, la visibilité des avis et le droit de les modifier. |
| §3.2 · Créer, modifier, consulter et supprimer les étagères | ✅ | Essayer **Créer l’étagère**, **Modifier l’étagère** et **Voir les bouteilles**. Le [test de déplacement](test_degustations.py#L31) vérifie aussi le contenu filtré par étagère. |
| **R2** · Nom d’étagère unique dans une cave | ✅ | [Test du refus d’un doublon au renommage](test_web.py#L251). |
| **R3** et **R4** · Respecter la capacité, y compris lorsqu’elle est réduite | ✅ | [Test d’ajout en lot refusé et de persistance](test_web.py#L109) et [test de réduction de capacité](test_web.py#L71). La démo permet de reproduire le refus de six bouteilles alors que cinq places sont libres. |
| **R5** · Protéger les étagères non vides | ✅ | [Test de suppression refusée sans perte de bouteilles](test_web.py#L145). |
| §4.1 · Distinguer le vin et ses exemplaires, éviter les doublons et afficher la fiche | ✅ | Le [test des doublons](test_web.py#L170) couvre la casse et les espaces. Le [modèle relationnel](#modèle-relationnel) explique le lien entre les tables. La fiche affiche notamment la description, l’étiquette et la note quand elles sont renseignées. |
| §4.2 · Ajouter des exemplaires et modifier le prix d’un exemplaire | ✅ | [Test d’ajout en lot](test_web.py#L109) et [test de modification du prix et du total du stock](test_web.py#L277). |
| **R6** · Retirer un exemplaire parmi cinq et conserver la référence | ✅ | [Test du retrait d’un exemplaire parmi cinq](test_web.py#L182). |
| **R7** · Déplacer une bouteille dans sa cave et respecter la capacité de destination | ✅ | [Test du déplacement](test_degustations.py#L31). Il couvre un déplacement réussi, une destination pleine et une destination appartenant à un autre compte. |
| **R8** · Archiver un exemplaire, libérer sa place et empêcher un second retrait ou archivage | ✅ | [Test d’archivage](test_degustations.py#L43). Il vérifie la place libérée, l’historique privé et le refus d’agir une seconde fois sur la même bouteille. |
| **R9** et **R10** · Calculer la moyenne à partir des dégustations enregistrées | ✅ | [Test de moyenne](test_degustations.py#L56). Il vérifie l’état « Non évalué », les trois notes d’un même dégustateur **16, 12, 17 → 15/20**, puis le recalcul après correction. |
| **R11** · Relier chaque avis à son auteur, à la bouteille archivée et au vin | ✅ | La table `evaluations` relie l’auteur et la bouteille. La bouteille donne la référence du vin. [Modèle relationnel](#modèle-relationnel) et [séquence UML](docs/uml/archivage.puml). |
| **R12** · Autoriser la modification d’un avis par son auteur | ✅ | Le [test de modification d’un avis](test_degustations.py#L56) vérifie que la modification est refusée à un autre compte et qu’une correction par l’auteur actualise la moyenne. |
| §5.1 · Consultation, recherche, filtres et tris | ✅ | Rechercher un nom ou un domaine, filtrer par type et trier dans les deux sens par domaine, nom, type, millésime, région, prix ou note communautaire. Trier les dégustations par note depuis **Historique**. [Code des tris](app.py#L40) et [test de recherche et de tri](test_degustations.py#L73). |
| §5.2 · Afficher les cinq indicateurs et gérer une cave sans étagère | ✅ | Afficher l’accueil d’un nouveau compte, puis créer une étagère et remplir le stock. [Test de l’état vide](test_web.py#L64) et [calcul des indicateurs](database.py#L441). |
| §6.1 et §6.2 · Application locale, base relationnelle, classes et responsabilités explicites | ✅ | [Choix de conception](#choix-de-conception) et [organisation du code](#organisation-du-code). |
| §6.3 · Fournir les diagrammes UML | ✅ | [Les quatre diagrammes UML](#diagrammes-uml) couvrent les classes métier, les cas d’utilisation, l’activité d’archivage (diagramme facultatif) et la séquence d’archivage avec évaluation. |
| §7 · Tester les cinq règles métier demandées et vérifier les refus, les accès et la persistance | ✅ | Les cinq règles sont couvertes par les tests du dépassement de capacité, du retrait, du déplacement, de l’archivage et de la moyenne indiqués plus haut. [Lancer les tests](#lancer-les-tests). |
| §8 · Fournir le code, les dépendances, un guide, des diagrammes et un jeu de démonstration | ✅ | [requirements.txt](requirements.txt), [démarrage rapide](#démarrage-rapide-sous-windows), [diagrammes UML](#diagrammes-uml) et [jeu de démo](demo.py). |
| §8 · Mettre la version de rendu sur GitHub | ✅ | Le code final, le README, les diagrammes et les tests sont réunis sur la [branche main](https://github.com/Wiillyyy/Cavissimo/tree/main). |

## Aperçu

![Vue de la cave avec une étagère installée et quatre emplacements libres](docs/images/cave-demo.png)

La capture illustre la représentation des étagères.
## Fonctionnalités disponibles

- Inscription, connexion et déconnexion avec création automatique d’une cave par compte.
- Stock, étagères et prix d’achat privés ; catalogue de vins commun aux utilisateurs connectés.
- Création de cinq étagères au maximum par cave, avec un nom unique dans cette cave.
- Modification du nom et de la capacité depuis le site : nom unique dans la cave et capacité au moins égale au stock présent.
- Suppression des étagères vides après confirmation, avec remise à disposition de leur emplacement.
- Création de références de vin et réutilisation des références existantes.
- Ajout d’un ou plusieurs exemplaires avec leur prix unitaire et leur date d’entrée.
- Contrôle de capacité : un lot est entièrement ajouté ou entièrement refusé.
- Consultation de chaque bouteille physique, des étagères et du catalogue.
- Retrait définitif d’un exemplaire après confirmation, avec libération de sa place et conservation du vin au catalogue.
- Modification du prix d’achat de chaque bouteille, avec actualisation de la valeur du stock.
- Tableau de bord : bouteilles en stock, références distinctes en stock, nombre d’étagères, occupation globale et valeur du stock.
- Conservation des données dans une base SQLite locale.

Le profil peut être modifié depuis le nom du compte dans la barre de navigation. Le catalogue permet de rechercher un nom ou un domaine, de filtrer par type, d’ouvrir les fiches et de trier les résultats. Chaque fiche peut contenir une description et une adresse HTTPS d’image.

Dans le stock, le bouton « Actions » de chaque exemplaire permet de l’archiver après dégustation, de le déplacer, de modifier son prix ou de le retirer. L’archivage libère une place et conserve la bouteille dans l’historique privé. La note sur 20 et le commentaire éventuel deviennent visibles dans la fiche du vin pour les comptes connectés.

## Données et passage depuis la première version

La base et ses tables sont créées automatiquement dans `instance/cavissimo.sqlite3`. Le dossier `instance/` est ignoré par Git. Les données sont conservées après l’arrêt du serveur.

Pour passer depuis la version sans comptes, arrêter l’ancien serveur avant de lancer la nouvelle version. L’application crée une sauvegarde `instance/cavissimo-avant-comptes-<date-et-heure>.sqlite3`, puis migre les tables dans une transaction en conservant les identifiants, les bouteilles et les prix.

**Le premier compte créé récupère les anciennes étagères et leurs bouteilles.** Les comptes suivants démarrent avec une cave vide et partagent le catalogue existant. Cette attribution concerne uniquement les données de l’ancienne version.

Par défaut, la clé de session est générée au lancement : après un redémarrage du serveur, il faut se reconnecter et recharger les formulaires. Une clé stable peut être définie avec la variable d’environnement `CAVISSIMO_SECRET_KEY`. Elle ne doit pas être ajoutée au dépôt. La session est renouvelable avec une durée configurée de huit heures.

## Choix de conception

| Choix | Pourquoi je l’ai fait |
| --- | --- |
| **Python et Flask** | Pour garder des routes courtes et explicites. Je peux retrouver dans `app.py` quel formulaire appelle quelle fonction, ce qui facilite le suivi du code pendant la démo. |
| **SQLite avec des requêtes SQL explicites** | SQLite fonctionne avec un fichier local et se lance sur un poste de TP sans service de base de données séparé. Les requêtes montrent directement comment les tables sont reliées et où les contraintes s’appliquent. |
| **Templates Jinja + HTML/CSS** | Flask peut afficher directement les données dans les pages. Un peu de JavaScript suffit pour les boutons de capacité et les animations, et l’interface reste simple à lancer. |
| **Classes métier et persistance séparées du web** | Les classes de `models.py` valident les objets et les règles comme la capacité d’une étagère. `database.py` applique ces règles lors des opérations SQLite. Les règles peuvent ainsi être testées sans ouvrir le site. |
| **Une référence de vin et plusieurs exemplaires** | Le domaine, la cuvée, le type, le millésime et la région sont communs aux exemplaires. En gardant une ligne par bouteille, je peux déplacer, retirer ou archiver précisément celle que j’ai choisie et conserver un prix d’achat propre à chacune. |
| **Transactions pour les opérations sensibles** | Si deux ajouts arrivent au même moment, la vérification des places et l’écriture doivent rester ensemble. À l’archivage, SQLite doit à la fois libérer la place et enregistrer l’avis. En cas d’échec, les changements de l’opération sont annulés. |
| **Clé de référence normalisée** | Je ramène les textes à une casse commune et je retire les espaces répétés avant de construire la clé. SQLite peut ainsi reconnaître le même vin même si la saisie diffère légèrement. |
| **Prix en centimes et notes entières sur 20** | Les centimes permettent d’additionner les prix exactement dans le tableau de bord. Pour la dégustation, j’ai choisi une note entière entre 0 et 20, qui est facile à saisir et à contrôler. La moyenne peut avoir des décimales. |
| **Historique privé et avis partagés** | Une fiche du catalogue partagé affiche l’auteur, la note et le commentaire. Le stock, l’emplacement et le prix restent liés à la cave du propriétaire. Le même vin peut recevoir plusieurs avis du même membre si plusieurs bouteilles sont dégustées. |
| **`unittest` et bases temporaires** | Je peux rejouer les scénarios avec plusieurs utilisateurs et des saisies refusées sur une base neuve à chaque test. Le même projet contient une démo prête à lancer pour l’évaluation. |

## Choix d’interface

La direction visuelle repose sur un fond sombre, des accents dorés et bordeaux et une représentation des étagères en bois.

- La cave affiche cinq emplacements en perspective répartis sur plusieurs lignes si l’écran est étroit. Les étagères créées apparaissent en bois ; les emplacements libres restent gris et mènent au formulaire de création.
- Le dessin affiche autant de silhouettes que la capacité, jusqu’à dix au maximum. Pour une capacité de 1 à 5, une seule rangée est centrée ; de 6 à 10, deux rangées sont utilisées et la seconde est centrée. Les bouteilles présentes sont colorées et les places libres restent en contour. Les compteurs et les jauges utilisent toujours le stock réel, y compris au-delà de dix bouteilles. Les noms occupent une zone de deux lignes pour aligner les indicateurs ; les noms plus longs sont tronqués visuellement et restent disponibles en entier au survol.
- La capacité est préremplie à 10. Les boutons **−** et **+** permettent de l’ajuster, et le champ reste saisissable au clavier. Le dessin est un aperçu et ne fixe pas la capacité réelle de stockage.
- La limite de cinq étagères est un choix du projet. La règle se trouve dans `Cave.MAX_ETAGERES` et est vérifiée côté serveur dans une transaction. D’éventuelles anciennes étagères au-delà de cette limite sont conservées et restent visibles.
- Les étagères actives se tournent de face au survol de la souris ou au focus clavier. Le lien « Voir les bouteilles » ouvre le stock de l’étagère.
- Sur mobile, les étagères passent sur plusieurs lignes. Le tableau des bouteilles peut défiler horizontalement.
- Le verre animé apparaît uniquement lors d’une actualisation de page, pendant 1,4 seconde avant son fondu. Les navigations et les connexions/déconnexions ne déclenchent pas l’animation. Elle est désactivée si le navigateur demande une réduction des animations.
- Un favicon en forme de verre à vin, un curseur doré et bordeaux sur ordinateur et une icône GitHub complètent l’interface. Les champs gardent le curseur texte.

Le relief utilise du HTML/CSS et les bouteilles sont des SVG intégrés au template. Aucun moteur 3D ni bibliothèque JavaScript supplémentaire n’est nécessaire.

## Organisation du code

```text
Cavissimo/
├── app.py                  # Routes Flask, sessions et validation des formulaires
├── models.py               # Classes et règles métier
├── database.py             # Requêtes, transactions et migration SQLite
├── requirements.txt
├── demo.py                 # Démo web avec deux comptes et une base temporaire
├── test_models.py
├── test_web.py
├── test_comptes.py
├── test_degustations.py
├── templates/
│   ├── base.html           # Structure commune, navigation et pied de page
│   ├── connexion.html
│   ├── inscription.html
│   ├── index.html          # Cave, catalogue et formulaires
│   ├── historique.html
│   ├── profil.html
│   └── vin.html
├── static/
│   ├── css/
│   │   ├── style.css       # Style général
│   │   ├── cave.css        # Étagères en perspective et bouteilles
│   │   └── cursor.css
│   ├── cursors/
│   │   ├── cavissimo.svg
│   │   └── cavissimo-action.svg
│   ├── etiquettes/         # Images des deux vins de démo
│   │   ├── cuvee-du-partage.webp
│   │   └── les-coteaux.webp
│   ├── js/main.js          # Chargement, navigation et boutons de capacité
│   └── favicon.svg
├── docs/
│   ├── images/cave-demo.png
│   └── uml/
│       ├── archivage.puml          # Séquence d’archivage avec évaluation
│       ├── cas_utilisation.puml
│       ├── connexion.puml          # Séquence de connexion
│       ├── diagramme_classes.puml
│       ├── diagramme_classes.drawio
│       └── diagramme_classes.png
├── .gitignore
└── README.md
```

Le diagramme d’activité figure directement dans la section [Diagrammes UML](#diagrammes-uml) du README. Au premier lancement en mode normal, l’application crée le dossier `instance/` pour la base SQLite locale et ses éventuelles sauvegardes. Git ignore ce dossier.

### Le trajet d’un formulaire

1. Le navigateur envoie les champs à une route de `app.py` avec une requête POST.
2. Flask identifie l’utilisateur connecté, contrôle le jeton du formulaire et convertit les valeurs.
3. Une fonction de `database.py` charge les données et applique les règles des classes métier.
4. SQLite valide la transaction, puis Flask redirige vers la page actualisée. Une erreur de saisie ou de règle métier est affichée à l’utilisateur.

Par exemple, `POST /bouteilles` appelle `database.ajouter_bouteilles()`. La fonction vérifie le propriétaire de l’étagère, reconstitue son stock et appelle `Etagere.peut_accueillir()`. Elle insère ensuite une ligne par bouteille. `BEGIN IMMEDIATE` couvre la vérification et les insertions pour éviter que deux ajouts simultanés utilisent les mêmes places.

### Responsabilités des classes actuelles

| Classe | Responsabilité actuelle |
| --- | --- |
| `Utilisateur` | Valider les informations du compte, créer et vérifier le hash du mot de passe. |
| `Cave` | Vérifier le propriétaire et le plafond de cinq étagères. |
| `Etagere` | Compter les bouteilles, vérifier les ajouts et refuser une capacité inférieure à l’occupation. |
| `Vin` | Décrire une référence du catalogue et valider ses informations. |
| `Bouteille` | Représenter un exemplaire avec son vin, son prix, sa date, son statut et son emplacement en mémoire. |
| `Evaluation` | Contrôler la note sur 20 et la longueur du commentaire. |

Le lien « Modifier l’étagère » ouvre le formulaire de nom et de capacité. `POST /etageres/<id>/modifier` vérifie le propriétaire, appelle `Etagere.renommer()` et `Etagere.changer_capacite()`, puis enregistre les deux valeurs ensemble. Un nom vide, de plus de 100 caractères ou déjà utilisé dans cette cave est refusé. La route de modification de capacité seule reste disponible. Un ajout de bouteilles et une modification de capacité ne peuvent pas se chevaucher pendant la vérification du stock grâce à la transaction. Le lien « Supprimer l’étagère » demande une confirmation avant le POST. La route `POST /etageres/<id>/supprimer` contrôle le propriétaire et utilise `Etagere.verifier_suppression()`. Une étagère non vide est refusée ; la transaction couvre le contrôle et la suppression. Dans « Mes bouteilles », **Actions → Retirer** ouvre une confirmation. `POST /bouteilles/<id>/retirer` contrôle la session, le jeton et la confirmation ; `database.retirer_bouteille()` vérifie le propriétaire puis supprime une seule ligne de stock dans une transaction. La référence de vin reste au catalogue. Après le retrait du dernier exemplaire, l’étagère peut être supprimée.

**Actions → Modifier le prix** utilise `POST /bouteilles/<id>/prix`. Le prix est validé avec `Decimal`, converti en centimes entiers puis vérifié par `Bouteille.modifier_prix()`. Une mise à jour ne modifie ni les autres exemplaires, ni la référence du vin, ni la date d’ajout.

Les opérations persistantes sont coordonnées par `database.py`, sans dépendance aux requêtes HTTP.

## Modèle relationnel

| Table | Données et relations |
| --- | --- |
| `utilisateurs` | Identifiant unique normalisé, email et hash du mot de passe. |
| `caves` | Une cave par utilisateur, grâce à une clé étrangère unique. |
| `etageres` | Cave propriétaire, nom unique dans cette cave et capacité maximale. |
| `vins` | Domaine, cuvée, type, millésime, région, description, étiquette et identité unique. |
| `bouteilles` | Une ligne par exemplaire avec un vin, un prix et une date d’ajout. Une bouteille active est rattachée à une étagère. Après archivage, le lien vers l’étagère est vide. |
| `evaluations` | Une ligne par bouteille archivée, avec l’auteur, la date de sortie, la note et le commentaire. Le vin est obtenu par le lien avec la bouteille. |

Un vin est une référence ; une bouteille est un exemplaire physique. Cinq bouteilles identiques correspondent à cinq lignes de `bouteilles` liées à une seule ligne de `vins`.

L’identité d’un vin repose sur le domaine, la cuvée, le type, le millésime et la région. Les textes utilisés dans les clés sont normalisés avec `split()` et `casefold()` pour ignorer la casse et les espaces répétés. Les prix sont stockés en centimes entiers ; le total est affiché en euros. L’occupation est calculée à partir des bouteilles présentes.

Le déplacement vérifie le propriétaire de la bouteille et de l’étagère de destination ainsi que la capacité disponible, puis change l’étagère dans la même transaction. L’archivage enlève le lien vers l’étagère et insère l’évaluation dans une seule transaction. La contrainte d’unicité de la table des évaluations impose une seule évaluation par exemplaire. Au premier lancement avec une base précédente, SQLite adapte le schéma en conservant les identifiants et le stock.

La moyenne communautaire utilise les notes enregistrées pour le vin. Les notes 16, 12 et 17 donnent 15/20. L’absence de note apparaît comme « Non évalué » et les vins concernés sont placés à la fin du tri dans les deux sens. Le tri par prix porte sur chaque exemplaire du stock. Le tri de l’historique par note ne rencontre pas de valeur absente, car la note est obligatoire à l’archivage.

## Connexion et contrôles d’accès

- Les mots de passe sont hachés avec scrypt via Werkzeug, avec un sel aléatoire. Ils ne sont jamais enregistrés en clair.
- Les requêtes SQL utilisent des paramètres `?`. Les saisies ne sont pas concaténées dans les requêtes.
- L’échec de connexion affiche toujours « Identifiant ou mot de passe incorrect ». Un hash factice est aussi vérifié pour un identifiant inconnu.
- La session est vidée et son jeton anti-CSRF est renouvelé à la connexion. Le cookie Flask est signé ; aucun mot de passe ni hash n’y est stocké.
- Flask recharge le compte dans `g.utilisateur` avant chaque page privée. Le propriétaire utilisé dans les requêtes vient de la session.
- Un ajout dans une étagère inexistante ou appartenant à un autre utilisateur retourne la même réponse 404.
- Les formulaires, y compris la déconnexion, sont protégés par un jeton anti-CSRF. Jinja2 échappe les textes affichés.
- Les cookies sont `HttpOnly` et `SameSite=Lax` ; les pages privées utilisent `Cache-Control: no-store`.

Cette version est prévue pour le serveur local HTTP. La récupération du mot de passe, la confirmation de l’email et la limitation des essais de connexion restent à développer.

## Diagrammes UML

### 1. Diagramme de classes métier

Un vin est une référence du catalogue. Plusieurs bouteilles peuvent référencer le même vin. Une bouteille archivée quitte son étagère et possède une évaluation.

```mermaid
classDiagram
    direction TB

    class Utilisateur {
        +int id
        +str identifiant
        +str email
        +verifier_mot_de_passe(mot_de_passe) bool
    }

    class Cave {
        +int id
        +int utilisateur_id
        +verifier_ajout_etagere(nombre_actuel)
    }

    class Etagere {
        +str nom
        +int capacite_max
        +occupation() int
        +ajouter_bouteille(bouteille)
        +changer_capacite(nouvelle)
    }

    class Bouteille {
        +Vin vin
        +float prix_achat
        +date date_ajout
        +str statut
        +modifier_prix(prix_achat)
    }

    class Vin {
        +str domaine
        +str nom_cuvee
        +str type
        +int millesime
        +str region
    }

    class Evaluation {
        +int note
        +str commentaire
    }

    Utilisateur "1" *-- "1" Cave : possède
    Cave "1" *-- "0..5" Etagere : contient
    Etagere "0..1" -- "0..*" Bouteille : stocke
    Bouteille "0..*" --> "1" Vin : référence
    Bouteille "1" -- "0..1" Evaluation : dégustation
    Utilisateur "1" -- "0..*" Evaluation : rédige
```

### 2. Diagramme de cas d’utilisation

```mermaid
flowchart LR
    Visiteur["« acteur »<br/>Visiteur"]
    Membre["« acteur »<br/>Membre connecté"]

    subgraph Cavissimo["Cavissimo"]
        Inscription(["Créer un compte"])
        Connexion(["Se connecter"])
        Profil(["Gérer son profil et se déconnecter"])
        Etageres(["Gérer ses étagères"])
        Catalogue(["Consulter et enrichir le catalogue"])
        Stock(["Consulter et gérer ses bouteilles"])
        Archivage(["Archiver une bouteille et la noter"])
        Historique(["Consulter son historique et modifier ses évaluations"])
        Avis(["Consulter les avis communautaires"])
    end

    Visiteur --- Inscription
    Visiteur --- Connexion
    Membre --- Profil
    Membre --- Etageres
    Membre --- Catalogue
    Membre --- Stock
    Membre --- Archivage
    Membre --- Historique
    Membre --- Avis
```

### 3. Diagramme d’activité (facultatif) pour l’archivage d’une bouteille

```mermaid
flowchart TD
    Debut((Début)) --> Choisir("Choisir une bouteille dans Mes bouteilles")
    Choisir --> Saisir("Saisir une note sur 20 et, si souhaité, un commentaire")
    Saisir --> Valider{"Note et commentaire valides ?"}
    Valider -->|Non| Corriger("Afficher le message d’erreur")
    Corriger --> Saisir
    Valider -->|Oui| Acces{"Bouteille active et dans la cave du membre ?"}
    Acces -->|Non| Refuser("Refuser l’archivage")
    Acces -->|Oui| Enregistrer("Retirer la bouteille de son étagère<br/>et enregistrer l’évaluation dans une transaction")
    Enregistrer --> Historique("Rediriger vers Mon historique")
    Historique --> Fin(((Fin)))
    Refuser --> Fin
```

### 4. Diagramme de séquence pour l’archivage et l’évaluation

```mermaid
sequenceDiagram
    actor Membre
    participant Flask as app.py
    participant Service as database.py
    participant Modele as Evaluation
    participant DB as SQLite

    Membre->>Flask: POST /bouteilles/{id}/archiver avec la note et le commentaire
    Flask->>Flask: Contrôler la session et le jeton, puis lire la note
    alt Session absente
        Flask-->>Membre: Redirection vers la connexion
    else Jeton invalide ou note illisible
        Flask-->>Membre: HTTP 400
    else Formulaire transmis
        Flask->>Service: archiver_bouteille(compte, bouteille, note, commentaire)
        Service->>Modele: Créer et valider l’évaluation
        alt Note ou commentaire invalide
            Modele-->>Service: ValueError
            Service-->>Flask: ValueError
            Flask-->>Membre: HTTP 400 et message d’erreur
        else Évaluation valide
            Modele-->>Service: Évaluation validée
            Service->>DB: BEGIN IMMEDIATE
            Service->>DB: Chercher la bouteille active du membre
            alt Bouteille accessible
                DB-->>Service: Bouteille trouvée
                Service->>DB: UPDATE bouteilles, vider etagere_id
                Service->>DB: INSERT de l’évaluation
                Service->>DB: COMMIT
                Service-->>Flask: Archivage enregistré
                Flask-->>Membre: Redirection vers l’historique
            else Bouteille inaccessible
                DB-->>Service: Aucune bouteille correspondante
                Service->>DB: ROLLBACK
                Service-->>Flask: PermissionError
                Flask-->>Membre: HTTP 404
            end
        end
    end
```

## Lancer les tests

Sous Windows, lance les tests depuis le dossier du projet après l’installation.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

Sous Linux ou macOS, utilise le Python de l’environnement virtuel.

```bash
.venv/bin/python -m unittest -v
```

La suite contient **39 tests**. Le terminal affiche `OK` lorsque tous réussissent. Les tests web utilisent des bases temporaires séparées de la cave personnelle. Pour lancer seulement les tests de dégustation et de déplacement sous Windows, utiliser `.\.venv\Scripts\python.exe -m unittest -v test_degustations`.

## Limites

- L’application est conçue pour le serveur Flask local.
- Les photos ajoutées depuis le formulaire utilisent une adresse HTTPS. Les deux étiquettes de démonstration sont fournies localement. Aucun fichier image n’est téléversé sur le serveur.
- La confirmation d’email, la récupération de mot de passe et la limitation des essais de connexion ne sont pas implémentées.
