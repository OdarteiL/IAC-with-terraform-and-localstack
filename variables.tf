variable "region" {
  default = "us-east-1"
}

variable "localstack_endpoint" {
  default = "http://localhost:4566"
}

variable "vpc_cidr" {
  default = "10.0.0.0/16"
}

variable "vpc_name" {
  default = "dev-vpc"
}

variable "app_bucket_name" {
  default = "my-app-bucket-local"
}

variable "lambda_role_name" {
  default = "lambda-exec-role"
}

variable "lambda_function_name" {
  default = "my-function"
}

variable "state_bucket" {
  default = "tf-state-bucket"
}

variable "state_lock_table" {
  default = "tf-state-lock"
}
