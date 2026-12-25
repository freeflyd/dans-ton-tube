import os
import uuid
import time
import json
from flask import Flask, request, send_from_directory, jsonify
import pika
from flask_cors import CORS

# Configuration globale

DOSSIER_TELEVERSEMENT = "/data/videos"
URL_RABBITMQ = os.getenv("RABBITMQ_URL", f"amqp://guest:guest@{os.getenv('RABBITMQ_HOST', 'rabbitmq')}:5672/%2f")
NOM_FILE = "file-downscale"
TENTATIVES_MAX = 3
DELAI_TENTATIVE = 2
TAILLE_MAX_FICHIER = 50 * 1024 * 1024 * 1024  # 50 Go
EXTENSIONS_AUTORISEES = {'mp4', 'avi', 'mov', 'mkv', 'flv', 'wmv'}
TYPES_MIME_AUTORISES = {'video/mp4', 'video/x-msvideo', 'video/quicktime', 'video/x-matroska', 'video/x-flv'}

app = Flask(__name__, static_folder='static', static_url_path='')
CORS(app)

def publier_sur_rabbitmq(charge_utile_message: str) -> None:
    """
    Tente de publier un message sur RabbitMQ avec un mécanisme de relance (retry)
    en cas d'indisponibilité temporaire du broker.
    """
    for tentative in range(1, TENTATIVES_MAX + 1):
        try:
            connexion = pika.BlockingConnection(
                pika.URLParameters(URL_RABBITMQ)
            )
            canal = connexion.channel()
            canal.queue_declare(queue=NOM_FILE, durable=True)
            canal.basic_publish(
                exchange="",
                routing_key=NOM_FILE,
                body=charge_utile_message,
                properties=pika.BasicProperties(delivery_mode=2)
            )
            connexion.close()
            return
        except pika.exceptions.AMQPConnectionError as e:
            if tentative == TENTATIVES_MAX:
                raise RuntimeError(f"RabbitMQ indisponible après {TENTATIVES_MAX} tentatives") from e
            time.sleep(DELAI_TENTATIVE * tentative)

@app.route("/", methods=["GET"])
def index():
    """
    Sert la page d'accueil statique de l'application (formulaire d'upload).
    """
    return send_from_directory('static', 'index.html')

@app.route("/upload", methods=["POST"])
def upload():
    """
    Point d'entrée de l'API pour recevoir la vidéo :
    1. Valide la présence du fichier, sa taille, son format et son type MIME.
    2. Valide la longueur du titre et de la description.
    3. Sauvegarde la vidéo localement avec un identifiant unique.
    4. Pousse un message JSON vers RabbitMQ pour démarrer le pipeline asynchrone.
    """
    fichier = request.files.get("video")
    if not fichier:
        return jsonify({"error": "Fichier manquant"}), 400

    if request.content_length and request.content_length > TAILLE_MAX_FICHIER:
        return jsonify({"error": f"Fichier trop volumineux. Maximum: 50GB"}), 413

    nom_fichier = fichier.filename
    if '.' not in nom_fichier or nom_fichier.rsplit('.', 1)[1].lower() not in EXTENSIONS_AUTORISEES:
        return jsonify({"error": "Format non autorisé"}), 400

    if fichier.content_type and fichier.content_type not in TYPES_MIME_AUTORISES:
        return jsonify({"error": "Type MIME non autorisé"}), 400

    titre = request.form.get("title", "Sans titre")
    description = request.form.get("description", "")

    if len(titre) > 255:
        return jsonify({"error": "Titre trop long (max 255)"}), 400
    if len(description) > 1000:
        return jsonify({"error": "Description trop longue (max 1000)"}), 400

    # Génération d'un ID vidéo unique pour éviter les collisions de noms de fichiers
    from werkzeug.utils import secure_filename
    nom_fichier_securise = secure_filename(fichier.filename)
    if not nom_fichier_securise:
        nom_fichier_securise = "video.mp4"
    id_video = str(uuid.uuid4())
    nom_fichier = f"{id_video}_{nom_fichier_securise}"
    chemin_destination = os.path.join(DOSSIER_TELEVERSEMENT, nom_fichier)
    os.makedirs(DOSSIER_TELEVERSEMENT, exist_ok=True)
    fichier.save(chemin_destination)

    # Données préparées pour RabbitMQ (clés JSON standards pour KEDA/Workers)
    donnees = {
        "video_id": id_video,
        "video_path": chemin_destination,
        "title": titre,
        "description": description,
        "timestamp": time.time()
    }

    try:
        publier_sur_rabbitmq(json.dumps(donnees))
    except RuntimeError as e:
        # En cas d'échec critique (RabbitMQ hors ligne), on nettoie la vidéo locale
        if os.path.exists(chemin_destination):
            os.remove(chemin_destination)
        return jsonify({"error": str(e)}), 503

    return jsonify({
        "success": True,
        "video_id": id_video,
        "message": f"Vidéo enregistrée et envoyée au pipeline"
    }), 200

if __name__ == "__main__":
    os.makedirs(DOSSIER_TELEVERSEMENT, exist_ok=True)
    app.run(host="0.0.0.0", port=3000, debug=False)