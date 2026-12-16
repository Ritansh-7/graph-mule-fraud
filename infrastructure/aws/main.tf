locals {
  enabled      = var.deploy_foundation ? 1 : 0
  bucket_name  = "${var.project_name}-${var.environment}-${var.bucket_suffix}-data"
  name_prefix  = "${var.project_name}-${var.environment}"
  glue_db_name = replace("${var.project_name}_${var.environment}", "-", "_")
}

resource "aws_s3_bucket" "data" {
  count  = local.enabled
  bucket = local.bucket_name

  tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
}

resource "aws_s3_bucket_public_access_block" "data" {
  count                   = local.enabled
  bucket                  = aws_s3_bucket.data[0].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "data" {
  count  = local.enabled
  bucket = aws_s3_bucket.data[0].id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "data" {
  count  = local.enabled
  bucket = aws_s3_bucket.data[0].id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_kinesis_stream" "events" {
  count            = local.enabled
  name             = "${local.name_prefix}-events"
  retention_period = 24
  stream_mode_details {
    stream_mode = "ON_DEMAND"
  }
  encryption_type = "KMS"
  kms_key_id      = "alias/aws/kinesis"
  tags = {
    Project     = var.project_name
    Environment = var.environment
  }
}

resource "aws_glue_catalog_database" "catalog" {
  count = local.enabled
  name  = local.glue_db_name
}

resource "aws_athena_workgroup" "analytics" {
  count = local.enabled
  name  = "${local.name_prefix}-analytics"
  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true
    result_configuration {
      output_location = "s3://${aws_s3_bucket.data[0].bucket}/athena-results/"
      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
  tags = {
    Project     = var.project_name
    Environment = var.environment
  }
}

resource "aws_ecr_repository" "application" {
  count                = local.enabled
  name                 = local.name_prefix
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration {
    scan_on_push = true
  }
  encryption_configuration {
    encryption_type = "AES256"
  }
  tags = {
    Project     = var.project_name
    Environment = var.environment
  }
}

resource "aws_cloudwatch_log_group" "application" {
  count             = local.enabled
  name              = "/${var.project_name}/${var.environment}/application"
  retention_in_days = 30
  tags = {
    Project     = var.project_name
    Environment = var.environment
  }
}
