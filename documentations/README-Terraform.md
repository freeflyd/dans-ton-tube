# DansTonTube — Infrastructure Cloud (Terraform)

Déploiement automatisé de la partie cloud du projet sur Alibaba Cloud. En une commande, Terraform crée le bucket OSS et la VM ECS avec Apache, le proxy PHP et la page de visualisation.

## Ce que ça déploie

```
Alibaba Cloud (eu-west-1 - Paris)
├── OSS Bucket (privé)
│   ├── videos/          # vidéos traitées par le pipeline
│   ├── subtitles/       # fichiers .srt générés par Whisper
│   └── metadata/        # JSON avec langue, animaux, statut
└── ECS VM (Ubuntu 22)
    └── Apache2 (HTTPS + Auth Basic)
        ├── /var/www/danstontube/index.html      # page de visualisation
        └── /var/www/danstontube/oss-proxy.php   # proxy PHP -> OSS
```

## Prérequis

- [Terraform](https://developer.hashicorp.com/terraform/install) installé
- Credentials Alibaba Cloud (Access Key + Secret Key)
- Depuis WSL sur Windows :

```bash
sudo apt update && sudo apt install -y gnupg software-properties-common curl
curl -fsSL https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt update && sudo apt install -y terraform
# ou
wget https://releases.hashicorp.com/terraform/1.7.0/terraform_1.7.0_linux_amd64.zip
unzip terraform_1.7.0_linux_amd64.zip && mv terraform /usr/local/bin/
```

## Déploiement

### 1. Configurer les variables

```bash
cp terraform.tfvars.example terraform.tfvars
nano terraform.tfvars
```

`apache_admin_user` et `apache_admin_password` n'ont pas de valeur par défaut : Terraform refuse de s'exécuter tant qu'ils ne sont pas renseignés dans `terraform.tfvars` (fichier non commité, voir `.gitignore`).

```hcl
access_key            = "REPLACE_WITH_YOUR_ALIBABA_ACCESS_KEY_ID"
secret_key            = "REPLACE_WITH_YOUR_ALIBABA_ACCESS_KEY_SECRET"
region                = "eu-west-1"
bucket_name           = "dans-ton-tube"
ecs_password          = "REPLACE_WITH_A_STRONG_PASSWORD"
apache_admin_user     = "REPLACE_WITH_YOUR_ADMIN_USERNAME"
apache_admin_password = "REPLACE_WITH_A_STRONG_PASSWORD"
```

### 2. Initialiser et déployer

```bash
terraform init
terraform apply
```

Durée estimée : Sur mes tests avec une bonne connexion cela prends en moyenne **5-10 minutes** (cloud-init installe Apache + Composer + SDK OSS).

### 3. Accéder à la page

À la fin du `terraform apply`, les outputs affichent :

```
viewer_url       = "https://<IP_PUBLIQUE>"
viewer_public_ip = "<IP_PUBLIQUE>"
oss_bucket_endpoint = "https://dans-ton-tube.oss-eu-west-1.aliyuncs.com"
```

Ouvrir `https://<IP_PUBLIQUE>` -> accepter l'avertissement certificat auto-signé -> entrer les identifiants définis dans `terraform.tfvars` (récupérables après coup via `terraform output viewer_credentials`).

### 4. Destruction

```bash
terraform destroy
```

---

## Structure des fichiers

| Fichier                    | Rôle                                                        |
|----------------------------|-------------------------------------------------------------|
| `main.tf`                  | Ressources Alibaba Cloud (VPC, ECS, OSS, Security Group)    |
| `variables.tf`             | Déclaration des variables                                   |
| `cloud-init.sh`            | Script exécuté au premier boot de la VM                     |
| `index.html.tpl`           | Page de visualisation (utilise une URL relative pour l'API) |
| `terraform.tfvars.example` | Template des credentials à remplir                          |

---

## Variables

| Variable                | Description                     | Défaut               |
|-------------------------|----------------------------------|----------------------|
| `access_key`            | Alibaba Cloud Access Key ID     | - (requis)           |
| `secret_key`            | Alibaba Cloud Access Key Secret | - (requis)           |
| `region`                | Région Alibaba Cloud            | `eu-west-1`          |
| `bucket_name`           | Nom du bucket OSS               | `dans-ton-tube`      |
| `ecs_password`          | Mot de passe root VM            | - (requis)           |
| `ecs_instance_type`     | Type d'instance ECS             | `ecs.t6-c1m1.large`  |
| `ecs_disk_size`         | Taille disque système (Go)      | `40`                 |
| `apache_admin_user`     | Login HTTP Basic                | - (requis, pas de défaut) |
| `apache_admin_password` | Mot de passe HTTP Basic         | - (requis, pas de défaut) |

`apache_admin_user` et `apache_admin_password` n'ont volontairement aucune valeur par défaut, pour éviter qu'une instance soit déployée avec un login prévisible (type `admin`) ou un mot de passe connu.

---

## Architecture du proxy PHP

La page de visualisation ne lit pas OSS directement depuis le navigateur cela passe par un proxy PHP sur la VM qui s'authentifie avec les Access Keys :

```
Navigateur -> HTTPS -> Apache (Auth Basic) -> oss-proxy.php -> OSS (privé)
```

- **Métadonnées / sous-titres** : proxy PHP retourne le contenu directement
- **Vidéos** : proxy génère une URL signée temporaire (1h) et redirige le navigateur -> évite de charger les fichiers lourds en mémoire PHP

---

## Sécurité

| Mécanisme         | Description                                             |
|-------------------|---------------------------------------------------------|
| HTTPS             | Certificat auto-signé généré au boot avec l'IP publique |
| Auth Basic Apache | Login/mot de passe pour accéder à la page (sans défaut, définis via `terraform.tfvars`) |
| Bucket OSS privé  | Aucun accès anonyme direct                              |
| URL signées       | Accès vidéo temporaire (1h), révocable                  |
| Security Group    | Ports ouverts : 22 (SSH), 80 (HTTP→HTTPS), 443 (HTTPS)  |
| Headers HTTP      | HSTS, X-Frame-Options, X-Content-Type-Options           |

---

## Dépannage

```bash
# Vérifier l'état d'Apache
ssh root@<IP> "systemctl status apache2"

# Logs Apache
ssh root@<IP> "tail -50 /var/log/apache2/danstontube-error.log"

# Vérifier que cloud-init s'est bien terminé
ssh root@<IP> "cat /var/log/cloud-init-output.log | tail -20"

# Tester le proxy manuellement
curl -k "https://<IP>/oss-proxy.php?path=&prefix=metadata/&max-keys=100" \
  -u user:password
```
