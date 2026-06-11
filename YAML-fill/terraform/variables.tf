variable "aws_region" {
  description = "AWS region for all resources."
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment (production | staging)."
  type        = string
  default     = "production"

  validation {
    condition     = contains(["production", "staging"], var.environment)
    error_message = "environment must be 'production' or 'staging'."
  }
}

variable "domain_name" {
  description = "Primary domain name for the application (e.g. yaml.example.com)."
  type        = string
}

variable "route53_zone_id" {
  description = "Route 53 hosted zone ID for var.domain_name."
  type        = string
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC."
  type        = string
  default     = "10.0.0.0/16"
}

variable "public_subnet_cidrs" {
  description = "CIDR blocks for public subnets (one per AZ)."
  type        = list(string)
  default     = ["10.0.1.0/24", "10.0.2.0/24"]
}

variable "private_subnet_cidrs" {
  description = "CIDR blocks for private subnets (one per AZ)."
  type        = list(string)
  default     = ["10.0.11.0/24", "10.0.12.0/24"]
}

variable "availability_zones" {
  description = "Availability zones to use."
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "backend_image" {
  description = "Full ECR image URI for the backend container."
  type        = string
}

variable "frontend_image" {
  description = "Full ECR image URI for the frontend container."
  type        = string
}

variable "task_cpu" {
  description = "CPU units for the ECS task (1 vCPU = 1024)."
  type        = number
  default     = 512
}

variable "task_memory" {
  description = "Memory (MB) for the ECS task."
  type        = number
  default     = 1024
}

variable "desired_count" {
  description = "Desired number of ECS tasks."
  type        = number
  default     = 2
}

variable "min_capacity" {
  description = "Minimum task count for auto-scaling."
  type        = number
  default     = 1
}

variable "max_capacity" {
  description = "Maximum task count for auto-scaling."
  type        = number
  default     = 10
}

variable "log_retention_days" {
  description = "CloudWatch log retention in days."
  type        = number
  default     = 30
}

variable "openai_model" {
  description = "OpenAI model identifier passed to the backend task."
  type        = string
  default     = "gpt-4o-mini"
}
