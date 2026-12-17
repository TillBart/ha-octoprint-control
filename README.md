# OctoPrint Control pour Home Assistant

Pilotage complet d'OctoPrint depuis un tableau de bord Home Assistant, **en local comme via Nabu Casa** :

- **Fichiers** : liste (dossiers, miniatures, durée, filament, historique ok/échec), recherche, tri, suppression
- **Envoi de G-code** depuis le téléphone ou le PC (glisser-déposer ou bouton), avec barre de progression, sélection et lancement automatique en option
- **Impression** : lancer, pause, reprise, annulation (avec confirmation)
- **Suivi** : pourcentage, temps écoulé / restant, heure de fin, températures, filament
- **Vue des couches** façon visualiseur G-code d'OctoPrint : couche en cours, partie déjà imprimée, position de la buse, navigation dans toutes les couches, aperçu d'un fichier avant impression
- **Contrôle** : connexion, déplacements X/Y/Z, origine, extrusion/rétraction, consignes de température et préchauffes, ventilateur, vitesse et débit, terminal G-code
- **Services** pour les automatisations : `octoprint_control.print_file`, `upload_file`, `send_gcode`

La clé API OctoPrint reste sur le serveur Home Assistant : la carte passe par des routes authentifiées de Home Assistant. Les actions (envoi, impression, déplacements, G-code) sont réservées aux comptes administrateurs.

## Installation

1. Marketplace (HACS) → menu ⋮ → **Dépôts personnalisés** → ajouter ce dépôt, catégorie **Intégration**
2. Installer **OctoPrint Control**, puis redémarrer Home Assistant
3. Paramètres → Appareils et services → **Ajouter une intégration** → *OctoPrint Control* → choisir l'OctoPrint déjà configuré (aucune clé à ressaisir)
4. Ajouter la carte dans un tableau de bord :

```yaml
type: custom:octoprint-control-card
title: Imprimante 3D
# facultatif
poll_interval: 2          # secondes
default_tab: print        # print | files | control
presets:
  - { name: PLA, tool: 200, bed: 60 }
  - { name: PETG, tool: 235, bed: 80 }
```

La carte est chargée automatiquement par l'intégration (rien à ajouter dans les ressources). Après une mise à jour, recharger la page (Ctrl+F5 sur PC).

## Vue des couches

Le fichier est analysé une fois par Home Assistant (quelques secondes pour un gros fichier) et mis en cache. La couche et la partie imprimée viennent de la position de lecture d'OctoPrint : **aucun plugin n'est nécessaire**. Si le plugin *DisplayLayerProgress* est installé, ses numéros de couche et hauteur sont affichés en priorité.

Trancheurs reconnus : PrusaSlicer, OrcaSlicer, Bambu Studio, Cura, Simplify3D ; sinon découpage par hauteur Z. Les fichiers binaires `.bgcode` peuvent être envoyés et imprimés, mais sans aperçu.

## Services

```yaml
action: octoprint_control.upload_file
data:
  source: /media/impression3d/piece.gcode   # dossier autorisé (allowlist_external_dirs ou /media)
  start: true
```

## Partager le live de la caméra (gratuit)

`octoprint_control.create_live_link` crée un lien public temporaire (4 h par défaut, 48 h maximum) vers une page « en direct » : image de la caméra, avancement, temps restant, températures. Le lien passe par l'adresse externe de Home Assistant (Nabu Casa en priorité) : rien à installer sur le Raspberry Pi, aucun service payant en plus. La personne qui reçoit le lien n'a accès qu'à cette page, ni à Home Assistant ni aux commandes d'OctoPrint. `octoprint_control.revoke_live_links` coupe tous les liens immédiatement.

```yaml
action: octoprint_control.create_live_link
data:
  camera: camera.octoprint_camera
  hours: 4
response_variable: lien   # lien.url, lien.expires
```

## Développement

```bash
pip install -r requirements_test.txt
pytest
```
