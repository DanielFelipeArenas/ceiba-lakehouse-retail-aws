variable "proyecto" {
  type = string
}

variable "api_role_arn" {
  description = "Existing Lambda execution role from the security module."
  type        = string
}

variable "neon_secret_arn" {
  description = "Existing read-only Neon secret ARN (not its value)."
  type        = string
}

variable "lambda_zip_path" {
  description = "Path to the Linux-compatible Lambda deployment ZIP."
  type        = string
}

variable "allowed_origins" {
  description = "Exact frontend origins allowed by CORS. No wildcard."
  type        = list(string)

  validation {
    condition = length(var.allowed_origins) > 0 && alltrue([
      for origin in var.allowed_origins : can(regex("^(https://[^/*?# ]+|http://localhost(:[0-9]+)?)$", origin))
    ])
    error_message = "Use exact HTTPS origins or http://localhost[:port], without a trailing slash or wildcard."
  }
}

variable "data_settings" {
  description = "Non-secret, verified dataset readiness and schedule configuration."
  type        = map(string)
  default     = {}

  validation {
    condition = alltrue([
      for key in keys(var.data_settings) : contains([
        "SALES_DATA_VERIFIED", "SALES_COVERAGE_START", "SALES_COVERAGE_END",
        "TARGET_DATA_VERIFIED", "PAYMENT_DATA_VERIFIED", "BRAND_DATA_VERIFIED",
        "CATALOG_DATA_VERIFIED", "SCHEDULE_DATA_VERIFIED", "SCHEDULE_SNAPSHOT_DATE",
        "STORE_ACTIVE_STATUS", "STORE_CLOSED_STATUS", "SCHEDULE_WEEKDAY_CONVENTION"
      ], key)
    ])
    error_message = "Only supported non-secret readiness settings may be supplied."
  }

  validation {
    condition = alltrue([
      for key, value in var.data_settings : endswith(key, "_VERIFIED") ? contains(["true", "false"], value) : true
    ])
    error_message = "Verification flags must be strings: true or false."
  }
}
