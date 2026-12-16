variable "aws_region" {
  description = "AWS region selected after data-residency and cost review."
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  type    = string
  default = "fraud-platform"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "bucket_suffix" {
  description = "Account-specific suffix to make the S3 bucket globally unique."
  type        = string
  default     = "replace-me"
}

variable "deploy_foundation" {
  description = "Explicit opt-in for billable AWS foundation resources."
  type        = bool
  default     = false
}
