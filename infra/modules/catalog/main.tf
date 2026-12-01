locals {
  capas = ["landing", "bronze", "bronze_v2", "silver", "gold"]
}

resource "aws_glue_catalog_database" "capa" {
  for_each    = toset(local.capas)
  name        = each.key
  description = "Capa ${each.key} del lakehouse ${var.proyecto}"
}

# Sin horario: se ejecuta a mano y solo cuando hay archivos nuevos
resource "aws_glue_crawler" "landing" {
  name          = "${var.proyecto}-landing"
  database_name = aws_glue_catalog_database.capa["landing"].name
  role          = var.glue_role_arn

  s3_target {
    path       = "s3://${var.bucket_name}/landing/"
    exclusions = ["**.pgdump", "**.xlsx"]
  }
}