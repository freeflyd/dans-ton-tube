import os
import json
import sys
import subprocess
import pathlib
import requests
import re
try:
    import pika
except ImportError as exc:
    raise ImportError("Dépendance manquante : pika. L'installer avec 'pip install pika'.") from exc
try:
    import oss2
except ImportError as exc:
    raise ImportError("Dépendance manquante : oss2. L'installer avec 'pip install oss2'.") from exc

# Configuration RabbitMQ & OSS
# Récupération des valeurs depuis les variables d'environnement

URL_RABBITMQ = os.getenv('RABBITMQ_URL', 'amqp://guest:guest@rabbitmq.vidp.svc.cluster.local:5672/%2f')
FILE_SOURCE = 'file-animaldetect'
BUCKET_OSS = os.getenv('OSS_BUCKET_NAME', 'dans-ton-tube') # Utilisation de valeur pas défaut si non présente
ENDPOINT_OSS = os.getenv('OSS_ENDPOINT', 'https://oss-eu-west-2.aliyuncs.com') # Utilisation de valeur pas défaut si non présente
ID_CLE_ACCES_OSS = os.getenv('OSS_ACCESS_KEY_ID')
SECRET_CLE_ACCES_OSS = os.getenv('OSS_ACCESS_KEY_SECRET')
CHEMIN_BASE_VIDEOS = "/data/videos" 
URL_API_HF = "https://router.huggingface.co/hf-inference/models/facebook/detr-resnet-50"
JETON_HF = os.getenv("HUGGINGFACE_TOKEN")


def valider_chemin_video(chemin_video):
    """
    Vérifie que le chemin vidéo fourni est valide et sécurisé.
    Empêche les attaques de type 'Path Traversal' en s'assurant que 
    le fichier cible se trouve bien dans le dossier autorisé.
    """
    try:
        chemin_reel = pathlib.Path(chemin_video).resolve()
        chemin_base = pathlib.Path(CHEMIN_BASE_VIDEOS).resolve()
        if not str(chemin_reel).startswith(str(chemin_base)):
            return False
        return chemin_reel.is_file()
    except Exception:
        return False

def interroger_api_en_ligne(chemin_image):
    """
    Envoie une image à l'API d'inférence en ligne (Hugging Face).
    Retourne les prédictions au format JSON si le statut HTTP est 200.
    """
    en_tetes = {
        "Authorization": f"Bearer {JETON_HF}",
        "Content-Type": "image/jpeg"
    }
    try:
        with open(chemin_image, "rb") as fichier:
            donnees = fichier.read()
        reponse = requests.post(URL_API_HF, headers=en_tetes, data=donnees, timeout=15)
        if reponse.status_code == 200:
            return reponse.json()
        else:
            print(f"[-] Erreur HTTP {reponse.status_code} de l'API : {reponse.text}")
    except Exception as e:
        print(f"[-] Erreur lors de l'appel à l'API en ligne : {e}")
    return None


def obtenir_duree_video(chemin_video):
    """
    Utilise FFprobe pour extraire la durée totale de la vidéo en secondes.
    Retourne 60.0 secondes par défaut en cas d'échec.
    """
    try:
        commande = ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
               '-of', 'default=noprint_wrappers=1:nokey=1', chemin_video]
        resultat = subprocess.run(commande, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return float(resultat.stdout.strip())
    except Exception as e:
        print(f"[-] Impossible de lire la durée, valeur de secours 60s : {e}")
        return 60.0

def detecter_animaux_en_ligne(chemin_video):
    """
    Fonction principale d'analyse :
    1. Extrait une image de la vidéo toutes les 5 secondes via FFmpeg.
    2. Envoie chaque image à l'API Hugging Face.
    3. Filtre les résultats pour ne conserver que les animaux ciblés avec un score > 50%.
    """
    if not valider_chemin_video(chemin_video):
        return None
    images_extraites = []
    try:
        import time
        animaux_detectes = set()
        cibles_animaux = {'bird', 'cat', 'dog', 'horse', 'sheep', 'cow', 'bear', 'zebra', 'giraffe', 'elephant'}
        duree = obtenir_duree_video(chemin_video)
        print(f"[*] Durée de la vidéo détectée : {duree:.2f} secondes")
        horodatages = []
        for seconde in range(5, int(duree), 5):
            h = seconde // 3600
            m = (seconde % 3600) // 60
            s = seconde % 60
            horodatages.append(f"{h:02d}:{m:02d}:{s:02d}")
        for i, temps in enumerate(horodatages):
            chemin_img = f"/tmp/{os.path.basename(chemin_video)}_frame_{i}.jpg"
            print(f"[+] Extraction de l'image à {temps}...")
            commande_ffmpeg = ['ffmpeg', '-y', '-ss', temps, '-i', chemin_video, '-vframes', '1', chemin_img]
            subprocess.run(commande_ffmpeg, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if os.path.exists(chemin_img):
                images_extraites.append(chemin_img)
                print(f"[+] Envoi de l'image {i+1} à l'API Hugging Face DETR...")
                predictions_api = interroger_api_en_ligne(chemin_img)
                if predictions_api and isinstance(predictions_api, list):
                    for prediction in predictions_api:
                        etiquette = prediction.get("label", "").lower()
                        if etiquette in cibles_animaux and prediction.get("score", 0) > 0.5:
                            animaux_detectes.add(etiquette)
                time.sleep(1.5) # Pause pour ne pas surcharger l'API
        return {
            "animaux_trouves": len(animaux_detectes) > 0,
            "classes": list(animaux_detectes),
            "moteur": "HuggingFace_DETR_API"
        }
    except Exception as e:
        print(f"[-] Échec de l'analyse via l'API : {e}")
        return None
    finally:
        # Nettoyage systématique des images temporaires
        for img in images_extraites:
            if os.path.exists(img):
                os.remove(img)

def obtenir_bucket_oss():
    """
    Initialise et retourne un objet bucket OSS Alibaba Cloud authentifié avec Signature V4.
    """
    # Extraction de la région à partir de l'endpoint
    match = re.search(r'oss-([^.]+)\.aliyuncs\.com', ENDPOINT_OSS)
    region = match.group(1) if match else 'eu-west-1'
    
    authentification = oss2.AuthV4(ID_CLE_ACCES_OSS, SECRET_CLE_ACCES_OSS)
    return oss2.Bucket(authentification, ENDPOINT_OSS, BUCKET_OSS, region=region)

def televerser_vers_oss(chemin_local, cle_oss):
    """
    Téléverse un fichier local vers le bucket OSS Alibaba Cloud 
    à l'emplacement spécifié par 'cle_oss'.
    """
    if not chemin_local or not os.path.exists(chemin_local):
        return False
    try:
        bucket = obtenir_bucket_oss()
        bucket.put_object_from_file(cle_oss, chemin_local)
        print(f"[+] Téléversement OSS réussi : {cle_oss}")
        return True
    except Exception as e:
        print(f"[-] Erreur OSS pour {cle_oss} : {e}")
        return False

def traiter_message(canal, trame_methode, trame_en_tete, corps_message):
    """
    Traite un message reçu depuis RabbitMQ :
    1. Parse les données JSON.
    2. Lance la détection d'animaux.
    3. Exporte tous les fichiers (Vidéo, Sous-titres, Métadonnées) vers le Cloud (OSS).
    4. Supprime les fichiers locaux et acquitte le message.
    """
    print(f"[+] Message récupéré dans la file {FILE_SOURCE}.")
    try:
        donnees = json.loads(corps_message.decode('utf-8'))
        chemin_video = donnees.get('video_path')
        chemin_sous_titre = donnees.get('subtitle_path')
        if not chemin_video:
            canal.basic_reject(delivery_tag=trame_methode.delivery_tag, requeue=False)
            return
        resultats_analyse = detecter_animaux_en_ligne(chemin_video)
        if resultats_analyse is not None:
            donnees['animal_detection'] = resultats_analyse
            donnees['status'] = "completed"
            print(f"[+] Animaux détectés : {resultats_analyse.get('classes', [])}")
            nom_fichier_base = os.path.basename(chemin_video)
            id_unique = nom_fichier_base.split('_')[0]
            # Téléversement vers le Cloud
            televerser_vers_oss(chemin_video, f"videos/{nom_fichier_base}")
            if chemin_sous_titre:
                televerser_vers_oss(chemin_sous_titre, f"subtitles/{id_unique}.srt")
            # Création et téléversement du fichier de métadonnées JSON
            chemin_meta_tmp = f"/tmp/{id_unique}_meta.json"
            with open(chemin_meta_tmp, 'w', encoding='utf-8') as fichier:
                json.dump(donnees, fichier, ensure_ascii=False, indent=4)
            televerser_vers_oss(chemin_meta_tmp, f"metadata/{id_unique}.json")
            os.remove(chemin_meta_tmp)
            # Nettoyage local du noeud Kubernetes
            if os.path.exists(chemin_video):
                os.remove(chemin_video)
            if chemin_sous_titre and os.path.exists(chemin_sous_titre):
                os.remove(chemin_sous_titre)
            print("[+] Traitement terminé. Fichiers envoyés sur OSS et purgés en local.")
            canal.basic_ack(delivery_tag=trame_methode.delivery_tag)
        else:
            canal.basic_reject(delivery_tag=trame_methode.delivery_tag, requeue=False)
    except Exception as e:
        print(f"[-] Erreur lors du traitement : {e}")
        canal.basic_nack(delivery_tag=trame_methode.delivery_tag, requeue=True)

def main():
    """
    Point d'entrée du programme. 
    Se connecte à RabbitMQ et traite un seul message (Mode KEDA ScaledJob).
    """
    try:
        connexion = pika.BlockingConnection(pika.URLParameters(URL_RABBITMQ))
        canal = connexion.channel()
    except Exception as e:
        print(f"[-] Erreur de connexion à RabbitMQ : {e}")
        sys.exit(1)
    canal.queue_declare(queue=FILE_SOURCE, durable=True)
    print(f"[*] Vérification de la file {FILE_SOURCE} (Mode KEDA ScaledJob)...")
    trame_methode, trame_en_tete, corps_message = canal.basic_get(queue=FILE_SOURCE, auto_ack=False)
    if trame_methode:
        traiter_message(canal, trame_methode, trame_en_tete, corps_message)
    else:
        print("[*] Aucun message dans la file. Fin du Job.")
    connexion.close()

if __name__ == '__main__':
    main()