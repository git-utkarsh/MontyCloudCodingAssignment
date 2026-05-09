import os
import json
import pytest
import boto3
from moto import mock_s3, mock_dynamodb

@pytest.fixture(scope='function')
def aws_credentials():
    """Mocked AWS Credentials for moto."""
    os.environ['AWS_ACCESS_KEY_ID'] = 'testing'
    os.environ['AWS_SECRET_ACCESS_KEY'] = 'testing'
    os.environ['AWS_SECURITY_TOKEN'] = 'testing'
    os.environ['AWS_SESSION_TOKEN'] = 'testing'
    os.environ['AWS_DEFAULT_REGION'] = 'us-east-1'
    os.environ['TABLE_NAME'] = 'test-table'
    os.environ['BUCKET_NAME'] = 'test-bucket'
    
    # Ensure LOCALSTACK_HOSTNAME is not set so boto3 uses standard endpoints intercepted by moto
    if 'LOCALSTACK_HOSTNAME' in os.environ:
        del os.environ['LOCALSTACK_HOSTNAME']

@pytest.fixture(scope='function')
def s3_setup(aws_credentials):
    with mock_s3():
        s3 = boto3.client('s3', region_name='us-east-1')
        s3.create_bucket(Bucket='test-bucket')
        yield s3

@pytest.fixture(scope='function')
def dynamodb_setup(aws_credentials):
    with mock_dynamodb():
        dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
        dynamodb.create_table(
            TableName='test-table',
            KeySchema=[
                {'AttributeName': 'PK', 'KeyType': 'HASH'},
                {'AttributeName': 'SK', 'KeyType': 'RANGE'}
            ],
            AttributeDefinitions=[
                {'AttributeName': 'PK', 'AttributeType': 'S'},
                {'AttributeName': 'SK', 'AttributeType': 'S'}
            ],
            BillingMode='PAY_PER_REQUEST'
        )
        yield dynamodb

@pytest.fixture(scope='function')
def api_module(s3_setup, dynamodb_setup):
    """
    Import the api module AFTER setting up the environment variables
    and mocking so that the module-level clients are properly mocked.
    """
    import importlib
    from src import api
    importlib.reload(api)
    return api

def test_upload_image_success(api_module):
    event = {
        'resource': '/images',
        'httpMethod': 'POST',
        'body': json.dumps({
            'user_id': 'user123',
            'filename': 'photo.jpg',
            'tags': ['vacation', 'summer']
        })
    }
    response = api_module.handler(event, None)
    assert response['statusCode'] == 201
    body = json.loads(response['body'])
    assert 'image_id' in body
    assert 'upload_url' in body
    assert 'photo.jpg' in body['upload_url']

def test_upload_image_missing_user_id(api_module):
    event = {
        'resource': '/images',
        'httpMethod': 'POST',
        'body': json.dumps({
            'filename': 'photo.jpg'
        })
    }
    response = api_module.handler(event, None)
    assert response['statusCode'] == 400
    body = json.loads(response['body'])
    assert 'user_id' in body['error']

def test_list_images_success(api_module):
    # Setup: Add an item directly via handler
    api_module.handler({
        'resource': '/images',
        'httpMethod': 'POST',
        'body': json.dumps({'user_id': 'user123', 'filename': 'p1.jpg'})
    }, None)
    
    event = {
        'resource': '/images',
        'httpMethod': 'GET',
        'queryStringParameters': {'user_id': 'user123'}
    }
    response = api_module.handler(event, None)
    assert response['statusCode'] == 200
    body = json.loads(response['body'])
    assert len(body['images']) == 1
    assert body['images'][0]['filename'] == 'p1.jpg'

def test_get_image_success(api_module):
    # Setup
    res = api_module.handler({
        'resource': '/images',
        'httpMethod': 'POST',
        'body': json.dumps({'user_id': 'user123', 'filename': 'p1.jpg'})
    }, None)
    image_id = json.loads(res['body'])['image_id']
    
    event = {
        'resource': '/images/{image_id}',
        'httpMethod': 'GET',
        'pathParameters': {'image_id': image_id},
        'queryStringParameters': {'user_id': 'user123'}
    }
    response = api_module.handler(event, None)
    assert response['statusCode'] == 200
    body = json.loads(response['body'])
    assert body['image_id'] == image_id
    assert 'download_url' in body

def test_delete_image_success(api_module):
    # Setup
    res = api_module.handler({
        'resource': '/images',
        'httpMethod': 'POST',
        'body': json.dumps({'user_id': 'user123', 'filename': 'p1.jpg'})
    }, None)
    image_id = json.loads(res['body'])['image_id']
    
    event = {
        'resource': '/images/{image_id}',
        'httpMethod': 'DELETE',
        'pathParameters': {'image_id': image_id},
        'queryStringParameters': {'user_id': 'user123'}
    }
    response = api_module.handler(event, None)
    assert response['statusCode'] == 200
    
    # Verify deletion
    get_event = {
        'resource': '/images/{image_id}',
        'httpMethod': 'GET',
        'pathParameters': {'image_id': image_id},
        'queryStringParameters': {'user_id': 'user123'}
    }
    get_res = api_module.handler(get_event, None)
    assert get_res['statusCode'] == 404
