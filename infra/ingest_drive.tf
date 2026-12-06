# Ingesta manual desde Drive; no crea disparadores ni inicia Glue.
variable "ingest_drive_landing_prefix" {
  description = "Prefijo de un lote especifico dentro de landing."
  type        = string
  default     = "landing/lotes/lote_3"

  validation {
    condition     = can(regex("^landing/lotes/lote_[1-9][0-9]*$", var.ingest_drive_landing_prefix))
    error_message = "Use landing/lotes/lote_N, sin barra final ni comodines."
  }
}

variable "ingest_drive_max_file_bytes" {
  description = "Limite de descarga por archivo, expresado en bytes."
  type        = number
  default     = 104857600

  validation {
    condition = (
      var.ingest_drive_max_file_bytes > 0 &&
      var.ingest_drive_max_file_bytes <= 419430400 &&
      floor(var.ingest_drive_max_file_bytes) == var.ingest_drive_max_file_bytes
    )
    error_message = "El limite debe ser un entero positivo de hasta 400 MiB."
  }
}

locals {
  ingest_drive_name = "${var.proyecto}-ingest-drive"
  ingest_drive_zip  = "${path.root}/../lambdas/ingest_drive/build/ingest_drive.zip"
  ingest_drive_arn  = "${aws_s3_bucket.ceibaproject.arn}/${var.ingest_drive_landing_prefix}/*"
}

# Solo crea el contenedor. Cargar la credencial fuera de Terraform y Git.
resource "aws_secretsmanager_secret" "ingest_drive" {
  name                    = "${var.proyecto}/google-drive-ingest"
  description             = "Credencial de solo lectura para la ingesta de Google Drive."
  recovery_window_in_days = 0
}

resource "aws_iam_role" "ingest_drive" {
  name = local.ingest_drive_name

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_cloudwatch_log_group" "ingest_drive" {
  name              = "/aws/lambda/${local.ingest_drive_name}"
  retention_in_days = 7
}

resource "aws_iam_role_policy" "ingest_drive" {
  name = "${local.ingest_drive_name}-acceso"
  role = aws_iam_role.ingest_drive.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = aws_secretsmanager_secret.ingest_drive.arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject"]
        Resource = local.ingest_drive_arn
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.ingest_drive.arn}:*"
      }
    ]
  })
}

resource "aws_lambda_function" "ingest_drive" {
  function_name    = local.ingest_drive_name
  description      = "Descarga y valida un archivo de Drive y lo ingresa en Landing."
  role             = aws_iam_role.ingest_drive.arn
  runtime          = "python3.12"
  handler          = "handler.lambda_handler"
  architectures    = ["x86_64"]
  memory_size      = 512
  timeout          = 300
  filename         = local.ingest_drive_zip
  source_code_hash = filebase64sha256(local.ingest_drive_zip)

  ephemeral_storage {
    size = 512
  }

  environment {
    variables = {
      LANDING_BUCKET   = aws_s3_bucket.ceibaproject.bucket
      LANDING_PREFIX   = var.ingest_drive_landing_prefix
      DRIVE_SECRET_ARN = aws_secretsmanager_secret.ingest_drive.arn
      MAX_FILE_BYTES   = tostring(var.ingest_drive_max_file_bytes)
    }
  }

  depends_on = [aws_iam_role_policy.ingest_drive]
}

output "ingest_drive_function_name" {
  description = "Nombre de la funcion de ingesta desde Drive."
  value       = aws_lambda_function.ingest_drive.function_name
}

output "ingest_drive_secret_name" {
  description = "Nombre del secreto (no su valor)."
  value       = aws_secretsmanager_secret.ingest_drive.name
}
