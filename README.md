# Dans Ton Tube

Pipeline de traitement vidéo sur infrastructure hybride : un cluster Kubernetes (k3s) local traite les vidéos, Alibaba Cloud stocke et diffuse les résultats.

On dépose une vidéo. Elle est redimensionnée, sa langue est identifiée, ses sous-titres sont générés, les animaux visibles sont détectés, puis le tout est envoyé dans un stockage objet privé.

![Interface d'upload](documentations/interface-upload.png)

> Projet d'ingénierie réalisé à l'ESIR (FISA SNR 2, 2026). C'est une preuve de concept, pas un service en production. Le code est celui du rendu ; les valeurs sensibles sont des exemples à remplacer.

## Architecture

```mermaid
flowchart LR
    U([Utilisateur]) --> W

    subgraph K3S["Cluster k3s local, déployé par Ansible"]
        W[Web<br/>Flask] --> D[Downscale<br/>FFmpeg]
        D --> L[LangIdent<br/>faster-whisper]
        L --> S[Subtitle<br/>faster-whisper]
        S --> A[AnimalDetect<br/>DETR]
        K[KEDA] -. "1 job par message" .-> D & L & S & A
        P[Prometheus] --> G[Grafana]
    end

    subgraph ALI["Alibaba Cloud, déployé par Terraform"]
        O[(Bucket OSS privé)] --> X[VM ECS<br/>Apache + proxy PHP]
    end

    A --> O
    X --> V([Spectateur])
```

Chaque flèche entre deux étapes du pipeline est une file RabbitMQ durable. Les messages ne transportent que des métadonnées JSON ; les vidéos restent sur un volume partagé.

## Choix techniques

| Sujet | Choix | Pourquoi |
|---|---|---|
| Mise à l'échelle | `ScaledJob` KEDA sur la longueur des files, 5 jobs maximum par étape | Aucun worker ne tourne à vide, et le nœud n'est pas saturé |
| Fiabilité | Acquittement manuel des messages, remplacement atomique des fichiers (`os.replace`) | Un pod qui plante ne perd pas le message et ne corrompt pas la vidéo |
| IA | Whisper `tiny` en `int8` sur CPU, DETR via l'API Hugging Face | Fonctionne sur une petite VM sans GPU |
| Déploiement local | 8 playbooks Ansible enchaînés, manifestes en templates Jinja2 | D'une machine vierge au pipeline complet en une commande |
| Lien cloud et local | Terraform génère `Ansible/group_vars/cloud.yml` | Le nom du bucket et son endpoint ne sont jamais recopiés à la main |

## Sécurité

- **Réseau** : trafic entrant refusé par défaut dans les trois namespaces, puis ouvert flux par flux. Le trafic sortant des jobs et de KEDA est restreint.
- **Conteneurs** : l'application web et les workers tournent sans root, sans élévation de privilèges et sans capacités Linux.
- **Secrets** : aucun identifiant par défaut dans la configuration de déploiement. Ils viennent de variables d'environnement, et un playbook de contrôle bloque le déploiement si ceux de RabbitMQ ou Grafana manquent.
- **Entrées** : contrôle du format, du type MIME et des longueurs à l'upload ; vérification des chemins dans les workers contre le *path traversal*.
- **Cloud** : bucket privé derrière un proxy, HTTP redirigé vers HTTPS, authentification Basic, URL signées valables une heure pour les vidéos.

## Supervision

Prometheus (via Prometheus Operator) collecte les métriques de RabbitMQ, des conteneurs (cAdvisor), du cluster (kube-state-metrics) et de la machine (node-exporter). Grafana est provisionné automatiquement avec deux dashboards de la communauté : [Node Exporter Full](https://grafana.com/grafana/dashboards/1860) et [RabbitMQ-Overview](https://grafana.com/grafana/dashboards/10991).

## Démarrage

Prérequis : une VM Linux, Ansible, Terraform, un compte Alibaba Cloud et un token Hugging Face.

```bash
# 1. Infrastructure cloud
cd terraform
cp terraform.tfvars.example terraform.tfvars   # à compléter
terraform init && terraform apply

# 2. Cluster et pipeline
cd ../Ansible
cp inventory.example.ini inventory.ini         # à compléter
export RABBITMQ_USERNAME="..." RABBITMQ_PASSWORD="..."
export GRAFANA_USERNAME="..." GRAFANA_PASSWORD="..."
export ALIBABA_ACCESS_KEY="..." ALIBABA_SECRET_KEY="..." HF_TOKEN="..."
ansible-playbook -i inventory.ini playbooks/deploiement.yml
```

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| `pipeline/` | Application web et quatre workers Python, avec leurs Dockerfiles |
| `Ansible/` | Installation de k3s, manifestes Kubernetes, supervision |
| `terraform/` | Réseau, bucket OSS et VM de diffusion |
| `documentations/` | [Pipeline](documentations/README-Pipeline.md) · [Ansible](documentations/README-Ansible.md) · [Terraform](documentations/README-Terraform.md) · [Cloud](documentations/README-Cloud.md) · [Déploiement complet](documentations/deploiement.md) |

## Limites connues

- La page de consultation cloud lit la liste des vidéos en XML alors que le proxy la renvoie en JSON : les vidéos traitées ne s'y affichent pas dans cette version.
- La VM de diffusion utilise des clés d'accès Alibaba. Un rôle RAM attaché à la VM serait préférable : le proxy sait l'utiliser, mais Terraform ne le crée pas encore.
- SSH est ouvert à toutes les adresses et le certificat TLS est auto-signé.
- Le cluster n'a qu'un nœud et le stockage est local : pas de haute disponibilité.

## Usage de l'IA

L'IA a servi au débogage, à la compréhension de code et de concepts, ainsi qu'à un audit de sécurité de la base de code (Claude). Ce README a aussi été rédigé avec son aide.

---

**Mathis Bassard** · [LinkedIn](https://www.linkedin.com/in/mathis-bassard/)
