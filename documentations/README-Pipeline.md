# Architecture du Pipeline Vidéo KEDA / RabbitMQ

Le dossier pipeline contient les code sources de l'ensemble des pods du le pipeline de traitement de vidéos "Dans Ton Tube". 
Le pipeline est totalement asynchrone, basé sur **RabbitMQ** pour le passage de messages, et orchestré par **KEDA** (Kubernetes Event-driven Autoscaling) pour scaler chaque étape indépendamment selon les besoins.

---

## Architecture 

Le pipeline est divisé en 5 étapes consécutives. Un volume persistant (`/data/videos`) est monté sur tous les pods pour partager les fichiers, tandis que RabbitMQ ne fait transiter qu'un petit payload JSON contenant les métadonnées et le chemin du fichier.

```mermaid
graph TD
    User([Utilisateur]) -->|Upload Video| Web[1. Web / Upload]
    Web -->|JSON| Q1((file-downscale))
    Q1 -->|Message| Downscale[2. Downscale]
    Downscale -->|JSON| Q2((file-langident))
    Q2 -->|Message| Langident[3. Lang Ident]
    Langident -->|JSON| Q3((file-subtitle))
    Q3 -->|Message| Subtitle[4. Subtitle]
    Subtitle -->|JSON| Q4((file-animaldetect))
    Q4 -->|Message| Animal[5. Animal Detect & OSS]
    Animal -->|Upload| OSS[(Alibaba Cloud OSS)]
```

### Le Payload JSON Standard
Tout au long de son transit, le message JSON s'enrichit :
```json
{
  "video_id": "uuid-v4",
  "video_path": "/data/videos/uuid_nom.mp4",
  "title": "Titre",
  "description": "Description",
  "timestamp": 1234567890.0,
  "language": "fr",                  // Ajouté par LangIdent
  "subtitle_path": "/data/...srt",   // Ajouté par Subtitle
  "animal_detection": { ... },       // Ajouté par Animal Detect
  "status": "completed"              // Ajouté par Animal Detect
}
```

---

## 1. Web (Upload)
**Dossier :** `web/`

Service Flask minimaliste servant d'API d'entrée (Ingress).
- **Rôle :** Reçoit le fichier, vérifie sa validité (poids, extension MIME), le sauvegarde sur le volume partagé en ajoutant un UUID unique pour éviter les doublons.
- **Sécurité :** Limitation stricte de taille (`50GB`), validation des entrées (`title`, `description`).
- **Sortie :** Publie le JSON initial dans la file `file-downscale`.

## 2. Downscale (Optimisation Vidéo)
**Dossier :** `downscale/`

Pod chargé d'alléger la vidéo avant les traitements d'IA pour économiser du CPU/RAM.
- **Rôle :** Lit la vidéo originale, utilise `ffmpeg` pour la redimensionner (largeur 1280px) de manière ultra-rapide (`-preset ultrafast`).
- **Fiabilité :** Utilise un fichier temporaire sur le même volume pour faire un remplacement  (`os.replace`) de la vidéo originale. Impossible de corrompre le fichier en cas de crash du pod.
- **Sécurité :** Validation stricte que le chemin vidéo reste bien dans `/data/videos` (prévention des attaques Path Traversal).
- **Sortie :** Publie le même JSON vers la file `file-langident`.

## 3. Lang Ident (Identification de la langue)
**Dossier :** `langident/`

Pod chargé de détecter la langue parlée dans la vidéo.
- **Rôle :** Extrait 10 secondes d'audio via `ffmpeg` et passe cet extrait au modèle **Faster-Whisper (tiny)** en local (CPU optimisé, `int8`, 1 seul thread pour ne pas saturer le cluster K3s).
- **Sortie :** Ajoute le code langue (ex: `fr`, `en`) au payload et le publie vers `file-subtitle`. L'extrait audio temporaire est supprimé.

## 4. Subtitle (Génération de Sous-titres)
**Dossier :** `subtitle/`

Pod chargé de générer le fichier de sous-titrage `.srt`.
- **Rôle :** Extrait tout l'audio en 16kHz, utilise à nouveau **Faster-Whisper (tiny)** en forçant la langue détectée à l'étape précédente pour plus de précision. 
- **Sortie :** Génère un fichier `<uuid>.srt` à côté de la vidéo. Ajoute la clé `subtitle_path` au payload JSON et le pousse vers `file-animaldetect`. L'audio extrait est purgé.

## 5. Animal Detect & Cloud Sync
**Dossier :** `animaldetect/`

Pod chargé d'analyse d'images poussée et synchronisation Cloud.
- **Rôles :** Extrait une image (frame) de la vidéo toutes les 5 secondes. Envoie ces images à l'**API Cloud Hugging Face** (`facebook/detr-resnet-50`) pour détecter la présence de cibles spécifiques (oiseau, chat, chien, etc.).
- **Rôles :** Se connecte à **Alibaba Cloud OSS** (via `oss2`). Téléverse la vidéo dans `videos/`, les sous-titres dans `subtitles/` et le JSON enrichi final dans `metadata/`.
- **Nettoyage :** Une fois les envois OSS confirmés, le script **supprime définitivement** la vidéo et les sous-titres du disque local `/data/videos`.
- **Fin :** Le message RabbitMQ est acquitté (`ACK`) et retiré de la file. Le pipeline est terminé.

---
