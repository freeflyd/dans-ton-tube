# Architecture Cloud : Visionneuse & Proxy OSS (Alibaba Cloud)

Cette partie du projet déploie la partie "Cloud Public" de Dans Ton Tube : une machine virtuelle (ECS) chez Alibaba Cloud qui donne une interface web pour consulter les résultats générés par le cluster local Kubernetes.

Le provisioning est entièrement automatisé par `terraform/` (infrastructure + injection des identifiants) et `terraform/cloud-init.sh` (installation et configuration du serveur au premier démarrage de la VM) : aucune étape manuelle n'est nécessaire.

---

## Architecture et Rôle

La machine virtuelle joue le rôle de point d'entrée pour les utilisateurs. Plutôt que de donner un accès direct et public au Bucket OSS, cette VM agit comme un Proxy.

### Composants :

1. **Serveur Web Apache2 sécurisé**
   - Installe et configure un serveur web Apache2.
   - Force la redirection de tout le trafic HTTP (port 80) vers HTTPS (port 443).
   - Génère et utilise un certificat SSL/TLS auto-signé.
   - Protège l'accès au site par une authentification basique (`htpasswd`).

2. **Interface Utilisateur (`index.html.tpl`)**
   - Une application web front-end en HTML/CSS/JS.
   - Interroge le bucket OSS pour lister les vidéos traitées, afficher leurs métadonnées (statut, animaux détectés, langue) et un lecteur vidéo avec support des sous-titres (conversion `.srt` en `.vtt` à la volée).
   - Aucun token ou clé secrète n'est présent dans le code Javascript

3. **Le Proxy OSS (`oss-proxy.php`)**
   - Le proxy PHP embarque le SDK Alibaba Cloud (`aliyun-oss-php-sdk`).
   - Il masque l'architecture de stockage réelle aux utilisateurs et propose 3 fonctions :
     - **Lister** : Renvoie la liste des fichiers JSON du dossier `metadata/`.
     - **Télécharger** : Agit en relais (stream) pour télécharger les `.srt` ou les `.json`.
     - **Signer (Vidéos)** : Pour les fichiers lourds (vidéos), le proxy génère une **URL temporaire signée** valable 1 heure, permettant au navigateur de lire la vidéo directement depuis OSS avec des performances optimales, sans exposer le bucket à long terme.

---

## Déploiement

### Prérequis
- Un compte Alibaba Cloud avec les variables Terraform renseignées (voir `terraform/terraform.tfvars.example`).
- Un Bucket OSS configuré contenant les résultats du pipeline (créé automatiquement par Terraform).
- Un RAM Role attaché à l'instance ECS avec les permissions suffisantes sur le bucket OSS (géré automatiquement par Terraform).

### Étapes de lancement

Tout est géré par Terraform, aucune connexion manuelle à la VM n'est nécessaire :

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # à remplir avec ses propres identifiants Alibaba Cloud
terraform init
terraform apply
```

Au premier démarrage, `cloud-init.sh` installe et configure automatiquement Apache2, le proxy OSS et la page de visualisation.

### Accès

Une fois `terraform apply` terminé :
- **URL** : donnée par la sortie Terraform `viewer_url` (`https://<IP_PUBLIQUE_DE_LA_VM>`).
- **Identifiants** : protégés par authentification HTTP Basic, définis par les variables Terraform `apache_admin_user` / `apache_admin_password` (à renseigner dans `terraform.tfvars`, jamais commitées). Récupérables après coup via la sortie Terraform `viewer_credentials` (`terraform output viewer_credentials`).

> Il est possible d'utiliser l'API de Let's Encrypt à la place du certificat auto-signé pour un accès sans avertissement du navigateur.
