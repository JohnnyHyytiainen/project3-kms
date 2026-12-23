
# variables.tf
# Personliga värden saknar default, plan STOPPAR om ett saknas.
# Allt annat har ett default som fungerar.

# ===== PERSONLIGT - sätts i terraform.tfvars =====

variable "subscription_id" {
  description = "Azure prenumeration: az account show --query id -o tsv"
  type        = string
}

variable "suffix" {
  description = "Initialer. Gör registrets namn UNIKT i hela Azure."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{2,6}$", var.suffix))
    error_message = "Suffix ska vara 2-6 små bokstäver eller siffror, exempel: \"jh\"."
  }
}

variable "app_env" {
  description = "Värdena ur .env. Varje app får bara de nycklar den behöver."
  type        = map(string)
  sensitive   = true
}

# ===== DELAT - defaultvärdena fungerar =====

variable "location" {
  description = "Azure-region. Byt region om student acc inte tillåter den här just nu."
  type        = string
  default     = "polandcentral"
}

variable "resource_group_name" {
  description = "Resursgruppen som äger allt annat."
  type        = string
  default     = "rg-kms"
}

variable "image_tag" {
  description = "Taggen på imagen. Höjs (v2, v3) för att bygga och driftsätta om efter en kodändring."
  type        = string
  default     = "v1"
}

variable "postgres_location" {
  description = "Regionen för Postgres-servern. Byts när den vanliga regionen saknar kapacitet."
  type        = string
  default     = "polandcentral"
}

variable "postgres_sku" {
  description = "Storleken på Postgres-servern. B1ms ingår i studentkontots gratismängd."
  type        = string
  default     = "B_Standard_B1ms"
}
