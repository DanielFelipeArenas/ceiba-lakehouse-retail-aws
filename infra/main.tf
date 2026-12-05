module "observability" {
  source       = "./modules/observability"
  proyecto     = var.proyecto
  alert_emails = var.alert_emails
}

import {
  to = aws_s3_bucket.ceibaproject
  id = "ceibaproject"
}

import {
  to = aws_s3_bucket_public_access_block.ceibaproject
  id = "ceibaproject"
}

resource "aws_s3_bucket" "ceibaproject" {
  bucket        = "ceibaproject"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "ceibaproject" {
  bucket                  = aws_s3_bucket.ceibaproject.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
module "security" {
  source     = "./modules/security"
  proyecto   = var.proyecto
  region     = var.region
  bucket_arn = aws_s3_bucket.ceibaproject.arn
}

module "catalog" {
  source                = "./modules/catalog"
  proyecto              = var.proyecto
  bucket_name           = aws_s3_bucket.ceibaproject.bucket
  glue_role_arn         = module.security.glue_role_arn
  analytics_snapshot_id = var.analytics_snapshot_id
}



module "orchestration" {
  source       = "./modules/orchestration"
  proyecto     = var.proyecto
  sfn_role_arn = module.security.sfn_role_arn
  etl_jobs     = module.etl.job_names
}

module "etl" {
  source           = "./modules/etl"
  proyecto         = var.proyecto
  bucket_name      = aws_s3_bucket.ceibaproject.bucket
  glue_role_arn    = module.security.glue_role_arn
  artifact_prefix  = var.etl_artifact_prefix
  hmac_secret_name = "${var.proyecto}/hmac-documento"
  dw_secret_name   = "${var.proyecto}/neon-dw"
}

module "api_gateway" {
  source       = "./modules/api_gateway"
  proyecto     = var.proyecto
  api_role_arn = module.security.api_role_arn
}
