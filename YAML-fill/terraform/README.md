# AWS Deployment Guide — YAML Validator

This directory contains Terraform configurations to deploy YAML Validator on
AWS using ECS Fargate, ECR, an Application Load Balancer, and Route 53.

---

## Prerequisites

| Tool | Version |
|------|---------|
| [Terraform](https://developer.hashicorp.com/terraform/install) | ≥ 1.7 |
| [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) | ≥ 2 |
| [Docker](https://docs.docker.com/get-docker/) | ≥ 24 |
| An AWS account with administrator access | — |
| A registered domain name with a Route 53 hosted zone | — |

---

## Step 1 — Create the Terraform state backend

Before running `terraform init`, create the S3 bucket and DynamoDB table used
for remote state storage.

```bash
# Create S3 bucket (replace <YOUR-ACCOUNT-ID> and region as needed)
aws s3api create-bucket \
  --bucket yaml-validator-tfstate \
  --region us-east-1

aws s3api put-bucket-versioning \
  --bucket yaml-validator-tfstate \
  --versioning-configuration Status=Enabled

aws s3api put-bucket-encryption \
  --bucket yaml-validator-tfstate \
  --server-side-encryption-configuration \
    '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'

# Create DynamoDB table for state locking
aws dynamodb create-table \
  --table-name yaml-validator-tfstate-lock \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region us-east-1
```

---

## Step 2 — Store the OpenAI API key in SSM Parameter Store

```bash
aws ssm put-parameter \
  --name "/yaml-validator/OPENAI_API_KEY" \
  --value "sk-your-openai-api-key-here" \
  --type SecureString \
  --region us-east-1
```

---

## Step 3 — Create a `terraform.tfvars` file

```hcl
aws_region      = "us-east-1"
environment     = "production"
domain_name     = "yaml.yourdomain.com"
route53_zone_id = "Z1234567890EXAMPLE"

# Use placeholder values here — CI/CD will supply real image URIs at deploy time.
backend_image  = "placeholder"
frontend_image = "placeholder"
```

> **Note:** `terraform.tfvars` is listed in `.gitignore` — never commit it.

---

## Step 4 — Initialise and apply

```bash
cd terraform

terraform init
terraform plan -out=tfplan
terraform apply tfplan
```

Terraform will create:
- VPC, subnets, Internet Gateway, NAT Gateway
- Security groups for ALB and ECS
- ECR repositories (backend + frontend)
- ECS cluster, task definition, and service
- Application Load Balancer with HTTPS listener
- ACM certificate (DNS-validated automatically)
- Route 53 A record

---

## Step 5 — Push Docker images to ECR

```bash
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
AWS_REGION=us-east-1
ECR_REGISTRY="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

# Authenticate Docker to ECR
aws ecr get-login-password --region $AWS_REGION \
  | docker login --username AWS --password-stdin $ECR_REGISTRY

# Build and push backend
docker build -t $ECR_REGISTRY/yaml-validator-backend:latest ./backend
docker push $ECR_REGISTRY/yaml-validator-backend:latest

# Build and push frontend
docker build -t $ECR_REGISTRY/yaml-validator-frontend:latest ./web
docker push $ECR_REGISTRY/yaml-validator-frontend:latest
```

---

## Step 6 — Update the ECS service

```bash
# Force ECS to pull the new images and restart tasks
aws ecs update-service \
  --cluster yaml-validator-production \
  --service yaml-validator-service \
  --force-new-deployment \
  --region us-east-1
```

---

## Step 7 — Configure GitHub Secrets for CI/CD

Add these secrets to your GitHub repository under **Settings → Secrets → Actions**:

| Secret | Value |
|--------|-------|
| `AWS_ACCESS_KEY_ID` | IAM user access key with ECR + ECS permissions |
| `AWS_SECRET_ACCESS_KEY` | Corresponding secret key |
| `AWS_REGION` | `us-east-1` |
| `ECR_REGISTRY` | `<account-id>.dkr.ecr.us-east-1.amazonaws.com` |

After this, every push to `main` will automatically:

1. Run tests and lint
2. Build Docker images
3. Push to ECR
4. Force a new ECS deployment

---

## IAM Policy for the CI/CD User

Create an IAM user with this minimal policy for the GitHub Actions deployment:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ecr:GetAuthorizationToken",
        "ecr:BatchCheckLayerAvailability",
        "ecr:GetDownloadUrlForLayer",
        "ecr:BatchGetImage",
        "ecr:PutImage",
        "ecr:InitiateLayerUpload",
        "ecr:UploadLayerPart",
        "ecr:CompleteLayerUpload"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "ecs:DescribeTaskDefinition",
        "ecs:RegisterTaskDefinition",
        "ecs:UpdateService",
        "ecs:DescribeServices",
        "ecs:DescribeClusters"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": "iam:PassRole",
      "Resource": [
        "arn:aws:iam::*:role/yaml-validator-*"
      ]
    }
  ]
}
```

---

## Useful Commands

```bash
# View running ECS tasks
aws ecs list-tasks --cluster yaml-validator-production

# Tail CloudWatch logs (requires awslogs CLI or CloudWatch console)
aws logs tail /ecs/yaml-validator-production --follow

# Force a new deployment manually
aws ecs update-service \
  --cluster yaml-validator-production \
  --service yaml-validator-service \
  --force-new-deployment

# Destroy all resources (use with caution!)
terraform destroy
```

---

## Cost Estimate

| Resource | Approximate monthly cost (us-east-1) |
|----------|--------------------------------------|
| ECS Fargate (0.25 vCPU / 0.5 GB, 2 tasks) | ~$15 |
| ALB | ~$20 |
| NAT Gateway | ~$32 |
| ECR (first 500 MB free) | ~$0 |
| Route 53 hosted zone | ~$0.50 |
| CloudWatch Logs | ~$0.50 |
| **Total** | **~$68 / month** |

> Costs vary by region and usage. Use [AWS Pricing Calculator](https://calculator.aws) for exact estimates.

---

## Teardown

```bash
cd terraform
terraform destroy
```

Then delete the S3 state bucket and DynamoDB table if they are no longer needed.
