# ==========================================================
# Providers & Configuration
# ==========================================================

terraform {
  required_providers {
    alicloud = {
      source  = "aliyun/alicloud"
      version = "~> 1.220"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.5"
    }
  }
}

provider "alicloud" {
  access_key = var.access_key
  secret_key = var.secret_key
  region     = var.region
}

# ==========================================================
# OSS — Bucket (Avec Suffixe Aléatoire Anti-Conflit)
# ==========================================================

resource "random_id" "bucket_suffix" {
  byte_length = 8
}

resource "alicloud_oss_bucket" "dtt" {
  bucket = "${var.bucket_name}-${random_id.bucket_suffix.hex}"
  acl    = "private"

  tags = {
    project = "danstontube"
  }
}

# ==========================================================
# Réseau — VPC + VSwitch
# ==========================================================

resource "alicloud_vpc" "dtt" {
  vpc_name   = "dtt-vpc"
  cidr_block = "10.0.0.0/16"
}

data "alicloud_zones" "available" {
  available_instance_type = var.ecs_instance_type
}

resource "alicloud_vswitch" "dtt" {
  vpc_id       = alicloud_vpc.dtt.id
  cidr_block   = "10.0.1.0/24"
  zone_id      = data.alicloud_zones.available.zones[0].id
  vswitch_name = "dtt-vswitch"
}

# ==========================================================
# Sécurité — Security Group & Rules
# nic_type = "intranet" est obligatoire pour les SG dans un VPC,
# même pour les règles autorisant le trafic Internet entrant.
# ==========================================================

resource "alicloud_security_group" "dtt" {
  name   = "dtt-sg"
  vpc_id = alicloud_vpc.dtt.id
}

resource "alicloud_security_group_rule" "ssh" {
  type              = "ingress"
  ip_protocol       = "tcp"
  nic_type          = "intranet"
  policy            = "accept"
  port_range        = "22/22"
  priority          = 1
  security_group_id = alicloud_security_group.dtt.id
  cidr_ip           = "0.0.0.0/0"
}

resource "alicloud_security_group_rule" "http" {
  type              = "ingress"
  ip_protocol       = "tcp"
  nic_type          = "intranet"
  policy            = "accept"
  port_range        = "80/80"
  priority          = 1
  security_group_id = alicloud_security_group.dtt.id
  cidr_ip           = "0.0.0.0/0"
}

resource "alicloud_security_group_rule" "https" {
  type              = "ingress"
  ip_protocol       = "tcp"
  nic_type          = "intranet"
  policy            = "accept"
  port_range        = "443/443"
  priority          = 1
  security_group_id = alicloud_security_group.dtt.id
  cidr_ip           = "0.0.0.0/0"
}

# ==========================================================
# ECS — Instance VM
# Tout le provisioning est dans cloud-init.sh :
# - Installation Apache, PHP, Composer, SDK OSS
# - Génération du certificat SSL avec l'IP publique
# - Déploiement de l'index.html (PLACEHOLDER_IP remplacé par cloud-init)
# Aucun null_resource/remote-exec : pas de dépendance SSH depuis la machine locale.
# ==========================================================

data "alicloud_images" "ubuntu" {
  name_regex  = "^ubuntu_22_04_x64_20G_alibase"
  most_recent = true
  owners      = "system"
}

resource "alicloud_instance" "viewer" {
  instance_name        = "dtt-viewer"
  image_id             = data.alicloud_images.ubuntu.images[0].id
  instance_type        = var.ecs_instance_type
  security_groups      = [alicloud_security_group.dtt.id]
  vswitch_id           = alicloud_vswitch.dtt.id
  password             = var.ecs_password
  system_disk_category = "cloud_essd"
  system_disk_size     = 100

  internet_max_bandwidth_out = 10
  internet_charge_type       = "PayByTraffic"

  user_data = base64encode(templatefile("${path.module}/cloud-init.sh", {
    bucket_name           = alicloud_oss_bucket.dtt.bucket
    oss_endpoint          = "https://oss-${var.region}.aliyuncs.com"
    apache_admin_user     = var.apache_admin_user
    apache_admin_password = var.apache_admin_password
    oss_access_key_id     = var.access_key
    oss_access_key_secret = var.secret_key
    # Contenu du template index.html encodé en base64 pour éviter les
    # problèmes d'échappement lors de l'injection dans le script shell.
    # cloud-init le décode et remplace PLACEHOLDER_IP par l'IP réelle.
    index_html_b64        = base64encode(file("${path.module}/index.html.tpl"))
  }))

  tags = {
    project = "danstontube"
  }

  connection {
    type     = "ssh"
    user     = "root"
    password = self.password
    host     = self.public_ip
    timeout  = "5m"
  }

  provisioner "remote-exec" {
    inline = [
      "echo 'Attente de la fin de l installation (cloud-init)...'",
      "cloud-init status --wait"
    ]
  }
}

# ==========================================================
# Outputs
# ==========================================================

output "viewer_public_ip" {
  description = "IP publique de la VM viewer"
  value       = alicloud_instance.viewer.public_ip
}

output "oss_bucket_endpoint" {
  description = "Endpoint du bucket OSS"
  value       = "https://${alicloud_oss_bucket.dtt.bucket}.oss-${var.region}.aliyuncs.com"
}

output "viewer_url" {
  description = "URL de la page de visualisation"
  value       = "https://${alicloud_instance.viewer.public_ip}"
}

output "viewer_credentials" {
  description = "Credentials HTTP Basic"
  value       = "${var.apache_admin_user} / ${var.apache_admin_password}"
  sensitive   = true
}

# ==========================================================
# Intégration Ansible
# ==========================================================
resource "local_file" "ansible_vars" {
  filename = "../Ansible/group_vars/cloud.yml"
  content  = <<-EOT
---
# Ce fichier est généré AUTOMATIQUEMENT par Terraform.
# Il transmet les informations du Cloud (Alibaba) vers le pipeline local (Ansible).

dtt_oss_bucket_name: "${alicloud_oss_bucket.dtt.bucket}"
dtt_oss_endpoint: "https://oss-${var.region}.aliyuncs.com"
EOT
}

