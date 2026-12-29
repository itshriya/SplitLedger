from imagekitio import ImageKit

from app.core.config import settings


class ImageKitConfigError(RuntimeError):
    """Raised when ImageKit environment variables are missing."""


def _get_client() -> ImageKit:
    if not (
        settings.IMAGEKIT_PUBLIC_KEY
        and settings.IMAGEKIT_PRIVATE_KEY
        and settings.IMAGEKIT_URL_ENDPOINT
    ):
        raise ImageKitConfigError(
            "ImageKit credentials are not configured in environment variables"
        )

    return ImageKit(
        private_key=settings.IMAGEKIT_PRIVATE_KEY,
        public_key=settings.IMAGEKIT_PUBLIC_KEY,
        url_endpoint=settings.IMAGEKIT_URL_ENDPOINT,
    )


def get_upload_auth_params() -> dict:
    """
    Generates short-lived signed parameters for direct client-side uploads
    to ImageKit (client should pass isPrivateFile=true).
    """
    client = _get_client()
    auth_params = client.get_authentication_parameters()
    return {
        "token": auth_params["token"],
        "expire": auth_params["expire"],
        "signature": auth_params["signature"],
        "public_key": settings.IMAGEKIT_PUBLIC_KEY,
        "url_endpoint": settings.IMAGEKIT_URL_ENDPOINT,
    }


def generate_signed_receipt_url(
    receipt_path: str,
    expire_seconds: int = 300,
) -> str:
    """
    Generates a short-lived signed URL for a private receipt image
    with on-the-fly WebP compression.
    """
    client = _get_client()
    return client.url(
        {
            "path": receipt_path,
            "signed": True,
            "expire_seconds": expire_seconds,
            "transformation": [
                {
                    "format": "webp",
                    "quality": "80",
                }
            ],
        }
    )