variable "proyecto" {
  type = string
}

variable "api_role_arn" {
  type = string
}

variable "cors_origins" {
  type = list(string)
  default = [
    "http://localhost:3000",
    "https://ceiba-sales-dashboard.vercel.app"
  ]
}