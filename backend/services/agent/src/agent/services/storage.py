"""Media storage on S3, or any S3-compatible service like Cloudflare R2 (S3_ENDPOINT_URL).

The bucket stays private (no public access). Files are uploaded by the
backend and shown to the browser through short-lived presigned URLs, so nobody
can read a file without going through AlphaAI first.

boto3 is synchronous, so every call runs in a thread to keep the server responsive.
"""

import logging
from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from fastapi import HTTPException, status
from fastapi.concurrency import run_in_threadpool

from agent.config import settings

logger = logging.getLogger(__name__)

URL_EXPIRES = 60 * 60  # presigned links work for 1 hour


def _secret(value) -> str | None:
    return value.get_secret_value() or None if value else None


@lru_cache
def _s3():
    return boto3.client(
        "s3",
        region_name=settings.aws_region,
        endpoint_url=settings.s3_endpoint_url or None,  # R2 etc.; None = AWS S3
        aws_access_key_id=_secret(settings.aws_access_key_id),
        aws_secret_access_key=_secret(settings.aws_secret_access_key),
        # recommended for presigned URLs: SigV4 + virtual-hosted style
        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}, retries={"mode": "standard"}),
    )


def _bucket() -> str:
    if not settings.s3_bucket:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "file storage is not configured (S3_BUCKET)")
    return settings.s3_bucket


async def _call(fn, *args, **kwargs):
    """Run a boto3 call in a thread; turn AWS errors into clear HTTP errors."""
    try:
        return await run_in_threadpool(fn, *args, **kwargs)
    except NoCredentialsError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "file storage has no AWS credentials (AWS_ACCESS_KEY_ID)"
        ) from None
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code", "")
        logger.warning("S3 error %s: %s", code, error)
        if code == "NoSuchKey":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "file not found") from None
        if code in ("AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch"):
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, f"file storage refused the request ({code}): check the IAM keys/policy"
            ) from None
        if code in ("NoSuchBucket", "PermanentRedirect", "AuthorizationHeaderMalformed"):
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, f"file storage misconfigured ({code}): check S3_BUCKET and AWS_REGION"
            ) from None
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"file storage error ({code})") from None
    except BotoCoreError as error:
        logger.exception("S3 connection error")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"file storage unreachable: {error}") from None


async def put_file(key: str, data: bytes, content_type: str) -> None:
    await _call(_s3().put_object, Bucket=_bucket(), Key=key, Body=data, ContentType=content_type)


async def get_file(key: str) -> bytes:
    """The file's bytes (for agents that read uploads, e.g. vision or PDF)."""
    response = await _call(_s3().get_object, Bucket=_bucket(), Key=key)
    return await run_in_threadpool(response["Body"].read)


async def presigned_url(key: str, expires: int = URL_EXPIRES, download_name: str | None = None) -> str:
    """A temporary link (no AWS credentials needed to open it). With
    download_name, the browser saves the file instead of showing it."""
    params = {"Bucket": _bucket(), "Key": key}
    if download_name:
        params["ResponseContentDisposition"] = f'attachment; filename="{download_name}"'
    return await _call(_s3().generate_presigned_url, "get_object", Params=params, ExpiresIn=expires)


async def delete_file(key: str) -> None:
    await _call(_s3().delete_object, Bucket=_bucket(), Key=key)
