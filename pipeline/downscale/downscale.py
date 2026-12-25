import os
import subprocess
import tempfile
import json
import sys
import pathlib

try:
    import pika
except ImportError as exc:
    raise ImportError("Dépendance manquante : pika. L'installer avec 'pip install pika'.") from exc

# Configuration des connexions
URL_RABBITMQ = os.getenv('RABBITMQ_URL', 'amqp://guest:guest@rabbitmq.vidp.svc.cluster.local:5672/%2f')
FILE_SOURCE = 'file-downscale'
FILE_DESTINATION = 'file-langident'
CHEMIN_BASE_VIDEOS = "/data/videos"

def valider_chemin_video(chemin_entree):
    """
    Valide que le chemin est sûr et ne sort pas du répertoire autorisé.
    Bloque les attaques par traversée de répertoires (Path Traversal).
    """
    try:
        chemin_reel = pathlib.Path(chemin_entree).resolve()
        chemin_base = pathlib.Path(CHEMIN_BASE_VIDEOS).resolve()

        # Vérifier que le chemin est dans le répertoire autorisé
        if not str(chemin_reel).startswith(str(chemin_base)):
            print(f"[-] Erreur : Accès refusé - chemin en dehors du répertoire autorisé")
            return False

        # Vérifier que le fichier existe et est un fichier régulier
        if not chemin_reel.is_file():
            print(f"[-] Erreur : {chemin_entree} n'est pas un fichier valide")
            return False

        # Vérifier l'extension
        if chemin_reel.suffix.lower() not in {'.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv'}:
            print(f"[-] Erreur : Format de fichier non autorisé")
            return False

        return True
    except Exception as e:
        print(f"[-] Erreur de validation du chemin : {e}")
        return False

def traiter_video(chemin_entree):
    """
    Exécute le redimensionnement de la vidéo via FFmpeg de manière atomique.
    Utilise un fichier temporaire pour éviter de corrompre la vidéo originale en cas de crash.
    """
    # Validation de sécurité du chemin
    if not valider_chemin_video(chemin_entree):
        return False

    if not os.path.exists(chemin_entree):
        print(f"[-] Erreur : Le fichier {chemin_entree} n'existe pas sur le hostPath.")
        return False

    print(f"[+] Début du traitement FFmpeg pour : {chemin_entree}")
    
    # Utilisation d'un fichier temporaire sur le même volume pour permettre un os.replace atomique
    with tempfile.NamedTemporaryFile(prefix='downscale_', suffix='.mp4', dir=os.path.dirname(chemin_entree), delete=False) as fichier_tmp:
        chemin_tmp = fichier_tmp.name

    try:
        commande_ffmpeg = [
            'ffmpeg', '-nostdin', '-y', # nostdin indispensable dans Docker/K8s pour ne pas crasher
            '-i', chemin_entree,
            '-vf', 'scale=1280:-2',  # Largeur 1280, hauteur proportionnelle (multiple de 2)
            '-c:v', 'libx264',
            '-preset', 'ultrafast',  # Vitesse maximale, idéal pour économiser le CPU
            chemin_tmp
        ]
        # Redirection des flux pour éviter d'encombrer inutilement les logs d'Ansible/K8s
        subprocess.run(commande_ffmpeg, check=True)

        # Correction des droits d'accès avant le remplacement
        os.chmod(chemin_tmp, 0o644)
        
        # Remplacement atomique du fichier d'origine par la version downscalée
        os.replace(chemin_tmp, chemin_entree)
        print(f"[+] Fin du traitement FFmpeg avec succès.")
        return True

    except Exception as e:
        print(f"[-] Erreur durant le traitement FFmpeg : {e}")
        if os.path.exists(chemin_tmp):
            os.remove(chemin_tmp)
        return False

def traiter_message(canal, trame_methode, trame_en_tete, corps_message):
    """
    Traite un message reçu de RabbitMQ :
    1. Parse les métadonnées.
    2. Lance la réduction de taille de la vidéo.
    3. Pousse le message vers l'étape suivante (langident).
    """
    print("[+] Message récupéré avec succès depuis RabbitMQ.")
    try:
        # Parsing du payload JSON
        donnees = json.loads(corps_message.decode('utf-8'))
        chemin_video = donnees.get('video_path')

        if not chemin_video:
            print("[-] Payload invalide : clé 'video_path' manquante. Rejet du message.")
            canal.basic_reject(delivery_tag=trame_methode.delivery_tag, requeue=False)
            return

        # Execution du traitement lourd
        succes = traiter_video(chemin_video)

        if succes:
            # Transférer l'intégralité du payload JSON (incluant titre, desc, etc.) au maillon suivant
            canal.basic_publish(
                exchange='',
                routing_key=FILE_DESTINATION,
                body=json.dumps(donnees),
                properties=pika.BasicProperties(delivery_mode=2)
            )
            print(f"[+] Données transférées vers la file {FILE_DESTINATION}.")

            # Validation du message d'origine (Ack)
            canal.basic_ack(delivery_tag=trame_methode.delivery_tag)
        else:
            # Rejet sans requeue en cas d'échec
            print("[-] Échec du traitement de la vidéo. Rejet du message.")
            canal.basic_reject(delivery_tag=trame_methode.delivery_tag, requeue=False)

    except json.JSONDecodeError:
        print("[-] Erreur : Le message reçu n'est pas un JSON valide. Rejet.")
        canal.basic_reject(delivery_tag=trame_methode.delivery_tag, requeue=False)
    except Exception as e:
        print(f"[-] Erreur inattendue : {e}. Remise en file d'attente.")
        canal.basic_nack(delivery_tag=trame_methode.delivery_tag, requeue=True)

def main():
    """
    Point d'entrée principal.
    Connecte RabbitMQ et lit un seul message de la file source.
    """
    # 1. Connexion à RabbitMQ
    try:
        connexion = pika.BlockingConnection(pika.URLParameters(URL_RABBITMQ))
        canal = connexion.channel()
    except Exception as e:
        print(f"[-] Impossible de se connecter à RabbitMQ : {e}")
        sys.exit(1)

    # Déclaration des files
    canal.queue_declare(queue=FILE_SOURCE, durable=True)
    canal.queue_declare(queue=FILE_DESTINATION, durable=True)

    # 2. Écouter la file de manière synchrone (une seule tâche par Job KEDA)
    print(f"[*] Vérification de la file {FILE_SOURCE} (Mode KEDA ScaledJob)...")
    trame_methode, trame_en_tete, corps_message = canal.basic_get(queue=FILE_SOURCE, auto_ack=False)
    
    if trame_methode:
        traiter_message(canal, trame_methode, trame_en_tete, corps_message)
    else:
        print("[*] Aucun message dans la file. Fin du Job.")
        
    connexion.close()

if __name__ == '__main__':
    main()