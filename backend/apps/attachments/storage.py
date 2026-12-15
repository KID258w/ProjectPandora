from functools import lru_cache

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


@lru_cache(maxsize=6)
def get_cos_client(*, timeout_seconds=None, retry=3):
    if not all((settings.COS_SECRET_ID, settings.COS_SECRET_KEY, settings.COS_BUCKET, settings.COS_REGION)):
        raise ImproperlyConfigured("COS_SECRET_ID、COS_SECRET_KEY、COS_BUCKET 和 COS_REGION 必须配置。")
    from qcloud_cos import CosConfig, CosS3Client

    config = CosConfig(
        Region=settings.COS_REGION,
        SecretId=settings.COS_SECRET_ID,
        SecretKey=settings.COS_SECRET_KEY,
        Scheme="https",
        Timeout=timeout_seconds,
    )
    return CosS3Client(config, retry=retry)
