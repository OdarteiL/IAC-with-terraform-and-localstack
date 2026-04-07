# Terraform + LocalStack: Full AWS Simulation on Your Laptop

## Why This Matters

Terraform is the standard tool for defining cloud infrastructure as code. LocalStack runs a real AWS-compatible API locally — so you can deploy VPCs, S3 buckets, Lambda functions, IAM roles, and more without a cloud account or any billing.

---

## Prerequisites

Install the following:

```bash
# Docker (LocalStack runs as a container)
docker --version

# Terraform
terraform -version

# AWS CLI (to interact with LocalStack)
aws --version

# tflocal (Terraform wrapper that auto-points to LocalStack)
pip install terraform-local

# awslocal (AWS CLI wrapper for LocalStack)
pip install awscli-local
```

---

## Step 1 — Start LocalStack

Create a `docker-compose.yml` file in your project root:

```yaml
# docker-compose.yml
services:
  localstack:
    image: localstack/localstack
    ports:
      - "4566:4566"
    environment:
      - SERVICES=s3,ec2,lambda,iam,dynamodb,sts
```

Then start it:

```bash
docker compose up -d
```

**What's happening:**
- `ports: 4566:4566` — maps LocalStack's single gateway port to your machine
- `SERVICES` — tells LocalStack which AWS services to emulate
- All AWS API calls to `http://localhost:4566` are intercepted and handled locally

Verify it's running:

```bash
awslocal s3 ls  # should return empty (no buckets yet)
```

---

## Step 2 — Project Structure

```
.
├── main.tf
├── variables.tf
├── outputs.tf
├── backend.tf
├── modules/
│   ├── vpc/
│   │   └── main.tf
│   └── lambda/
│       └── main.tf
└── lambda_src/
    └── handler.py
```

---

## Step 3 — Configure the AWS Provider for LocalStack

Terraform needs to know to send API calls to LocalStack instead of real AWS.

```hcl
# main.tf
provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true

  endpoints {
    s3       = "http://localhost:4566"
    ec2      = "http://localhost:4566"
    iam      = "http://localhost:4566"
    lambda   = "http://localhost:4566"
    dynamodb = "http://localhost:4566"
    sts      = "http://localhost:4566"
  }
}
```

**Logic:** LocalStack accepts any `access_key`/`secret_key` — it doesn't validate credentials. The `endpoints` block overrides where Terraform sends each service's API calls.

---

## Step 4 — Remote State with S3 + DynamoDB Locking

In real teams, Terraform state is stored remotely so everyone shares the same view of infrastructure. DynamoDB provides a lock so two people can't run `terraform apply` at the same time.

First, create the S3 bucket and DynamoDB table manually (bootstrap step):

```bash
awslocal s3 mb s3://tf-state-bucket
awslocal dynamodb create-table \
  --table-name tf-state-lock \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST
```

Verify the bootstrap resources were created:

```bash
awslocal s3 ls                      # should show tf-state-bucket
awslocal dynamodb list-tables       # should show tf-state-lock
```

Now configure Terraform to use them:

```hcl
# backend.tf
terraform {
  backend "s3" {
    bucket         = "tf-state-bucket"
    key            = "terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "tf-state-lock"
    access_key     = "test"
    secret_key     = "test"
    endpoint       = "http://localhost:4566"
    skip_credentials_validation = true
    skip_metadata_api_check     = true
    force_path_style            = true
  }
}
```

**Logic:**
- `key` = the path inside the S3 bucket where state is saved
- `dynamodb_table` = the table used for locking; Terraform writes a lock record before applying and deletes it after
- `force_path_style` = required for LocalStack's S3 URL format

---

## Step 5 — VPC Module

Modules are reusable, self-contained Terraform configurations. This is how you avoid copy-pasting the same resource blocks across projects.

```hcl
# modules/vpc/main.tf
variable "cidr_block" {}
variable "name" {}

resource "aws_vpc" "this" {
  cidr_block = var.cidr_block
  tags       = { Name = var.name }
}

resource "aws_subnet" "public" {
  vpc_id            = aws_vpc.this.id
  cidr_block        = cidrsubnet(var.cidr_block, 8, 1)
  availability_zone = "us-east-1a"
  tags              = { Name = "${var.name}-public" }
}

output "vpc_id"    { value = aws_vpc.this.id }
output "subnet_id" { value = aws_subnet.public.id }
```

**Logic:**
- `cidrsubnet(var.cidr_block, 8, 1)` — automatically carves a `/24` subnet out of the VPC's CIDR block. No manual math needed.
- Outputs expose values so the root module (or other modules) can reference them.

---

## Step 6 — S3 Bucket + IAM Role

```hcl
# main.tf (continued)
module "vpc" {
  source     = "./modules/vpc"
  cidr_block = "10.0.0.0/16"
  name       = "dev-vpc"
}

resource "aws_s3_bucket" "app" {
  bucket = "my-app-bucket-local"
}

resource "aws_iam_role" "lambda_exec" {
  name = "lambda-exec-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda_exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}
```

**Logic:**
- The IAM role's `assume_role_policy` defines *who* can use this role — here, the Lambda service.
- `jsonencode()` keeps the policy inline without needing a separate JSON file.

---

## Step 7 — Lambda Module

```python
# lambda_src/handler.py
def handler(event, context):
    return {"statusCode": 200, "body": "Hello from LocalStack Lambda!"}
```

```hcl
# modules/lambda/main.tf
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
```

Call it from root:

```hcl
# main.tf (continued)
module "lambda" {
  source        = "./modules/lambda"
  role_arn      = aws_iam_role.lambda_exec.arn
  function_name = "my-function"
}
```

**Logic:**
- `archive_file` data source zips your Python file automatically during `terraform plan/apply`
- `source_code_hash` forces Lambda to redeploy when the code changes

---

## Step 8 — Deploy Everything

```bash
# Initialize Terraform (downloads providers, configures backend)
tflocal init

# Preview what will be created
tflocal plan

# Apply — creates all resources in LocalStack
tflocal apply -auto-approve
```

**`tflocal` vs `terraform`:** `tflocal` is a thin wrapper that automatically injects the LocalStack endpoint overrides, so you don't need to repeat them in every command.

---

## Step 9 — Verify Resources

```bash
# Check S3 bucket was created
awslocal s3 ls

# Check VPC
awslocal ec2 describe-vpcs

# Check Lambda
awslocal lambda list-functions

# Invoke the Lambda function
awslocal lambda invoke \
  --function-name my-function \
  --payload '{}' \
  response.json && cat response.json

# Check state is stored in S3
awslocal s3 cp s3://tf-state-bucket/terraform.tfstate -
```

---

## Step 10 — Tear Down

```bash
tflocal destroy -auto-approve
docker compose down
```

---

## Key Concepts Summary

| Concept | What it does |
|---|---|
| `provider` endpoints | Redirects Terraform API calls to LocalStack |
| Remote state (S3) | Stores `terraform.tfstate` centrally, not on your laptop |
| State locking (DynamoDB) | Prevents concurrent `apply` runs from corrupting state |
| Modules | Reusable, parameterized resource groups |
| `tflocal` | Wrapper that auto-configures LocalStack endpoints |
| `archive_file` | Packages Lambda code into a zip during plan/apply |

---

## Further Reading

- [The Linux Command Line](https://linuxcommand.org/tlcl.php) by William Shotts (free online) — covers networking, files, processes
- [DNS and BIND](https://www.oreilly.com/library/view/dns-and-bind/0596100574/) — understanding DNS removes a huge class of mystery errors
- Read tool source code when env vars don't work: `cat $(which tflocal)`
- When debugging, read stack traces **bottom-up** — the root cause is almost always at the bottom

---

## What to Practice Next

- Add a second environment (staging) by reusing the same modules with different variable values
- Add an `aws_security_group` to the VPC module and attach it to a resource
- Store sensitive values in `terraform.tfvars` and add it to `.gitignore`
- Break the state lock manually and practice recovering with `terraform force-unlock`
