output "glue_role_arn" {
  value = aws_iam_role.glue.arn
}

output "lambda_role_arn" {
  value = aws_iam_role.lambda.arn
}

output "sfn_role_arn" {
  value = aws_iam_role.sfn.arn
}

output "secret_neon_origen_arn" {
  value = aws_secretsmanager_secret.neon_origen.arn
}

output "secret_neon_dw_arn" {
  value = aws_secretsmanager_secret.neon_dw.arn
}

output "api_role_arn" {
  value = aws_iam_role.api.arn
}

output "secret_neon_dw_lectura_arn" {
  value = aws_secretsmanager_secret.neon_dw_lectura.arn
}