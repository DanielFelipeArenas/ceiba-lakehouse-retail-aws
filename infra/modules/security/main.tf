data "aws_caller_identity" "actual" {}

locals {
  cuenta = data.aws_caller_identity.actual.account_id

  permisos_s3 = [
    {
      Effect   = "Allow"
      Action   = ["s3:ListBucket", "s3:GetBucketLocation"]
      Resource = var.bucket_arn
    },
    {
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
      Resource = "${var.bucket_arn}/*"
    }
  ]
}

# ---------- Secretos (sin valor; se cargan a mano) ----------

resource "aws_secretsmanager_secret" "neon_origen" {
  name                    = "${var.proyecto}/neon-origen"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret" "neon_dw" {
  name                    = "${var.proyecto}/neon-dw"
  recovery_window_in_days = 0
}

# ---------- Rol de Glue ----------

resource "aws_iam_role" "glue" {
  name = "${var.proyecto}-glue"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "glue.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "glue_servicio" {
  role       = aws_iam_role.glue.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSGlueServiceRole"
}

resource "aws_iam_role_policy" "glue" {
  name = "${var.proyecto}-glue-acceso"
  role = aws_iam_role.glue.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(local.permisos_s3, [{
      Effect = "Allow"
      Action = ["secretsmanager:GetSecretValue"]
      Resource = [
        aws_secretsmanager_secret.neon_origen.arn,
        aws_secretsmanager_secret.neon_dw.arn,
        aws_secretsmanager_secret.hmac_documento.arn
      ]
    }])
  })
}

# ---------- Rol de Lambda ----------

resource "aws_iam_role" "lambda" {
  name = "${var.proyecto}-lambda"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_basico" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "lambda" {
  name = "${var.proyecto}-lambda-acceso"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(local.permisos_s3, [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = aws_secretsmanager_secret.neon_dw.arn
    }])
  })
}

# ---------- Rol de Step Functions ----------

resource "aws_iam_role" "sfn" {
  name = "${var.proyecto}-stepfunctions"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "states.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "sfn" {
  name = "${var.proyecto}-sfn-acceso"
  role = aws_iam_role.sfn.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["glue:StartJobRun", "glue:GetJobRun", "glue:GetJobRuns", "glue:BatchStopJobRun"]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["lambda:InvokeFunction"]
        Resource = "arn:aws:lambda:${var.region}:${local.cuenta}:function:${var.proyecto}-*"
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query"]
        Resource = "arn:aws:dynamodb:${var.region}:${local.cuenta}:table/etl_control"
      }
    ]
  })
}

resource "aws_secretsmanager_secret" "hmac_documento" {
  name                    = "${var.proyecto}/hmac-documento"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret" "neon_dw_lectura" {
  name                    = "${var.proyecto}/neon-dw-lectura"
  recovery_window_in_days = 0
}

resource "aws_iam_role" "api" {
  name = "${var.proyecto}-api"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "api_basico" {
  role       = aws_iam_role.api.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "api" {
  name = "${var.proyecto}-api-acceso"
  role = aws_iam_role.api.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = aws_secretsmanager_secret.neon_dw_lectura.arn
    }]
  })
}