#!/usr/bin/env python3
import os
import aws_cdk as cdk
from aws_cdk import (
    Stack,
    aws_dynamodb as dynamodb,
    aws_s3 as s3,
    aws_lambda as _lambda,
    aws_apigateway as apigw,
    RemovalPolicy,
)
from constructs import Construct

class InstagramCloneStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # 1. DynamoDB Table (Single-Table Design)
        table = dynamodb.Table(
            self, "InstagramDataTable",
            table_name="InstagramData",
            partition_key=dynamodb.Attribute(name="PK", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="SK", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY
        )

        # 2. S3 Bucket for Images
        bucket = s3.Bucket(
            self, "InstagramImagesBucket",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True
        )

        # 3. Lambda Function
        api_handler = _lambda.Function(
            self, "ApiHandler",
            runtime=_lambda.Runtime.PYTHON_3_9,
            code=_lambda.Code.from_asset("src"),
            handler="api.handler",
            environment={
                "TABLE_NAME": table.table_name,
                "BUCKET_NAME": bucket.bucket_name,
            }
        )

        # Grant permissions to Lambda
        table.grant_read_write_data(api_handler)
        bucket.grant_read_write(api_handler)

        # 4. API Gateway
        api = apigw.LambdaRestApi(
            self, "InstagramApi",
            handler=api_handler,
            proxy=False
        )

        # Define API Resources: /images
        images = api.root.add_resource("images")
        images.add_method("POST") # Upload (presigned URL)
        images.add_method("GET")  # List

        # /images/{image_id}
        image = images.add_resource("{image_id}")
        image.add_method("GET")    # View/Download (presigned URL)
        image.add_method("DELETE") # Delete


app = cdk.App()
InstagramCloneStack(app, "InstagramCloneStack")
app.synth()
