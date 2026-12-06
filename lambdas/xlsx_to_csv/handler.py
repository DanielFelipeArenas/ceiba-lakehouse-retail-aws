"""Direct-invocation Lambda. Default to dry-run; never overwrite an existing CSV."""
import hashlib
import logging
import os
from pathlib import PurePosixPath

import boto3
from botocore.exceptions import ClientError
from converter import CATALOGOS, convert_xlsx

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
MAX_BYTES = 10 * 1024 * 1024


def prefix(value):
    parts = value.strip("/").split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("Prefijo S3 inválido")
    return "/".join(parts)


def read_object(s3, bucket, key):
    response = s3.get_object(Bucket=bucket, Key=key)
    body = response["Body"]
    try:
        if response.get("ContentLength", 0) > MAX_BYTES:
            raise ValueError("Objeto supera el límite de 10 MiB")
        data = body.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("Objeto supera el límite de 10 MiB")
        return data
    finally:
        body.close()


def publish(s3, bucket, key, content):
    try:
        s3.put_object(Bucket=bucket, Key=key, Body=content,
                      ContentType="text/csv; charset=utf-8", IfNoneMatch="*")
        return "created"
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code")
        if code not in ("PreconditionFailed", "412"):
            raise
        if read_object(s3, bucket, key) == content:
            return "unchanged"
        raise ValueError("El CSV destino existe con contenido diferente; no se sobrescribe") from None


def lambda_handler(event, context):
    if not isinstance(event, dict) or set(event) - {"catalog", "dry_run"}:
        raise ValueError("Evento inválido")
    name = event.get("catalog")
    if not isinstance(name, str) or name not in CATALOGOS:
        raise ValueError("Catálogo no permitido")
    dry_run = event.get("dry_run", True)
    if not isinstance(dry_run, bool):
        raise ValueError("dry_run debe ser booleano")
    bucket = os.environ["CATALOG_BUCKET"]
    source_prefix = prefix(os.environ["CATALOG_SOURCE_PREFIX"])
    destination_prefix = prefix(os.environ["CATALOG_DESTINATION_PREFIX"])
    layout = os.environ.get("CATALOG_DESTINATION_LAYOUT", "flat")
    if layout not in ("flat", "by_schema"):
        raise ValueError("CATALOG_DESTINATION_LAYOUT inválido")
    stem = PurePosixPath(name).stem
    source_key = f"{source_prefix}/{name}"
    relative_key = f"{stem}.csv" if layout == "flat" else f"{stem}/{stem}.csv"
    destination_key = f"{destination_prefix}/{relative_key}"
    s3 = boto3.client("s3")
    try:
        content, summary = convert_xlsx(name, read_object(s3, bucket, source_key))
        status = "validated" if dry_run else publish(s3, bucket, destination_key, content)
    except Exception as exc:
        logger.error("conversion_failed catalogo=%s error_type=%s", name, type(exc).__name__)
        raise
    logger.info("conversion_completed catalogo=%s status=%s", name, status)
    return {
        "catalog": name, "status": status, "dry_run": dry_run,
        "source": f"s3://{bucket}/{source_key}",
        "destination": f"s3://{bucket}/{destination_key}",
        "sha256": hashlib.sha256(content).hexdigest(), **summary,
    }
