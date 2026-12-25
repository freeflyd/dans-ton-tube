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
    raise ImportError("Missing dependency: pika. Install it with 'pip install pika'.") from exc

# Configuration des connexions
RABBITMQ_URL = os.getenv('RABBITMQ_URL', 'amqp://guest:guest@rabbitmq.vidp.svc.cluster.local:5672/%2f')
SRC_QUEUE = 'file-subtitle'
DST_QUEUE = 'file-animaldetect'
VIDEOS_BASE_PATH = "/data/videos"

# API d'Inférence Gratuite Hugging Face pour la transcription (Whisper)
HF_API_URL = "https://router.huggingface.co/hf-inference/models/openai/whisper-large-v3"
HF_TOKEN = os.getenv("HUGGINGFACE_TOKEN")

def validate_video_path(video_path):
    """Valide que le chemin est sûr et ne sort pas du répertoire autorisé."""
    try:
        real_path = pathlib.Path(video_path).resolve()
        base_path = pathlib.Path(VIDEOS_BASE_PATH).resolve()
        if not str(real_path).startswith(str(base_path)):
            return False
        return real_path.is_file()
    except Exception:
        return False

from faster_whisper import WhisperModel

def format_time(seconds):
    """Formate les secondes au format SRT HH:MM:SS,mmm"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

def generate_subtitles_online(video_path, language_code):
    """Extrait l'audio, fait l'inférence locale avec faster-whisper et génère le fichier .srt."""
    if not validate_video_path(video_path):
        return None

    base_path, _ = os.path.splitext(video_path)
    base_filename = os.path.basename(base_path)
    srt_path = f"/data/videos/{base_filename}.srt"
    output_dir = os.path.dirname(video_path)

    # Extraction audio légère (16kHz mono WAV) pour faster-whisper
    with tempfile.NamedTemporaryFile(prefix='transcribe_', suffix='.wav', dir=output_dir, delete=False) as tmp_audio:
        audio_path = tmp_audio.name

    try:
        print(f"[+] Extraction de l'audio (WAV 16kHz) pour : {video_path}")
        ffmpeg_cmd = [
            'ffmpeg', '-y', '-i', video_path, '-vn',
            '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1',
            audio_path
        ]
        subprocess.run(ffmpeg_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        print("[*] Chargement du modèle faster-whisper (tiny, CPU, int8)...")
        # OPTIMISATION VM : Limitation à 1 thread pour ne pas saturer les 2 vCPU
        model = WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=1)

        print(f"[+] Transcription locale en cours (Langue forcée : {language_code})...")
        segments, info = model.transcribe(audio_path, language=language_code, beam_size=1)

        print("[+] Écriture du fichier SRT...")
        with open(srt_path, 'w', encoding='utf-8') as srt_file:
            for idx, segment in enumerate(segments, start=1):
                start_str = format_time(segment.start)
                end_str = format_time(segment.end)
                srt_file.write(f"{idx}\n{start_str} --> {end_str}\n{segment.text.strip()}\n\n")

        print(f"[+] Fichier de sous-titres généré avec succès : {srt_path}")
        return srt_path

    except Exception as e:
        print(f"[-] Erreur durant la génération des sous-titres en local : {e}")
        return None
    finally:
        if os.path.exists(audio_path):
            os.remove(audio_path)
    return None

def process_message(channel, method_frame, header_frame, body):
    """Traite un message reçu de RabbitMQ"""
    print(f"[+] Message récupéré avec succès depuis {SRC_QUEUE}.")
    try:
        payload = json.loads(body.decode('utf-8'))
        video_path = payload.get('video_path')
        language_code = payload.get('language')

        if not video_path or not language_code:
            channel.basic_reject(delivery_tag=method_frame.delivery_tag, requeue=False)
            return

        # Appel de la transcription cloud allégée
        srt_output_path = generate_subtitles_online(video_path, language_code)

        if srt_output_path:
            payload['subtitle_path'] = srt_output_path
            channel.basic_publish(
                exchange='',
                routing_key=DST_QUEUE,
                body=json.dumps(payload),
                properties=pika.BasicProperties(delivery_mode=2)
            )
            print(f"[+] Payload enrichi transféré vers la file {DST_QUEUE}.")
            channel.basic_ack(delivery_tag=method_frame.delivery_tag)
        else:
            channel.basic_reject(delivery_tag=method_frame.delivery_tag, requeue=False)

    except Exception as e:
        print(f"[-] Erreur : {e}")
        channel.basic_nack(delivery_tag=method_frame.delivery_tag, requeue=True)

def main():
    try:
        connection = pika.BlockingConnection(pika.URLParameters(RABBITMQ_URL))
        channel = connection.channel()
    except Exception as e:
        print(f"[-] Impossible de se connecter à RabbitMQ : {e}")
        sys.exit(1)

    channel.queue_declare(queue=SRC_QUEUE, durable=True)
    channel.queue_declare(queue=DST_QUEUE, durable=True)

    print(f"[*] Vérification de la file {SRC_QUEUE} (Mode KEDA ScaledJob)...")
    method_frame, header_frame, body = channel.basic_get(queue=SRC_QUEUE, auto_ack=False)
    
    if method_frame:
        process_message(channel, method_frame, header_frame, body)
    else:
        print("[*] Aucun message dans la file. Fin du Job.")
        
    connection.close()

if __name__ == '__main__':
    main()