# MontyCloud Instagram-like Image API

This project implements the service layer for an image upload and storage module, designed for an Instagram-like application. Built entirely with a Serverless Architecture on AWS, it handles highly concurrent traffic efficiently while keeping cloud costs optimal.

## Architecture Overview

* **Infrastructure as Code**: The infrastructure is defined using **AWS CDK v2 (Python)**, enabling clean, repeatable deployments.
* **Database**: Amazon DynamoDB using **Single-Table Design**. Partition Key (`PK`=`USER#<id>`) and Sort Key (`SK`=`IMAGE#<id>`).
* **Storage**: Amazon S3 is used for storing the raw image files.
* **Compute / API**: AWS API Gateway routes traffic to a Python 3.9 Lambda Function acting as the core router/controller.
* **Upload Flow Strategy**: The API implements a highly scalable **Two-Step Pre-signed URL approach**:
  1. The client calls `POST /images` with metadata. The Lambda saves the metadata and generates a secure, short-lived `s3:PutObject` Pre-signed URL.
  2. The client uploads the image directly to S3, bypassing Lambda's 6MB payload limit and API Gateway's 10MB limit.

## Prerequisites

Ensure you have the following tools installed on your local machine:
* [Docker](https://docs.docker.com/get-docker/) & Docker Compose
* [Python 3.9+](https://www.python.org/downloads/)
* [Node.js](https://nodejs.org/) (Required for CDK)
* [AWS CLI](https://aws.amazon.com/cli/)
* `aws-cdk` and `aws-cdk-local`:
  ```bash
  npm install -g aws-cdk aws-cdk-local
  ```

## Local Setup & Deployment

We use [LocalStack](https://localstack.cloud/) to simulate the AWS Cloud environment locally.

### 1. Start LocalStack
Run LocalStack using Docker Compose:
```bash
docker-compose up -d
```
*LocalStack should now be running on `http://localhost:4566`.*

### 2. Install Python Dependencies
Create a virtual environment and install the required packages:
```bash
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### 3. Deploy the CDK Application
Bootstrap and deploy the infrastructure to LocalStack:
```bash
cdklocal bootstrap
cdklocal deploy
```
*Note the API Gateway Endpoint URL generated in the terminal output (e.g., `https://<api-id>.execute-api.localhost.localstack.cloud:4566/prod/`).*

## API Usage Examples

Replace `http://<API_URL>` in the commands below with your actual LocalStack API Gateway URL.

### 1. Upload an Image
This creates the metadata and returns an S3 upload URL.
```bash
curl -X POST http://<API_URL>/images \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "user123",
    "filename": "sunset.jpg",
    "tags": ["nature", "sunset"],
    "content_type": "image/jpeg"
  }'
```
*Response will contain an `upload_url`. Perform a `PUT` request directly to that URL with your binary file to complete the upload.*

### 2. List Images
```bash
curl -X GET "http://<API_URL>/images?user_id=user123&tag=nature"
```

### 3. View/Download Image
```bash
curl -X GET "http://<API_URL>/images/<IMAGE_ID>?user_id=user123"
```
*Response will contain a `download_url` valid for 1 hour.*

### 4. Delete Image
```bash
curl -X DELETE "http://<API_URL>/images/<IMAGE_ID>?user_id=user123"
```

## Running Tests

Unit tests are written using `pytest` and mock AWS services using `moto`.

```bash
pytest tests/ -v
```
