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