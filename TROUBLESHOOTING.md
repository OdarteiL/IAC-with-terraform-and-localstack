# Troubleshooting Log

## Architecture Diagram

![Architecture](./architecture.png)

> To regenerate the diagram: `python3 generate_diagram.py`

---

This file documents the real errors encountered during this lab and exactly how each was resolved.

---

## Issue 1 — LocalStack Pro License Error

### What happened
Running `docker compose up -d` started a container that immediately exited with:
```
License activation failed!
No credentials were found in the environment.
```

### Why it happened
The system had previously pulled `localstack/localstack` which resolved to the **Pro** image. The Pro image requires a paid license token via `LOCALSTACK_AUTH_TOKEN`.

### Fix
Pin the image to a specific community version in `docker-compose.yml`:
```yaml
image: localstack/localstack:3.8
```
This guarantees the free, open-source image is used regardless of what's cached locally.

---

## Issue 2 — `tflocal init` DNS Resolution Failure

### What happened
Running `tflocal init` failed with:
```
Failed to resolve 's3.localhost.localstack.cloud' ([Errno -2] Name or service not known)
```

### Why it happened
`tflocal` is a Python wrapper around Terraform. Before handing off to Terraform, it uses its own internal boto3 S3 client to verify/create the backend bucket. It constructs the S3 endpoint as `s3.localhost.localstack.cloud:4566` (virtual-hosted style). This hostname is not a real public DNS entry — it only resolves if your system is configured to handle it.

Setting env vars like `S3_HOSTNAME_IMMUTABLE=1` or `LOCALSTACK_HOSTNAME=localhost` did **not** help because the hostname was hardcoded in the `tflocal` script's internal logic at that point in execution.

### Fix
Add the hostname to `/etc/hosts` so your system resolves it to `127.0.0.1` (loopback — where LocalStack is running):
```bash
echo "127.0.0.1 localhost.localstack.cloud s3.localhost.localstack.cloud" | sudo tee -a /etc/hosts
```

Both entries are needed:
- `localhost.localstack.cloud` — base domain used by `tflocal`
- `s3.localhost.localstack.cloud` — virtual-hosted S3 subdomain it constructs per bucket

### Verify
```bash
cat /etc/hosts | grep localstack
# Expected: 127.0.0.1 localhost.localstack.cloud s3.localhost.localstack.cloud
```

---

## Issue 3 — Lambda: "Docker not available"

### What happened
`tflocal apply` created the IAM role and VPC successfully but failed on the Lambda function:
```
waiting for Lambda Function (my-function) create: unexpected state 'Failed'
last error: InternalError: Error while creating lambda: Docker not available
```

### Why it happened
LocalStack uses Docker-in-Docker to spin up Lambda execution environments. The LocalStack container needs access to the host's Docker socket (`/var/run/docker.sock`) to do this. Without it, Lambda creation fails.

### Fix
Mount the Docker socket into the LocalStack container in `docker-compose.yml`:
```yaml
services:
  localstack:
    image: localstack/localstack:3.8
    ports:
      - "4566:4566"
    environment:
      - SERVICES=s3,ec2,lambda,iam,dynamodb,sts
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
```

After updating, restart LocalStack and recreate the bootstrap resources:
```bash
docker compose down && docker compose up -d
awslocal s3 mb s3://tf-state-bucket
awslocal dynamodb create-table \
  --table-name tf-state-lock \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST
```

---

## Issue 4 — S3 Bucket: MalformedXML Error

### What happened
`tflocal apply` failed on the `aws_s3_bucket` resource:
```
creating S3 Bucket (my-app-bucket-local): api error MalformedXML:
The XML you provided was not well-formed or did not validate against our published schema
```

### Why it happened
AWS provider **v6** changed how it sends the `CreateBucket` API call. It now always includes a `CreateBucketConfiguration` XML body (even for `us-east-1` where it was previously omitted). LocalStack **3.8** does not handle this new XML format and rejects it.

This is a **version incompatibility** between the Terraform AWS provider and LocalStack — not a bug in your code.

### Fix
Pin the AWS provider to v5 in `backend.tf`, which uses the older API format that LocalStack 3.8 understands:
```hcl
terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}
```

Then re-initialise to download the pinned version:
```bash
tflocal init -upgrade
```

### Key lesson
When you see `MalformedXML` from LocalStack on a standard resource like S3, suspect a **provider/LocalStack version mismatch** before assuming your config is wrong. Check the [LocalStack compatibility matrix](https://docs.localstack.cloud/references/coverage/) for supported API versions.

---

## Summary Table

| # | Error | Root Cause | Fix |
|---|-------|-----------|-----|
| 1 | License activation failed | Pro image pulled instead of community | Pin image to `localstack/localstack:3.8` |
| 2 | DNS resolution failed for `s3.localhost.localstack.cloud` | `tflocal` uses virtual-hosted S3 URLs internally | Add hostname to `/etc/hosts` → `127.0.0.1` |
| 3 | Lambda: Docker not available | Docker socket not mounted into LocalStack container | Add `/var/run/docker.sock` volume mount |
| 4 | S3: MalformedXML | AWS provider v6 sends XML format LocalStack 3.8 doesn't support | Pin AWS provider to `~> 5.0` |
