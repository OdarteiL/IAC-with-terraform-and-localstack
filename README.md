# Lab 03 — Infrastructure as Code with Terraform and LocalStack

Provision real AWS-compatible infrastructure locally using Terraform and LocalStack — no cloud account or billing required.

---

## Architecture

![Architecture](./architecture.png)

`tflocal` sends all Terraform API calls to LocalStack running in Docker on `localhost:4566`. Terraform state is stored remotely in a LocalStack S3 bucket, with DynamoDB providing state locking.

---

## Prerequisites

| Tool | Purpose |
|------|---------|
| Docker | Runs LocalStack as a container |
| Terraform | Infrastructure as Code engine |
| AWS CLI | Interact with LocalStack |
| `tflocal` | Terraform wrapper that auto-points to LocalStack |
| `awslocal` | AWS CLI wrapper for LocalStack |

Install Python wrappers:
```bash
pipx install terraform-local awscli-local
```

Add LocalStack hostname resolution (required for `tflocal`):
```bash
echo "127.0.0.1 localhost.localstack.cloud s3.localhost.localstack.cloud" | sudo tee -a /etc/hosts
```

---

## Project Structure

```
.
├── main.tf               # Provider, VPC module, S3, IAM, Lambda module
├── variables.tf          # All configurable values
├── outputs.tf            # Output values
├── backend.tf            # S3 remote state + DynamoDB locking
├── docker-compose.yml    # LocalStack container
├── modules/
│   ├── vpc/main.tf       # VPC + public subnet
│   └── lambda/main.tf    # Lambda function + zip packaging
├── lambda_src/
│   └── handler.py        # Lambda function code
├── generate_diagram.py   # Architecture diagram generator
├── architecture.png      # Generated architecture diagram
├── guide.md              # Step-by-step lab guide
└── TROUBLESHOOTING.md    # Errors encountered and fixes applied
```

---

## Quick Start

**1. Start LocalStack**
```bash
docker compose up -d
```

**2. Bootstrap remote state resources**
```bash
awslocal s3 mb s3://tf-state-bucket
awslocal dynamodb create-table \
  --table-name tf-state-lock \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST
```

**3. Deploy**
```bash
tflocal init
tflocal apply -auto-approve
```

**4. Verify**
```bash
awslocal s3 ls                    # S3 buckets
awslocal ec2 describe-vpcs        # VPC
awslocal lambda list-functions    # Lambda
awslocal lambda invoke \
  --function-name my-function \
  --payload '{}' \
  response.json && cat response.json
```

**5. Tear down**
```bash
tflocal destroy -auto-approve
docker compose down
```

---

## Key Concepts

| Concept | What it does |
|---------|-------------|
| `provider` endpoints | Redirects Terraform API calls to LocalStack |
| Remote state (S3) | Stores `terraform.tfstate` centrally |
| State locking (DynamoDB) | Prevents concurrent `apply` runs corrupting state |
| Modules | Reusable, parameterised resource groups |
| `tflocal` | Wrapper that auto-configures LocalStack endpoints |
| `archive_file` | Packages Lambda code into a zip during plan/apply |

---

## Troubleshooting

See [TROUBLESHOOTING.md](./TROUBLESHOOTING.md) for documented errors and fixes encountered during this lab.

---

## Screenshots

### VPC Created
![VPC Created](./screenshots/vpc_created.png)

### S3 Bucket Created
![S3 Created](./screenshots/s3_created.png)

### Lambda Created
![Lambda Created](./screenshots/lambda_created.png)

### Lambda Invoked
![Lambda Invoke](./screenshots/lambda_invoke.png)

### State Stored in S3
![State in S3](./screenshots/state_stored_in_s3.png)
