"""
Module to retrieve application-specific configuration values.
Combines AWS SSM Parameter Store (for Secrets/ELK) and .env (for Mongo).
"""

import os
import json
import boto3
from botocore.exceptions import NoCredentialsError, BotoCoreError, ClientError

# === 1. READ ENVIRONMENT ===
ENV = os.getenv("ASPNETCORE_ENVIRONMENT")
print(ENV) #Defaulting to Dev if not set

# === 2. DEFINE KEYS ===
class Jett:
    """
    Container for AWS SSM parameter keys.
    """
    # Keys requested in prompt
    MODEL_KEY = f"/v1/kv/data/{ENV}/jett/visa/llm/model"
    print(MODEL_KEY)
    ELK_KEY = f"/v1/kv/data/{ENV}/jett/visa/apm/elk_config"

# === 3. AWS CREDENTIALS (SET MANUALLY) ===
AWS_ACCESS_KEY_ID = ""
AWS_SECRET_ACCESS_KEY = ""
AWS_REGION = "ap-south-1"

if any("<" in value for value in (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION)):
    raise EnvironmentError("Update AWS credentials (AWS_ACCESS_KEY_ID/SECRET/REGION) in config/jett_config.py before running.")

# === 4. INITIALIZE AWS ===
try:
    ssm = boto3.client(
        "ssm",
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
        region_name=AWS_REGION,
        )
except (NoCredentialsError, BotoCoreError) as e:
    # For local testing without AWS, we might want to log a warning or handle gracefully
    # But adhering to the reference structure, we raise error or rely on env vars if AWS fails
    print(f"Warning: Failed to initialize AWS SSM client: {e}")
    ssm = None

# === 5. HELPER FUNCTION ===
def _get_value(key: str, default=None):
    """Retrieve a parameter value from AWS SSM or Env fallback."""
    if ssm:
        try:
            resp = ssm.get_parameter(Name=key, WithDecryption=True)
            return resp["Parameter"]["Value"]
        except ClientError:
            pass # Fall through to return default
        except Exception as e:
            raise RuntimeError(f"Unexpected error fetching {key}: {e}")
    return default

# === 6. FETCH VALUES ===
# 1. Mongo URI configured manually (edit this value as needed)
MONGO_URI = "mongodb+srv://sarvesh1997:Parthi2025@cluster0.zodiqdj.mongodb.net/?appName=Cluster0"
if "<" in MONGO_URI:
    raise EnvironmentError("Update MONGO_URI in config/jett_config.py with your connection string.")

# 2. Model ID (Try SSM, fallback to hardcoded if testing locally without AWS)
MODEL_ID = _get_value(Jett.MODEL_KEY) 

# 3. ELK Config (Try SSM, fallback to env var for local dev)
ELK_CONFIG_RAW = _get_value(Jett.ELK_KEY)
# LOCAL_ELK_CONFIG = os.getenv("ELK_CONFIG")

# === 7. ELASTIC CONFIG BOOTSTRAP ===
def get_elastic_config():
    """
    Retrieve and parse ELK (Elastic APM) configuration as a dictionary.
    """
    elk_config_raw = ELK_CONFIG_RAW or _get_value(Jett.ELK_KEY)
    if not elk_config_raw:
        raise ValueError("ELK config missing")

    try:
        return json.loads(elk_config_raw)
    except json.JSONDecodeError:
        raise ValueError("ELK config is not valid JSON")

elastic_config = get_elastic_config()