variable "proyecto" {
  type = string
}

variable "bucket_name" {
  type = string
}

variable "glue_role_arn" {
  type = string
}

variable "artifact_prefix" {
  type        = string
  description = "Prefijo versionado del bucket con to_silver.py, to_gold.py, load_serving.py y src.zip."
}

variable "hmac_secret_name" {
  type = string
}

variable "dw_secret_name" {
  type = string
}
