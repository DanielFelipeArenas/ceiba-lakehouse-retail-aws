variable "proyecto" {
  type = string
}
variable "sfn_role_arn" {
  type = string
}

variable "glue_job_bronze" {
  type    = string
  default = "ceiba-landing-to-bronze"
}