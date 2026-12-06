resource "aws_dynamodb_table" "etl_control" {
  name         = "etl_control"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "lote_id"

  attribute {
    name = "lote_id"
    type = "S"
  }
}
locals {
  silver_uri = "States.Format('s3://{}/silver', $.bucket)"
  gold_uri   = "States.Format('s3://{}/gold', $.bucket)"
  glue_task = {
    Type       = "Task"
    Resource   = "arn:aws:states:::glue:startJobRun.sync"
    ResultPath = null
    Retry = [{
      ErrorEquals     = ["Glue.ConcurrentRunsExceededException"]
      IntervalSeconds = 60
      MaxAttempts     = 3
      BackoffRate     = 2
    }]
    Catch = [{
      ErrorEquals = ["States.ALL"]
      ResultPath  = "$.error"
      Next        = "MarcarFallido"
    }]
  }
}

resource "aws_sfn_state_machine" "pipeline_retail" {
  name     = "pipeline_retail"
  role_arn = var.sfn_role_arn

  definition = jsonencode({
    Comment = "Carga Bronze, Silver, Gold y Serving antes de completar el lote"
    StartAt = "ValidarCargaCompleta"
    States = {
      ValidarCargaCompleta = {
        Type = "Choice"
        Choices = [{
          And = [
            { Variable = "$.modo", IsPresent = true },
            { Variable = "$.modo", StringEquals = "completo" },
            { Variable = "$.fecha_corte", IsPresent = true },
            { Variable = "$.fecha_corte", IsString = true },
            { Variable = "$.fecha_corte", StringMatches = "*-*-*" }
          ]
          Next = "RegistrarLote"
        }]
        Default = "EntradaInvalida"
      }
      EntradaInvalida = {
        Type  = "Fail"
        Error = "EntradaInvalida"
        Cause = "La carga a Serving requiere modo completo y fecha_corte en formato AAAA-MM-DD."
      }
      RegistrarLote = {
        Type     = "Task"
        Resource = "arn:aws:states:::dynamodb:putItem"
        Parameters = {
          TableName = aws_dynamodb_table.etl_control.name
          Item = {
            lote_id = { "S.$" = "$.batch_id" }
            estado  = { S = "EN_PROCESO" }
            inicio  = { "S.$" = "$$.State.EnteredTime" }
          }
          ConditionExpression       = "attribute_not_exists(lote_id) OR estado = :fallido"
          ExpressionAttributeValues = { ":fallido" = { S = "FALLIDO" } }
        }
        ResultPath = null
        Catch = [{
          ErrorEquals = ["DynamoDB.ConditionalCheckFailedException"]
          Next        = "LoteYaProcesado"
        }]
        Next = "ToBronze"
      }

      LoteYaProcesado = {
        Type = "Succeed"
      }

      ToBronze = merge(local.glue_task, {
        Parameters = {
          JobName = var.glue_job_bronze
          Arguments = {
            "--bucket.$"         = "$.bucket"
            "--database.$"       = "$.database"
            "--batch_id.$"       = "$.batch_id"
            "--landing_prefix.$" = "$.landing_prefix"
            "--bronze_prefix.$"  = "$.bronze_prefix"
            "--config_uri.$"     = "$.config_uri"
            "--aws_region.$"     = "$.aws_region"
            "--modo.$"           = "$.modo"
            "--read_mode.$"      = "$.read_mode"
          }
        }
        Next = "FijarInstantanea"
      })

      FijarInstantanea = {
        Type = "Pass"
        Parameters = {
          "snapshot_at.$" = "$$.State.EnteredTime"
        }
        ResultPath = "$.publicacion"
        Next       = "ToSilver"
      }


      ToSilver = merge(local.glue_task, {
        Parameters = {
          JobName = var.etl_jobs.to_silver
          Arguments = {
            "--bronze-database.$"  = "$.database"
            "--output.$"           = local.silver_uri
            "--fecha-referencia.$" = "$.fecha_corte"
            "--publication-id.$"   = "$$.Execution.Name"
            "--snapshot-at.$"      = "$.publicacion.snapshot_at"
          }
        }
        Next = "ToGold"
      })
      ToGold = merge(local.glue_task, {
        Parameters = {
          JobName = var.etl_jobs.to_gold
          Arguments = {
            "--silver.$"         = local.silver_uri
            "--output.$"         = local.gold_uri
            "--fecha-corte.$"    = "$.fecha_corte"
            "--publication-id.$" = "$$.Execution.Name"
          }
        }
        Next = "LoadServing"
      })
      LoadServing = merge(local.glue_task, {
        Parameters = {
          JobName = var.etl_jobs.load_serving
          Arguments = {
            "--gold.$"           = local.gold_uri
            "--publication-id.$" = "$$.Execution.Name"
          }
        }
        Next = "MarcarCompletado"
      })

      MarcarCompletado = {
        Type     = "Task"
        Resource = "arn:aws:states:::dynamodb:updateItem"
        Parameters = {
          TableName        = aws_dynamodb_table.etl_control.name
          Key              = { lote_id = { "S.$" = "$.batch_id" } }
          UpdateExpression = "SET estado = :e, fin = :f"
          ExpressionAttributeValues = {
            ":e" = { S = "COMPLETADO" }
            ":f" = { "S.$" = "$$.State.EnteredTime" }
          }
        }
        End = true
      }

      MarcarFallido = {
        Type     = "Task"
        Resource = "arn:aws:states:::dynamodb:updateItem"
        Parameters = {
          TableName        = aws_dynamodb_table.etl_control.name
          Key              = { lote_id = { "S.$" = "$.batch_id" } }
          UpdateExpression = "SET estado = :e, fin = :f"
          ExpressionAttributeValues = {
            ":e" = { S = "FALLIDO" }
            ":f" = { "S.$" = "$$.State.EnteredTime" }
          }
        }
        ResultPath = null
        Next       = "PipelineFallo"
      }

      PipelineFallo = {
        Type  = "Fail"
        Error = "PipelineFallo"
        Cause = "Un paso del pipeline fallo, revisa la ejecucion"
      }
    }
  })
}
