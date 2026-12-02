resource "aws_dynamodb_table" "etl_control" {
  name         = "etl_control"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "lote_id"

  attribute {
    name = "lote_id"
    type = "S"
  }
}
resource "aws_sfn_state_machine" "pipeline_retail" {
  name     = "pipeline_retail"
  role_arn = var.sfn_role_arn

  definition = jsonencode({
    Comment = "Registra el lote, lo carga a bronze y lo marca como completado"
    StartAt = "RegistrarLote"
    States = {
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

      ToBronze = {
        Type     = "Task"
        Resource = "arn:aws:states:::glue:startJobRun.sync"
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
        ResultPath = "$.glue_result"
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
        Next = "MarcarCompletado"
      }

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