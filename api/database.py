import json
import os

import boto3
import psycopg
from psycopg.rows import dict_row
from psycopg import IsolationLevel

def get_database_url():
    secret_arn = os.environ["NEON_SECRET_ARN"]

    client = boto3.client("secretsmanager")

    response = client.get_secret_value(
        SecretId=secret_arn
    )

    secret = json.loads(response["SecretString"])

    return secret["database_url"]


def get_connection():
    connection = psycopg.connect(
        get_database_url(),
        sslmode="require",
        connect_timeout=5,
        row_factory=dict_row
    )

    connection.read_only = True

    connection.isolation_level = IsolationLevel.REPEATABLE_READ

    return connection