# Historique des versions

## 1.4.0

- Envoi de G-code : un seul bouton « Choisir et envoyer un fichier », qui passe par le navigateur. Le sélecteur intégré à l'appli Home Assistant est retiré : l'appli rechargeait la page et perdait le fichier.
- Page d'envoi : bouton « Retour à Home Assistant » qui rouvre l'appli à la page d'où l'on vient.
- Les cases « Sélectionner / Lancer après l'envoi » de la carte ne s'affichent plus sur téléphone : elles ne servent qu'au glisser-déposer sur ordinateur.
- Les tuiles « Couche » et « Hauteur » se remplissent dès que l'analyse du fichier est prête.
- Correction : un message d'erreur pouvait rester affiché sous la liste des fichiers.
- Nouvelle icône, README illustré, modèles d'*issues*.

## 1.3.0

- Partage du live sans service payant : `create_live_link` crée un lien public temporaire vers une page « en direct » (caméra, avancement, temps restant, températures), `revoke_live_links` coupe tous les liens.

## 1.2.1

- Dans l'appli Home Assistant, l'envoi passe directement par le navigateur du téléphone.
- Le lien d'envoi est renouvelé s'il a expiré.

## 1.2.0

- Envoi de G-code via une page autonome dans le navigateur du téléphone, protégée par un jeton valable 30 minutes.

## 1.1.0

- Caméra en direct dans l'onglet Impression.
- Onglets et cartes Home Assistant personnalisables (`extra_tabs`, `print_cards`).

## 1.0.0

- Première version : fichiers, envoi, impression, vue des couches et contrôle de l'imprimante.
