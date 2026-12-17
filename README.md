<p align="center">
  <img src="docs/logo.png" alt="OctoPrint Control" width="160">
</p>

<h1 align="center">OctoPrint Control pour Home Assistant</h1>

<p align="center">
  Ton imprimante 3D pilotée entièrement depuis Home Assistant, sur le téléphone comme sur l'ordinateur :<br>
  envoi de G-code, lancement, suivi couche par couche, caméra en direct et lien de partage gratuit.
</p>

<p align="center">
  <a href="CHANGELOG.md"><img alt="Version" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FTillBart%2Fha-octoprint-control%2Fmain%2Fcustom_components%2Foctoprint_control%2Fmanifest.json&query=%24.version&label=version&style=flat-square&color=4fd1ff"></a>
  <a href="https://github.com/TillBart/ha-octoprint-control/actions/workflows/validate.yml"><img alt="Validation" src="https://img.shields.io/github/actions/workflow/status/TillBart/ha-octoprint-control/validate.yml?branch=main&label=validation&style=flat-square"></a>
  <img alt="Home Assistant 2024.7+" src="https://img.shields.io/badge/Home%20Assistant-2024.7%2B-41BDF5?style=flat-square&logo=homeassistant&logoColor=white">
  <img alt="Licence MIT" src="https://img.shields.io/badge/licence-MIT-green?style=flat-square">
</p>

<p align="center">
  <a href="https://ko-fi.com/tillbart"><img alt="Offrez-moi un café" src="https://img.shields.io/badge/☕_Offrez--moi_un_café-FF5E5B?style=for-the-badge&logo=kofi&logoColor=white"></a>
</p>

<p align="center">
  <img src="docs/carte-impression.png" alt="Onglet Impression : avancement, caméra en direct et couche en cours" width="760">
</p>

---

## Pourquoi ce projet ?

Je m'appelle Jérôme. Je travaille dans la GTB et la domotique, et j'imprime en 3D à la maison avec une imprimante pilotée par OctoPrint sur un Raspberry Pi.

L'intégration OctoPrint de Home Assistant affiche les températures et l'état, mais elle ne permet ni d'envoyer un fichier, ni de choisir quoi imprimer, ni de suivre l'impression comme dans OctoPrint. Pour tout ça, il fallait ouvrir OctoPrint à part, ou payer un service d'accès à distance. Et pour montrer une impression en cours à la famille, il fallait aussi un abonnement.

J'ai donc créé cette intégration. Tout se fait depuis mon tableau de bord Home Assistant, chez moi comme à l'extérieur via Nabu Casa : j'envoie le G-code depuis mon téléphone, je lance l'impression, je suis la couche en cours, et j'envoie un lien du live à qui je veux.

Je la partage au cas où elle servirait à d'autres.

> **Projet indépendant et non officiel.** Il n'a aucun lien avec le projet OctoPrint ni avec Home Assistant. « OctoPrint » est le nom de leur logiciel. L'icône de cette intégration est une création originale.

## Ce que tu obtiens

Une carte de tableau de bord en trois onglets, chargée automatiquement par l'intégration :

| Onglet | Contenu |
|---|---|
| **Impression** | Fichier en cours, pourcentage, couche et hauteur, temps écoulé et restant, heure de fin, températures, filament. Boutons Imprimer, Pause, Reprendre et Annuler (avec confirmation). Caméra en direct. Vue de la couche en cours façon visualiseur G-code : partie déjà imprimée, position de la buse, navigation dans toutes les couches. |
| **Fichiers** | Liste des G-code d'OctoPrint avec miniature, dossier, taille, durée, filament et résultat des impressions précédentes. Recherche, tri, aperçu des couches avant d'imprimer, suppression. Envoi d'un nouveau fichier. |
| **Contrôle** | Connexion, déplacements X/Y/Z, retour à l'origine, extrusion et rétraction, consignes de température et préchauffes, ventilateur, vitesse et débit, terminal G-code. |

<p align="center">
  <img src="docs/carte-fichiers-mobile.png" alt="Onglet Fichiers sur téléphone" width="260">
  &nbsp;&nbsp;
  <img src="docs/carte-controle-mobile.png" alt="Onglet Contrôle sur téléphone" width="260">
</p>

Les captures ont été faites avec des données de démonstration : l'image de la caméra est un rendu 3D.

## Les possibilités

- **Envoyer un G-code depuis le téléphone** : le bouton « Choisir et envoyer un fichier » ouvre une petite page d'envoi dans le navigateur, avec barre de progression, et un bouton « Retour à Home Assistant » te ramène dans l'appli. Le lien d'envoi est personnel et valable 30 minutes. Sur ordinateur, tu peux aussi glisser le fichier dans la carte.
- **Partager le live gratuitement** : un lien temporaire ouvre une page « Imprimante 3D en direct » avec la caméra, l'avancement, le temps restant et les températures. La personne qui le reçoit ne voit que cette page : ni Home Assistant, ni les commandes de l'imprimante. Le lien expire tout seul (4 h par défaut, jusqu'à 48 h) et tu peux tous les couper d'un coup.
- **Suivre l'impression couche par couche** sans aucun plugin OctoPrint. Si le plugin *DisplayLayerProgress* est installé, ses numéros de couche sont utilisés en priorité.
- **Fonctionner partout** : en local comme via Nabu Casa, sans ouvrir de port sur ta box. La clé API d'OctoPrint reste sur le serveur Home Assistant.
- **Tes propres automatisations** grâce aux services : lancer une impression, envoyer un fichier, envoyer du G-code, créer ou couper un lien de partage.

<p align="center">
  <img src="docs/page-live.png" alt="Page en direct partagée par lien" width="260">
  &nbsp;&nbsp;
  <img src="docs/page-envoi.png" alt="Page d'envoi de G-code sur téléphone" width="260">
</p>

## Installation

Il te faut l'intégration **OctoPrint** officielle de Home Assistant déjà configurée : OctoPrint Control reprend son adresse et sa clé API, tu n'as rien à ressaisir.

1. Dans **Paramètres → Marketplace** (HACS sur les versions de Home Assistant antérieures à 2026.11), clique sur les trois points en haut à droite, puis **Dépôts personnalisés**.
2. Colle l'adresse de ce dépôt, choisis le type **Intégration**, puis **Ajouter**.
3. Cherche **OctoPrint Control**, clique sur **Télécharger**, puis redémarre Home Assistant.
4. Va dans **Paramètres → Appareils et services → Ajouter une intégration → OctoPrint Control** et choisis ton OctoPrint.
5. Ajoute la carte dans un tableau de bord (carte manuelle) :

```yaml
type: custom:octoprint-control-card
title: Imprimante 3D
```

La carte est chargée par l'intégration : rien à ajouter dans les ressources. Après une mise à jour, recharge la page (Ctrl+F5 sur ordinateur, ou **Paramètres → Application compagnon → Débogage → Réinitialiser le cache du frontend** dans l'appli).

L'icône de l'intégration dans Home Assistant demande la version 2026.3 ou plus récente.

### Options de la carte

| Option | Par défaut | Rôle |
|---|---|---|
| `title` | `OctoPrint` | Titre de la carte. |
| `camera` | `camera.octoprint_camera` s'il existe | Caméra affichée. `false` pour la masquer. |
| `camera_mode` | `stream` | `snapshot` pour une image rafraîchie toutes les 2 s au lieu du flux (utile en 4G). |
| `default_tab` | `print` | Onglet ouvert au départ : `print`, `files` ou `control`. |
| `poll_interval` | `2` | Fréquence de mise à jour, en secondes. |
| `presets` | PLA 200/60, PETG 235/80 | Boutons de préchauffe : `- { name: PLA, tool: 200, bed: 60 }`. |
| `extra_tabs` | — | Onglets supplémentaires avec tes propres cartes Home Assistant (`name`, `icon`, `cards`). |
| `print_cards` | — | Cartes Home Assistant ajoutées sous l'onglet Impression (éclairage du caisson, prise, etc.). |

## Exemple : partager le live d'un bouton

Ce script crée un lien valable 4 heures et te l'envoie en notification sur ton téléphone, prêt à être partagé. Remplace `TON_TELEPHONE` par le nom de ton application mobile (cherche `mobile_app` dans **Outils de développement → Actions**).

```yaml
alias: Partager le live de l'imprimante
sequence:
  - action: octoprint_control.create_live_link
    data:
      camera: camera.octoprint_camera
      hours: 4
    response_variable: lien
  - action: notify.mobile_app_TON_TELEPHONE
    data:
      title: Live de l'imprimante 3D
      message: "Lien valable 4 h : {{ lien.url }}"
      data:
        url: "{{ lien.url }}"
        clickAction: "{{ lien.url }}"
mode: single
```

Le lien passe par l'adresse externe de Home Assistant : il faut l'accès à distance Nabu Casa, ou une URL externe renseignée dans **Paramètres → Système → Réseau**.

## Services

| Service | Rôle |
|---|---|
| `octoprint_control.print_file` | Sélectionne un fichier présent sur OctoPrint et lance l'impression (`path`, `start`). |
| `octoprint_control.upload_file` | Envoie à OctoPrint un fichier présent sur le serveur Home Assistant, par exemple dans `/media` (`source`, `folder`, `select`, `start`). |
| `octoprint_control.send_gcode` | Envoie une ou plusieurs commandes G-code (`commands`). |
| `octoprint_control.create_live_link` | Crée un lien public temporaire vers le live et renvoie `url` et `expires` (`camera`, `hours` de 0,25 à 48). |
| `octoprint_control.revoke_live_links` | Coupe immédiatement tous les liens de partage. |

## Sécurité

- La clé API d'OctoPrint ne quitte jamais Home Assistant : la carte passe par des routes authentifiées de Home Assistant.
- Les actions (envoi, impression, déplacements, G-code, création de liens) sont réservées aux comptes administrateurs.
- Les liens d'envoi et de partage contiennent un jeton aléatoire et expirent tout seuls. Un lien de partage ne donne accès qu'à l'image de la caméra et à l'avancement de l'impression.
- Ne publie pas de lien de partage sur un réseau social : toute personne qui l'a peut regarder jusqu'à son expiration.

## Limites connues

- Un seul OctoPrint par installation de Home Assistant.
- Les fichiers binaires `.bgcode` peuvent être envoyés et imprimés, mais sans aperçu des couches.
- Trancheurs reconnus pour la vue des couches : PrusaSlicer, OrcaSlicer, Bambu Studio, Cura et Simplify3D. Sinon, les couches sont découpées par hauteur Z.
- Un gros G-code (30 Mo et plus) met un moment à arriver : il passe par Home Assistant avant d'atteindre OctoPrint.

## Soutenir le projet

Cette intégration est gratuite et le restera. Si elle te fait gagner du temps et que tu as envie de dire merci, tu peux m'offrir un café :

<a href="https://ko-fi.com/tillbart"><img alt="Offrez-moi un café" src="https://img.shields.io/badge/☕_Offrez--moi_un_café-FF5E5B?style=for-the-badge&logo=kofi&logoColor=white"></a>

Un retour, une idée ou un bug trouvé m'aident tout autant : n'hésite pas à ouvrir une [*issue*](https://github.com/TillBart/ha-octoprint-control/issues).

## Développement

```bash
pip install -r requirements_test.txt
pytest
```

Les tests démarrent un Home Assistant de test et un faux serveur OctoPrint local.
