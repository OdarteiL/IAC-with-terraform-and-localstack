variable "role_arn" {}
variable "function_name" {}

data "archive_file" "zip" {
  type        = "zip"
  source_file = "${path.module}/../../lambda_src/handler.py"
  output_path = "${path.module}/../../lambda_src/handler.zip"
}

resource "aws_lambda_function" "this" {
  function_name    = var.function_name
  role             = var.role_arn
  handler          = "handler.handler"
  runtime          = "python3.11"
  filename         = data.archive_file.zip.output_path
  source_code_hash = data.archive_file.zip.output_base64sha256
}
