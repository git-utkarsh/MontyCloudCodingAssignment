import json
import os
import uuid
import boto3
from botocore.exceptions import ClientError
from botocore.config import Config
from datetime import datetime
from boto3.dynamodb.conditions import Key, Attr

# Read environment variables injected by CDK
TABLE_NAME = os.environ.get("TABLE_NAME")
BUCKET_NAME = os.environ.get("BUCKET_NAME")
LOCALSTACK_HOSTNAME = os.environ.get("LOCALSTACK_HOSTNAME")

def get_aws_clients():
    """
    Initializes boto3 clients for S3 and DynamoDB.
    Supports localstack endpoint overriding.
    """
    endpoint_url = None
    if LOCALSTACK_HOSTNAME:
        endpoint_url = f"http://{LOCALSTACK_HOSTNAME}:4566"
    elif os.environ.get("AWS_ENDPOINT_URL"):
        endpoint_url = os.environ.get("AWS_ENDPOINT_URL")
    
    # Configure signature_version='s3v4' for pre-signed URLs
    s3_config = Config(signature_version='s3v4')
    
    s3 = boto3.client('s3', endpoint_url=endpoint_url, config=s3_config)
    dynamodb = boto3.resource('dynamodb', endpoint_url=endpoint_url)
    
    return s3, dynamodb

# Initialize clients at the module level for performance/reuse
s3_client, dynamodb_resource = get_aws_clients()
table = dynamodb_resource.Table(TABLE_NAME)

def build_response(status_code, body):
    """Utility to format standard API Gateway responses with CORS."""
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "OPTIONS,POST,GET,DELETE",
            "Access-Control-Allow-Headers": "Content-Type,Authorization"
        },
        "body": json.dumps(body)
    }

def upload_image(event):
    """
    POST /images
    Generates metadata and returns an S3 presigned URL for upload.
    """
    try:
        body = json.loads(event.get('body', '{}'))
        user_id = body.get('user_id')
        filename = body.get('filename')
        tags = body.get('tags', [])
        content_type = body.get('content_type', 'image/jpeg')
        
        if not user_id or not filename:
            return build_response(400, {"error": "user_id and filename are required in the request body."})
            
        image_id = str(uuid.uuid4())
        s3_key = f"images/{user_id}/{image_id}-{filename}"
        timestamp = datetime.utcnow().isoformat()
        
        item = {
            'PK': f"USER#{user_id}",
            'SK': f"IMAGE#{image_id}",
            'image_id': image_id,
            'user_id': user_id,
            'filename': filename,
            'tags': tags,
            'content_type': content_type,
            's3_key': s3_key,
            'created_at': timestamp
        }
        
        # Save metadata to DynamoDB
        table.put_item(Item=item)
        
        # Generate presigned URL for upload
        presigned_url = s3_client.generate_presigned_url(
            'put_object',
            Params={
                'Bucket': BUCKET_NAME,
                'Key': s3_key,
                'ContentType': content_type
            },
            ExpiresIn=3600  # Valid for 1 hour
        )
        
        return build_response(201, {
            "message": "Image metadata created. Use the upload_url to upload the file.",
            "image_id": image_id,
            "upload_url": presigned_url,
            "item": item
        })
        
    except json.JSONDecodeError:
        return build_response(400, {"error": "Invalid JSON payload."})
    except ClientError as e:
        print(f"AWS ClientError in upload_image: {str(e)}")
        return build_response(500, {"error": "Failed to interact with AWS services."})
    except Exception as e:
        print(f"Unexpected Error in upload_image: {str(e)}")
        return build_response(500, {"error": "Internal server error."})

def list_images(event):
    """
    GET /images?user_id=...&tag=...
    Lists images for a specific user, optionally filtered by tag.
    """
    try:
        query_params = event.get('queryStringParameters') or {}
        user_id = query_params.get('user_id')
        tag = query_params.get('tag')
        
        if not user_id:
            return build_response(400, {"error": "user_id query parameter is required."})
            
        pk = f"USER#{user_id}"
        
        # Base query configuration using PK
        query_kwargs = {
            "KeyConditionExpression": Key('PK').eq(pk) & Key('SK').begins_with('IMAGE#')
        }
        
        # Optional filter by tag
        if tag:
            query_kwargs["FilterExpression"] = Attr('tags').contains(tag)
            
        response = table.query(**query_kwargs)
        items = response.get('Items', [])
        
        return build_response(200, {"images": items})
        
    except ClientError as e:
        print(f"AWS ClientError in list_images: {str(e)}")
        return build_response(500, {"error": "Failed to query the database."})
    except Exception as e:
        print(f"Unexpected Error in list_images: {str(e)}")
        return build_response(500, {"error": "Internal server error."})

def get_image(event):
    """
    GET /images/{image_id}?user_id=...
    Returns metadata and an S3 presigned URL for downloading the image.
    """
    try:
        path_params = event.get('pathParameters') or {}
        image_id = path_params.get('image_id')
        
        query_params = event.get('queryStringParameters') or {}
        user_id = query_params.get('user_id')
        
        if not user_id:
            return build_response(400, {"error": "user_id query parameter is required to identify the image."})
            
        # Retrieve metadata
        response = table.get_item(
            Key={
                'PK': f"USER#{user_id}",
                'SK': f"IMAGE#{image_id}"
            }
        )
        
        item = response.get('Item')
        if not item:
            return build_response(404, {"error": "Image not found."})
            
        # Generate presigned URL for download
        presigned_url = s3_client.generate_presigned_url(
            'get_object',
            Params={
                'Bucket': BUCKET_NAME,
                'Key': item['s3_key']
            },
            ExpiresIn=3600
        )
        
        item['download_url'] = presigned_url
        return build_response(200, item)
        
    except ClientError as e:
        print(f"AWS ClientError in get_image: {str(e)}")
        return build_response(500, {"error": "Failed to retrieve the image."})
    except Exception as e:
        print(f"Unexpected Error in get_image: {str(e)}")
        return build_response(500, {"error": "Internal server error."})

def delete_image(event):
    """
    DELETE /images/{image_id}?user_id=...
    Deletes the object from S3 and the metadata from DynamoDB.
    """
    try:
        path_params = event.get('pathParameters') or {}
        image_id = path_params.get('image_id')
        
        query_params = event.get('queryStringParameters') or {}
        user_id = query_params.get('user_id')
        
        if not user_id:
            return build_response(400, {"error": "user_id query parameter is required."})
            
        # Step 1: Retrieve item to get the S3 key
        response = table.get_item(
            Key={
                'PK': f"USER#{user_id}",
                'SK': f"IMAGE#{image_id}"
            }
        )
        item = response.get('Item')
        
        if not item:
            return build_response(404, {"error": "Image not found."})
            
        # Step 2: Delete from S3
        s3_client.delete_object(
            Bucket=BUCKET_NAME,
            Key=item['s3_key']
        )
        
        # Step 3: Delete from DynamoDB
        table.delete_item(
            Key={
                'PK': f"USER#{user_id}",
                'SK': f"IMAGE#{image_id}"
            }
        )
        
        return build_response(200, {"message": "Image and metadata deleted successfully."})
        
    except ClientError as e:
        print(f"AWS ClientError in delete_image: {str(e)}")
        return build_response(500, {"error": "Failed to delete the image from AWS services."})
    except Exception as e:
        print(f"Unexpected Error in delete_image: {str(e)}")
        return build_response(500, {"error": "Internal server error."})

def handler(event, context):
    """
    Main Lambda entry point acting as a router.
    """
    # Uncomment to debug the incoming event
    # print("Received event:", json.dumps(event))
    
    resource = event.get('resource')
    http_method = event.get('httpMethod')
    
    # Route matching
    if resource == '/images' and http_method == 'POST':
        return upload_image(event)
    elif resource == '/images' and http_method == 'GET':
        return list_images(event)
    elif resource == '/images/{image_id}' and http_method == 'GET':
        return get_image(event)
    elif resource == '/images/{image_id}' and http_method == 'DELETE':
        return delete_image(event)
        
    # Catch-all for unsupported routes
    return build_response(404, {"error": f"Route not found: {http_method} {resource}"})
