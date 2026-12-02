variable "region" {
  type    = string
  default = "us-east-2"
}

variable "proyecto" {
  type    = string
  default = "ceiba"
}

variable "alert_emails" {
  type = list(string)
}
variable "etl_artifact_prefix" {
  type        = string
  description = "Prefijo S3 de la entrega ETL publicada, por ejemplo artifacts/glue/releases/<commit>."
  validation {
    condition     = length(trim(var.etl_artifact_prefix, "/ ")) > 0 && !strcontains(var.etl_artifact_prefix, "://")
    error_message = "Indique el prefijo de la entrega dentro del bucket."
  }
}
