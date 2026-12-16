output "s3_bucket_name" {
  value       = var.deploy_foundation ? aws_s3_bucket.data[0].bucket : null
  description = "Encrypted data lake bucket, if deploy_foundation is enabled."
}

output "kinesis_stream_name" {
  value       = var.deploy_foundation ? aws_kinesis_stream.events[0].name : null
  description = "Event stream name, if deploy_foundation is enabled."
}

output "ecr_repository_url" {
  value       = var.deploy_foundation ? aws_ecr_repository.application[0].repository_url : null
  description = "Container repository URL, if deploy_foundation is enabled."
}
