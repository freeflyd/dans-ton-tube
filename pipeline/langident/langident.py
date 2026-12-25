import os
import json
import sys
import subprocess
import pathlib
import tempfile
import requests

try:
    import pika
except ImportError as exc:
    raise ImportError("Dépendance manquante : pika. L'installer avec 'pip install pika'.") from exc

# ==============================================================================
# Configuration des connexions
# ==============================================================================
URL_RABBITMQ = os.getenv('RABBITMQ_URL', 'amqp://guest:guest@rabbitmq.vidp.svc.cluster.local:5672/%2f')
FILE_SOURCE = 'file-langident'
FILE_DESTINATION = 'file-subtitle'
CHEMIN_BASE_VIDEOS = "/data/videos"

# API d'Inférence Gratuite Hugging Face pour l'identification de la langue parlée (Audio)
URL_API_HF = "https://router.huggingface.co/hf-inference/models/speechbrain/lang-id-commonlanguage-ecapa"
JETON_HF = os.getenv("HUGGINGFACE_TOKEN")

def valider_chemin_video(chemin_video):
    """
    Vérifie que le chemin vidéo fourni est valide et sécurisé.
    Empêche les attaques de type 'Path Traversal'.
    """
    try:
        chemin_reel = pathlib.Path(chemin_video).resolve()
        chemin_base = pathlib.Path(CHEMIN_BASE_VIDEOS).resolve()
        if not str(chemin_reel).startswith(str(chemin_base)):
            return False
        return chemin_reel.is_file()
    except Exception:
        return False

def interroger_api_langue_en_ligne(chemin_audio):
    """
    Envoie l'extrait audio à l'API de classification de langue Hugging Face.
    """
    en_tetes = {"Authorization": f"Bearer {JETON_HF}"}
    try:
        with open(chemin_audio, "rb") as fichier:
            donnees = fichier.read()
        
        reponse = requests.post(URL_API_HF, headers=en_tetes, data=donnees, timeout=20)
        if reponse.status_code == 200:
            return reponse.json()
        else:
            print(f"[-] Erreur API externe (HTTP {reponse.status_code}) : {reponse.text}")
    except Exception as e:
        print(f"[-] Erreur de communication avec l'API en ligne : {e}")
    return None

from faster_whisper import WhisperModel
import tempfile

def detecter_langue_locale(chemin_video):
    """
    Extrait un court extrait audio avec FFmpeg, puis utilise
    faster-whisper en local pour détecter la langue parlée.
    """
    if not valider_chemin_video(chemin_video):
        return None

    dossier_sortie = os.path.dirname(chemin_video)
    with tempfile.NamedTemporaryFile(prefix='lang_sample_', suffix='.wav', dir=dossier_sortie, delete=False) as audio_tmp:
        chemin_audio_extrait = audio_tmp.name

    try:
        print(f"[+] Extraction de 10 secondes audio via FFmpeg pour : {chemin_video}")
        commande_ffmpeg = [
            'ffmpeg', '-y', '-ss', '00:00:00', '-t', '10', '-i', chemin_video,
            '-vn', '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1', chemin_audio_extrait
        ]
        subprocess.run(commande_ffmpeg, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        print("[*] Chargement du modèle faster-whisper (tiny, CPU, int8)...")
        # OPTIMISATION VM : Limitation à 1 thread pour ne pas saturer les 2 vCPU
        modele = WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=1)

        print("[+] Détection de la langue en cours...")
        _, infos = modele.transcribe(chemin_audio_extrait, beam_size=1)
        code_langue = infos.language
        print(f"[+] Langue détectée : '{code_langue}' (probabilité : {infos.language_probability:.2f})")
        return code_langue

    except Exception as e:
        print(f"[-] Échec de l'identification de la langue en local : {e}")
        return None
    finally:
        # Nettoyage de l'extrait audio
        if os.path.exists(chemin_audio_extrait):
            os.remove(chemin_audio_extrait)


def traiter_message(canal, trame_methode, trame_en_tete, corps_message):
    """
    Traite un message reçu de RabbitMQ :
    1. Parse le JSON pour extraire le chemin de la vidéo.
    2. Identifie la langue de la vidéo.
    3. Enrichit le JSON avec le code langue et le transmet à l'étape suivante.
    """
    print(f"[+] Message récupéré dans {FILE_SOURCE}.")
    try:
        donnees = json.loads(corps_message.decode('utf-8'))
        chemin_video = donnees.get('video_path')

        if not chemin_video:
            canal.basic_reject(delivery_tag=trame_methode.delivery_tag, requeue=False)
            return

        # Identification en local (renommage de l'ancienne fonction)
        code_langue = detecter_langue_locale(chemin_video)

        if code_langue:
            donnees['language'] = code_langue

            canal.basic_publish(
                exchange='',
                routing_key=FILE_DESTINATION,
                body=json.dumps(donnees),
                properties=pika.BasicProperties(delivery_mode=2)
            )
            print(f"[+] Payload enrichi transféré vers la file {FILE_DESTINATION}.")
            canal.basic_ack(delivery_tag=trame_methode.delivery_tag)
        else:
            print("[-] Impossible d'identifier la langue. Rejet du message.")
            canal.basic_reject(delivery_tag=trame_methode.delivery_tag, requeue=False)

    except Exception as e:
        print(f"[-] Erreur générale : {e}")
        canal.basic_nack(delivery_tag=trame_methode.delivery_tag, requeue=True)

def main():
    """
    Point d'entrée du programme. 
    Se connecte à RabbitMQ et consomme un seul message (Mode KEDA ScaledJob).
    """
    try:
        connexion = pika.BlockingConnection(pika.URLParameters(URL_RABBITMQ))
        canal = connexion.channel()
    except Exception as e:
        print(f"[-] Erreur connexion RabbitMQ : {e}")
        sys.exit(1)

    canal.queue_declare(queue=FILE_SOURCE, durable=True)
    canal.queue_declare(queue=FILE_DESTINATION, durable=True)
    
    print(f"[*] Vérification de la file {FILE_SOURCE} (Mode KEDA ScaledJob)...")
    trame_methode, trame_en_tete, corps_message = canal.basic_get(queue=FILE_SOURCE, auto_ack=False)
    
    if trame_methode:
        traiter_message(canal, trame_methode, trame_en_tete, corps_message)
    else:
        print("[*] Aucun message dans la file. Fin du Job.")
        
    connexion.close()

if __name__ == '__main__':
    main()