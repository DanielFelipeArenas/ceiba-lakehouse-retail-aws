
variable "proyecto" {
  type = string
}

variable "api_role_arn" {
  description = "Existing Lambda execution role."
  type        = string
}

variable "neon_secret_arn" {
  description = "Existing read-only Neon secret ARN."
  type        = string
}

variable "lambda_zip_path" {
  description = "Path to the Lambda deployment ZIP."
  type        = string
}

variable "api_id" {
  description = "Existing HTTP API Gateway ID."
  type        = string
}

variable "api_execution_arn" {
  description = "Existing API Gateway execution ARN."
  type        = string
}

variable "data_settings" {
  description = "Non-secret verified dataset settings."
  type        = map(string)
  default     = {}

  validation {
    condition = alltrue([
      for key in keys(var.data_settings) : contains([
        "SALES_DATA_VERIFIED",
        "SALES_COVERAGE_START",
        "SALES_COVERAGE_END",
        "TARGET_DATA_VERIFIED",
        "PAYMENT_DATA_VERIFIED",
        "BRAND_DATA_VERIFIED",
        "CATALOG_DATA_VERIFIED",
        "SCHEDULE_DATA_VERIFIED",
        "SCHEDULE_SNAPSHOT_DATE",
        "STORE_ACTIVE_STATUS",
        "STORE_CLOSED_STATUS",
        "SCHEDULE_WEEKDAY_CONVENTION"
      ], key)
    ])

    error_message = "Only supported non-secret readiness settings may be supplied."
  }

  validation {
    condition = alltrue([
      for key, value in var.data_settings :
      endswith(key, "_VERIFIED")
      ? contains(["true", "false"], value)
      : true
    ])

    error_message = "Verification flags must be strings: true or false."
  }
}
