# Guide de Déploiement Global : Projet VidP (Local + Alibaba Cloud)

Ce document décrit la procédure complète pour déployer l'architecture hybride de bout en bout. Elle combine le **pipeline local (Kubernetes/Ansible)** et la **plateforme Cloud (Alibaba Cloud/Terraform)**.

---

## Pré-requis & Installation (Windows / WSL)

Ansible ne fonctionne pas nativement sur Windows. Utilisation WSL (Windows Subsystem for Linux) pour lancer le déploiement depuis ma machine (Windows 11).

### 1. Activer et Configurer WSL
Dans un terminal PowerShell Administrateur :
```powershell
wsl --install
wsl --set-default-version 2
```
*(Un redémarrage peut être nécessaire. Je choisis Ubuntu depuis le Microsoft Store).*

### 2. Installer Ansible dans WSL
Ouvrir le terminal de la distribution Linux (WSL) :
```bash
sudo apt update
sudo apt install -y ansible python3-pip ansible-core git openssh-client python3-kubernetes sshpass
ansible-galaxy collection install kubernetes.core
```

### 3. Monter l'espace local de stockage
Pour accéder au fichiers du projet stockés sur le stockage depuis la WSL :
```bash
sudo mkdir /mnt/usb
# Remplacer E: par la lettre du dique sous Windows
sudo mount -t drvfs E: /mnt/usb 
cd "/mnt/usb/.../Dans-Ton-Tube_Mathis-BASSARD_FISA-SNR2/"
```

### 4. Comptes & Accès
- Un compte Alibaba Cloud actif avec `AccessKey ID` et `AccessKey Secret`.
- Un Token Hugging Face pour l'IA.

---

## Étape 1 : Déploiement de l'Infrastructure Cloud (Terraform)

Cette étape provisionne le stockage (Bucket OSS), le réseau (VPC/Security Group) et la machine virtuelle (ECS) servant d'interface de visionnage publique.

1. Se déplacer dans le dossier Terraform :
   ```bash
   cd terraform/
   ```

2. Créer le fichier de variables (ou copier l'exemple) :
   ```bash
   cp terraform.tfvars.example terraform.tfvars
   ```

3. **Sécurisation des clés via WSL** :
   > Ne jamais stocker les `access_key` et `secret_key` en clair dans un fichier, utiliser les variables d'environnement du terminal (WSL) avant de lancer Terraform :
   ```bash
   export TF_VAR_access_key="ACCESS_KEY"
   export TF_VAR_secret_key="SECRET_KEY"
   ```

4. Éditer `terraform.tfvars` avec le reste des informations (sans les clés sensibles) :
   > Le paramètre `bucket_name` doit être **strictement unique au monde** (ex: `dans-ton-tube-exemple-1234`). J'ai eu des problèmes avec des nom trop commun. 
   ```hcl
   region                = "eu-west-1"
   bucket_name           = "dans-ton-tube-exemple-1234"
   ecs_password          = "REPLACE_WITH_A_STRONG_PASSWORD"
   apache_admin_user     = "admin"
   apache_admin_password = "REPLACE_WITH_A_STRONG_PASSWORD"
   ```

4. Initialiser et appliquer la configuration :
   ```bash
   terraform init
   terraform apply -auto-approve
   ```

5. **Conserver les sorties** affichées à la fin : l'IP publique de la VM et l'URL du bucket OSS.

---

## Étape 2 : Le Lien Local-Cloud (Sécurité des Secrets)

Pour que la partie Kubernetes local puisse envoyer le résultat final vers Alibaba Cloud, le cluster doit connaître les clés d'authentification. De plus, les modèles d'IA nécessitent un Token Hugging Face.

Exporter dans le terminal WSL avant de lancer le déploiement Ansible :

```bash
export ALIBABA_ACCESS_KEY="VALEUR_ACCESS_KEY"
export ALIBABA_SECRET_KEY="VALEUR_SECRET_KEY"
export HF_TOKEN="VALEUR_TOKEN_HUGGING_FACE"
```
Ansible lira ces variables à la volée et créera les Secrets Kubernetes de manière sécurisée sans jamais les stocker sur le disque de la VM de dev.

---

## Étape 3 : Déploiement du Pipeline Local (Ansible)

Cette étape lance le site Web local d'upload, RabbitMQ pour les files d'attente, KEDA pour l'auto-scaling, et prépare les pods de traitement.

1. **Initialisation de l'inventaire Ansible** :
   ```bash
   cd Ansible/
   cp inventory.example.ini inventory.ini
   nano inventory.ini # Entrer l'IP et les identifiants de la VM K3s
   ```

2. **Validation de la connectivité** :
   Vérifiez que Ansible peut bien discuter avec la machine cible :
   ```bash
   ansible -i inventory.ini all -m ping
   ```

3. **Pont automatique Terraform -> Ansible** :
   Aucune variable Cloud à configurer manuellement dans Ansible ! Lors de l'étape 1, J'ai fais en sorte qu'automatiquement Terraform génère le fichier `Ansible/group_vars/cloud.yml` contenant le nom exact du Bucket (avec son suffixe) et l'URL de la région. Ansible les lira tout seul.

4. **Exécution du déploiement Ansible** :
   Le playbook est idempotent (rejouable à l'infini).
   ```bash
   ansible-playbook -i inventory.ini playbooks/deploiement.yml
   ```

---

## Étape 4 : Tests de Bout-en-Bout

l'architecture hybride est désormais opérationnelle. 

1. **L'Upload (Local)** :
   Accéder à l'interface d'upload locale via le navigateur (`http://vmip`). Charger une vidéo MP4 ou autre format vidéo.

2. **Le Suivi (Local)** :
   - Observer le déclenchement en chaîne des pods dans Kubernetes (`kubectl get pods -n vidp -w`).
   - Se connectrer à l'interface **Grafana** (ex: `http://vmip:8080`) ou **RabbitMQ** (`http://vmip:8081`) pour visualiser les messages passer d'une étape à l'autre (*Downscale* $\rightarrow$ *Whisper* $\rightarrow$ *AnimalDetect*).

3. **Le Résultat (Cloud Public)** :
   - Une fois la file d'attente d'AnimalDetect vidée, la vidéo est envoyée sur l'OSS Alibaba et purgée du disque local.
   - Entrer l'IP publique de la VM Alibaba (fournie par Terraform) dans le navigateur : `https://<IP_PUBLIQUE>`.
   - Se connecter avec l'utilisateur et le mot de passe définis dans le `.tfvars`.
   - La vidéo est disponible ! La plateforme affiche le lecteur vidéo, la langue reconnue, les animaux détectés par l'IA et permet le téléchargement des sous-titres générés.
