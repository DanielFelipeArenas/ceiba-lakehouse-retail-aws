variable "proyecto" {
  type = string
}

variable "alert_emails" {
  type = list(string)
}

variable "topes_usd" {
  type    = list(number)
  default = [10, 20]
}