# ==========================================================
# Variables : DansTonTube Cloud Infrastructure
# ==========================================================

variable "access_key" {
  description = "Alibaba Cloud Access Key ID"
  type        = string
  sensitive   = true
}

variable "secret_key" {
  description = "Alibaba Cloud Access Key Secret"
  type        = string
  sensitive   = true
}

variable "region" {
  description = "Région Alibaba Cloud"
  type        = string
  default     = "eu-west-1"
}

variable "bucket_name" {
  description = "Nom du bucket OSS"
  type        = string
  default     = "dans-ton-tube"
}

variable "ecs_password" {
  description = "Mot de passe root de la VM ECS"
  type        = string
  sensitive   = true
}

variable "ecs_instance_type" {
  description = "Type d'instance ECS"
  type        = string
  default     = "ecs.t6-c1m1.large"
}

variable "ecs_disk_size" {
  description = "Taille du disque système en Go"
  type        = number
  default     = 40
}

variable "apache_admin_user" {
  description = "Utilisateur HTTP Basic Auth (pas de valeur par défaut, pour éviter un login prévisible type 'admin')"
  type        = string
  sensitive   = true
}

variable "apache_admin_password" {
  description = "Mot de passe HTTP Basic Auth"
  type        = string
  sensitive   = true
}
