"""Constantes de l'intégration OctoPrint Control."""

DOMAIN = "octoprint_control"
VERSION = "1.4.0"

# Carte Lovelace servie par l'intégration (pas besoin de l'ajouter aux ressources)
CARD_FILENAME = "octoprint-control-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILENAME}"

# Préfixe des routes HTTP (authentifiées par Home Assistant, marchent en local et via Nabu Casa)
API_BASE = "/api/octoprint_control"

# Page d'envoi autonome (navigateur du téléphone), protégée par jeton
UPLOAD_PAGE_URL = f"/{DOMAIN}/envoi"
UPLOAD_PUBLIC_URL = f"/{DOMAIN}/envoi/fichier"

# Entrée de l'intégration OctoPrint officielle dont on reprend l'adresse et la clé
CONF_SOURCE_ENTRY = "octoprint_entry_id"

GCODE_EXTENSIONS = (".gcode", ".gco", ".g", ".gc", ".bgcode")

CACHE_DIRNAME = "octoprint_control_cache"
CACHE_MAX_FILES = 3

SERVICE_PRINT_FILE = "print_file"
SERVICE_UPLOAD_FILE = "upload_file"
SERVICE_SEND_GCODE = "send_gcode"
