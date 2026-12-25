# Configuration & Automatisation avec Ansible

Le répertoire Ansible contient l'automatisation d'Ansible chargée de déployée la partie locale. 
Installation de la distribution Kubernetes K3s et de déployer de manière ordonnée l'intégralité des services locaux du projet Dans Ton Tube.

## Installation d'Ansible sur Windows

Ansible ne fonctionne pas nativement sur Windows, j'utilise une WSL sur Windows pour lancer Ansible.

### 1. Activer WSL2 (si pas fait)

Avec un powershell administrateur, lancer :

```powershell
wsl --install
```

Il faut la version 2 de WSL pour que cela fonctionne bien :

```powershell
wsl --set-default-version 2
```

Un redémarrage de la machine est nécessaire après l'installation de WSL.

### 2. Installer une distribution Linux

Le choix de la distribution n'a pas d'importance, j'ai choisi Ubuntu depuis le store Microsoft. Ensuite il faut juste lancer l'application et faire la config de base du temrinal.

### 3. Installer Ansible dans WSL

Dans le terminal de la WSL lancer (l'accès root est nécaissaire) :

```bash
apt update
apt install -y ansible python3-pip
ansible --version
```

### 4. Installer les dépendances utiles au projet

Le projet utilise plusieurs collections et outils liés à Kubernetes :

```bash
apt install ansible-core
sudo apt install -y git openssh-client python3-kubernetes sshpass
ansible-galaxy collection install kubernetes.core
sudo -H pip install -Iv 'resolvelib<0.6.0' # En cas de bug avec ansilbe-galaxy lancer cette commande puis réessayer l'installation. 
```

### 5. Utiliser un fichier présent sur un disque depuis la WSL

```bash
sudo mkdir /mnt/usb
sudo mount -t drvfs E: /mnt/usb # Remplacer E: en fonction de la lettre du disque côté Windows
cd "/mnt/usb/<chemin>/Dans-Ton-Tube_Mathis-BASSARD_FISA-SNR2/Ansible" # Se placer dans le dossier Ansible du projet 
```

### 6. Lancer les playbooks depuis WSL

Exporter d'abord les identifiants requis (voir la section "Variables d'environnement requises" ci-dessous), puis, depuis le shell Linux de WSL :

```bash
export RABBITMQ_USERNAME="..." RABBITMQ_PASSWORD="..." \
       GRAFANA_USERNAME="..." GRAFANA_PASSWORD="..." \
       HF_TOKEN="..."

ansible-playbook -i inventory.ini playbooks/deploiement.yml
```

> Cette étape suppose que le fichier `inventory.ini` est configuré avec les bonnes informations de connexion à la machine cible (IP, utilisateur, mot de passe). 
> Si besoin tester avec `ansible -i inventory.ini all -m ping` pour vérifier la connectivité avant de lancer le playbook.

## Architecture du Ansible

```plaintext
Ansible/
├── inventory.example.ini        # Modèle de configuration des hôtes cibles
├── inventory.ini                # Inventaire actif (créer à partir du modèle)
├── group_vars/
|   ├── cloud.yml                # Déclaration des variables de la partie cloud (nom du bucket et endpoint)
│   └── all.yml                  # Déclaration des variables globales (UID/GID, versions Docker, ressources CPU/RAM, stockage)
|
├── playbooks/
│   ├── deploiement.yml          # Playbook (Chef d'orchestre global)
│   └── [9 playbooks] # Découpages des étapes de déploiement
└── templates/
    └── [20+ manifests ]    # Fichiers de configuration Kubernetes (Jinja2 Templates)
```

## Variables globales (`group_vars/all.yml`)

En développement, j'ai constaté que le projet n'était pas flexible et portable car toutes les valeurs étaient codées en dur dans les manifests YAML. Le fichier `group_vars/all.yml` centralise toutes les variables pour éviter de les coder en dur dans les templates et de mieux personnaliser.

- Gestion des privilèges (Sécurité non-root) : Séparation étanche entre l'UID de l'application Flask (1000) et l'UID d'exécution des ScaledJobs de traitement vidéo (55432).
- Contrôle des ressources (ResourceQuotas) : Définition stricte des limites et requêtes CPU/RAM par type de pod (Web, RabbitMQ, Pipeline Workers) afin d'éviter les surcharges.
- Idempotence des dépendances : Fixation rigoureuse des versions de production (Python 3.12-slim, RabbitMQ 3.12-management, Prometheus Operator v0.75.0).`

## Variables d'environnement requises

`group_vars/all.yml` ne définit aucune valeur de repli pour les identifiants RabbitMQ et Grafana (remédiation de la vulnérabilité VULN-01 : identifiants par défaut codés en dur). Ces variables doivent être exportées sur la machine qui lance Ansible (le "controller", ici la WSL) avant tout déploiement :

| Variable            | Utilisation                    |
|----------------------|--------------------------------|
| `RABBITMQ_USERNAME`  | Utilisateur admin de RabbitMQ  |
| `RABBITMQ_PASSWORD`  | Mot de passe admin de RabbitMQ |
| `GRAFANA_USERNAME`   | Utilisateur admin de Grafana   |
| `GRAFANA_PASSWORD`   | Mot de passe admin de Grafana  |
| `HF_TOKEN`           | Token d'API Hugging Face utilisé par le pipeline |

```bash
export RABBITMQ_USERNAME="mon_utilisateur"
export RABBITMQ_PASSWORD="$(openssl rand -base64 24)"
export GRAFANA_USERNAME="mon_utilisateur"
export GRAFANA_PASSWORD="$(openssl rand -base64 24)"
export HF_TOKEN="hf_xxx..."
```

Le playbook `playbooks/00-preflight.yml`, importé en premier par `deploiement.yml`, vérifie que `RABBITMQ_USERNAME`, `RABBITMQ_PASSWORD`, `GRAFANA_USERNAME` et `GRAFANA_PASSWORD` sont bien renseignés et fait échouer le déploiement avec un message explicite dans le cas contraire. Aucun déploiement ne peut donc se terminer avec des identifiants vides, par défaut ou devinables.

## Variables cloud (`group_vars/cloud.yml`)

La partie cloud est déployée via Terraform mais les deux doivent communiquer pour donner l'information du bucket et de son endpoint pour envoyer les vidéos et le tout sans qu'on est ait à agir manuellement. Le fichier `group_vars/cloud.yml` est le pont. 

- Mise à jour automatique du fichier par Terraform
- Lecture automatique du fichier par Ansible pour mettre à jour le déploiement

## Cycle de déploiement

```plaintext
┌────────────────────────┐
│  00-preflight           │ -> Vérification des identifiants requis (échec explicite si absents)
└───────────┬────────────┘
            │
            ▼
┌────────────────────────┐
│  00-clean              │ -> Nettoyage complet du cluster (optionnel)
└───────────┬────────────┘
            │              -> Etapes de déploiement ordonné
            ▼
┌────────────────────────┐
│ 07-Finalization        │ -> Nettoyage des files temporaires, vérifications finales
└────────────────────────┘
```

## Utilisation & Commandes

### 1. Initialisation de l'inventaire

Dupliquer le fichier d'exemple et configurer les informations sur la machine cible (IP, utilisateur, mot de passe) :

```bash
cp inventory.example.ini inventory.ini
nano inventory.ini
```

### 2. Validation de la connectivité

Tester que Ansible peut se connecter à la machine cible et le sudo fonctionne correctement :

```bash
ansible -i inventory.ini all -m ping
```

### 3. Exécution du playbook de déploiement

Exporter les identifiants requis (voir "Variables d'environnement requises"), puis lancer le chef d'orchestre qui est idempotent donc rejouable à l'infini sans risque de casser l'existant :

```bash
# Déploiement standard
ansible-playbook -i inventory.ini playbooks/deploiement.yml

# Mode verbeux (idéal pour suivre l'avancement des tâches pas à pas)
ansible-playbook -i inventory.ini playbooks/deploiement.yml -v
```

## Dépannage & Debugging

Si le playbook Ansible plante ou fige, quelques commandes de diagnostic :

```bash
# Lancer le déploiement avec le maximum de détails (mode verbeux)
ansible-playbook -i inventory.ini playbooks/vidp-deploy.yml -vvv

# Tester si l'utilisateur a bien les droits sudo sans mot de passe sur la VM
ansible -i inventory.ini all -m shell -a "sudo apt-get update"

# Vérifier l'état de l'espace disque sur l'hôte (si le build Docker sature la VM)
ansible -i inventory.ini all -m shell -a "df -h"
```

Appliquer une mise à jour de manifest ou d'une variable spécifique dans `group_vars/all.yml` sans tout relancer :

```bash
# Appliquer uniquement les modifications de manifests Kubernetes & Spécifications KEDA
ansible-playbook -i inventory.ini playbooks/03-manifests-infra.yml
```

Pour controler l'état du cluster sur ma machine :  

```bash
# Récupérer à distance le fichier kubeconfig sécurisé 
scp vidp@<IP_MACHINE_DISTANTE>:~/.kube/config ./kubeconfig-vidp
export KUBECONFIG=./kubeconfig-vidp

# Vérifier l'état de l'autoscaling événementiel
kubectl get scaledjobs -n vidp
```

## Notes

- Le playbook Ansible s'occupe de remplacer dynamiquement 127.0.0.1 par l'IP réelle de la machine  dans le kubeconfig et génère les bons certificats TLS.
- Le déploiement de K3s et la création du dossier /data/videos sont préservés lors de multiples exécutions
- Tous les manifests sont gérés à partir de `group_vars/all.yml`
- Les variables sont injectées dans les templates via Jinja2
- Déploiement ordonné : préflight -> namespaces -> secrets -> infrastructure -> applications
- Les images sont builds directement sur la machine distante pour rester flexible
