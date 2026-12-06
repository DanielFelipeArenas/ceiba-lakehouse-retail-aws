"""Copy one original Drive file into a configured S3 landing prefix."""
import base64
import hashlib
import json
import logging
import os
import re
import tempfile
from pathlib import PurePosixPath

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

SCOPE = 'https://www.googleapis.com/auth/drive.readonly'
DRIVE_FILES = 'https://www.googleapis.com/drive/v3/files/'
EXTENSIONS = {'.csv', '.json', '.jsonl', '.parquet'}


def validate_event(event):
    if not isinstance(event, dict):
        raise ValueError('El evento debe ser un objeto JSON')
    if set(event) - {'file_id', 'filename', 'dry_run', 'resource_key'}:
        raise ValueError('Campos desconocidos en el evento')
    file_id = event.get('file_id')
    filename = event.get('filename')
    dry_run = event.get('dry_run', True)
    resource_key = event.get('resource_key')
    if not isinstance(file_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}', file_id):
        raise ValueError('file_id de Drive invalido')
    if not isinstance(filename, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,199}', filename):
        raise ValueError('filename debe ser un nombre de archivo simple')
    if '..' in filename or PurePosixPath(filename).suffix.lower() not in EXTENSIONS:
        raise ValueError('Extension o nombre no soportado')
    if type(dry_run) is not bool:
        raise ValueError('dry_run debe ser booleano')
    if resource_key is not None and (
        not isinstance(resource_key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}', resource_key)
    ):
        raise ValueError('resource_key invalida')
    return file_id, filename, dry_run, resource_key


def settings():
    bucket = os.environ['LANDING_BUCKET']
    prefix = os.environ['LANDING_PREFIX'].rstrip('/')
    secret = os.environ['DRIVE_SECRET_ARN']
    maximum = int(os.environ.get('MAX_FILE_BYTES', str(100 * 1024 * 1024)))
    if not re.fullmatch(r'landing/lotes/lote_[1-9][0-9]*', prefix):
        raise ValueError('LANDING_PREFIX debe apuntar a un lote especifico')
    if not bucket or not secret or not 0 < maximum <= 400 * 1024 * 1024:
        raise ValueError('Configuracion invalida')
    return bucket, prefix, secret, maximum


def drive_session(secrets, secret_id):
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account

    info = json.loads(secrets.get_secret_value(SecretId=secret_id)['SecretString'])
    credentials = service_account.Credentials.from_service_account_info(info, scopes=[SCOPE])
    return AuthorizedSession(credentials)


def download(drive, file_id, resource_key, destination, maximum):
    url = DRIVE_FILES + file_id
    headers = {'X-Goog-Drive-Resource-Keys': f'{file_id}/{resource_key}'} if resource_key else {}
    with drive.get(url, params={
        'fields': 'id,name,mimeType,size,md5Checksum,trashed,capabilities(canDownload)',
        'supportsAllDrives': 'true',
    }, headers=headers, timeout=(10, 30)) as response:
        response.raise_for_status()
        metadata = response.json()
    if metadata.get('trashed') or not metadata.get('capabilities', {}).get('canDownload'):
        raise ValueError('Archivo no descargable')
    if metadata.get('mimeType', '').startswith('application/vnd.google-apps.'):
        raise ValueError('Se requiere un archivo original, no un documento nativo de Google')
    if PurePosixPath(metadata.get('name', '')).suffix.lower() not in EXTENSIONS:
        raise ValueError('Extension de origen no soportada')
    size = int(metadata['size'])
    if not 0 < size <= maximum:
        raise ValueError('Tamano de archivo fuera del limite')
    sha = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    count = 0
    with drive.get(url, params={'alt': 'media', 'supportsAllDrives': 'true'},
                   headers=headers, stream=True, timeout=(10, 60)) as response:
        response.raise_for_status()
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            if not chunk:
                continue
            count += len(chunk)
            if count > maximum or count > size:
                raise ValueError('Descarga excede el tamano anunciado')
            sha.update(chunk)
            md5.update(chunk)
            destination.write(chunk)
    if count != size or (metadata.get('md5Checksum') and md5.hexdigest() != metadata['md5Checksum']):
        raise ValueError('Integridad de descarga incorrecta')
    destination.seek(0)
    return count, sha.hexdigest(), metadata['name']


def store(s3, bucket, key, data, size, sha):
    checksum = base64.b64encode(bytes.fromhex(sha)).decode('ascii')
    try:
        s3.put_object(Bucket=bucket, Key=key, Body=data, ContentLength=size,
                      ChecksumSHA256=checksum, Metadata={'sha256': sha},
                      IfNoneMatch='*', ContentType='application/octet-stream')
        return 'uploaded'
    except Exception as exc:
        status = getattr(exc, 'response', {}).get('ResponseMetadata', {}).get('HTTPStatusCode')
        if status != 412:
            raise
        # Never overwrite. Accept only existing objects with matching verified checksum.
        old = s3.head_object(Bucket=bucket, Key=key, ChecksumMode='ENABLED')
        if old.get('ContentLength') == size and old.get('ChecksumSHA256') == checksum:
            return 'already_exists'
        raise ValueError('Conflicto: existe un objeto sin checksum coincidente; no se sobrescribio') from None


def ingest(event, drive, s3, bucket, prefix, maximum):
    file_id, filename, dry_run, resource_key = validate_event(event)
    key = f'{prefix}/{filename}'
    # The original content is written unchanged; schema interpretation belongs to Bronze.
    with tempfile.TemporaryFile() as data:
        size, sha, original_name = download(drive, file_id, resource_key, data, maximum)
        if PurePosixPath(original_name).suffix.lower() != PurePosixPath(filename).suffix.lower():
            raise ValueError('La extension de destino debe coincidir con la de origen')
        status = 'validated' if dry_run else store(s3, bucket, key, data, size, sha)
    logger.info('event=ingest_drive_completed status=%s bytes=%s', status, size)
    return {'status': status, 's3_uri': f's3://{bucket}/{key}', 'bytes': size,
            'sha256': sha, 'dry_run': dry_run}


def lambda_handler(event, context):
    import boto3

    validate_event(event)
    bucket, prefix, secret, maximum = settings()
    try:
        with drive_session(boto3.client('secretsmanager'), secret) as drive:
            return ingest(event, drive, boto3.client('s3'), bucket, prefix, maximum)
    except Exception as exc:
        # Avoid logging credentials, tokens, headers, response bodies or source data.
        logger.error('event=ingest_drive_failed error_type=%s', type(exc).__name__)
        raise RuntimeError('Fallo de ingesta Drive; revisar permisos, archivo y configuracion') from None
