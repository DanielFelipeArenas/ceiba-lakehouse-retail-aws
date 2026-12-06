# Lambda de conversion de catalogos. No configura eventos automaticos.
variable "xlsx_to_csv_source_prefix" {
  description = "Prefijo S3 de los catalogos XLSX originales."
  type        = string
  default     = "landing/catalogos"

  validation {
    condition     = can(regex("^[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*$", var.xlsx_to_csv_source_prefix))
    error_message = "Use un prefijo sin barras iniciales o finales ni comodines."
  }
}

variable "xlsx_to_csv_destination_prefix" {
  description = "Prefijo S3 de los catalogos CSV generados."
  type        = string
  default     = "landing/catalogos/csv"

  validation {
    condition     = can(regex("^[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*$", var.xlsx_to_csv_destination_prefix))
    error_message = "Use un prefijo sin barras iniciales o finales ni comodines."
  }
}

variable "xlsx_to_csv_destination_layout" {
  description = "flat conserva las rutas actuales; by_schema usa una carpeta por catalogo."
  type        = string
  default     = "flat"

  validation {
    condition     = contains(["flat", "by_schema"], var.xlsx_to_csv_destination_layout)
    error_message = "El formato debe ser flat o by_schema."
  }
}

locals {
  xlsx_to_csv_name = "${var.proyecto}-xlsx-to-csv"
  xlsx_to_csv_zip  = "${path.root}/../lambdas/xlsx_to_csv/build/xlsx_to_csv.zip"

  xlsx_to_csv_catalogs = ["divipola_geografia", "festivos_colombia", "metas_venta"]

  xlsx_to_csv_source_arns = [
    for catalog in local.xlsx_to_csv_catalogs :
    "${aws_s3_bucket.ceibaproject.arn}/${var.xlsx_to_csv_source_prefix}/${catalog}.xlsx"
  ]

  xlsx_to_csv_destination_arns = [
    for catalog in local.xlsx_to_csv_catalogs :
    "${aws_s3_bucket.ceibaproject.arn}/${var.xlsx_to_csv_destination_prefix}/${var.xlsx_to_csv_destination_layout == "by_schema" ? "${catalog}/${catalog}.csv" : "${catalog}.csv"}"
  ]
}

resource "aws_iam_role" "xlsx_to_csv" {
  name = local.xlsx_to_csv_name

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_cloudwatch_log_group" "xlsx_to_csv" {
  name              = "/aws/lambda/${local.xlsx_to_csv_name}"
  retention_in_days = 7
}

resource "aws_iam_role_policy" "xlsx_to_csv" {
  name = "${local.xlsx_to_csv_name}-acceso"
  role = aws_iam_role.xlsx_to_csv.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = concat(local.xlsx_to_csv_source_arns, local.xlsx_to_csv_destination_arns)
      },
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject"]
        Resource = local.xlsx_to_csv_destination_arns
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.xlsx_to_csv.arn}:*"
      }
    ]
  })
}

resource "aws_lambda_function" "xlsx_to_csv" {
  function_name    = local.xlsx_to_csv_name
  description      = "Convierte y valida catalogos XLSX a CSV sin sobrescribir archivos existentes."
  role             = aws_iam_role.xlsx_to_csv.arn
  runtime          = "python3.12"
  handler          = "handler.lambda_handler"
  architectures    = ["x86_64"]
  memory_size      = 256
  timeout          = 60
  filename         = local.xlsx_to_csv_zip
  source_code_hash = filebase64sha256(local.xlsx_to_csv_zip)

  environment {
    variables = {
      CATALOG_BUCKET             = aws_s3_bucket.ceibaproject.bucket
      CATALOG_SOURCE_PREFIX      = var.xlsx_to_csv_source_prefix
      CATALOG_DESTINATION_PREFIX = var.xlsx_to_csv_destination_prefix
      CATALOG_DESTINATION_LAYOUT = var.xlsx_to_csv_destination_layout
    }
  }

  depends_on = [aws_iam_role_policy.xlsx_to_csv]
}

output "xlsx_to_csv_function_name" {
  description = "Nombre de la Lambda de conversion de catalogos."
  value       = aws_lambda_function.xlsx_to_csv.function_name
}
