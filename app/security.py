import hashlib
import hmac
from app.config import settings


def email_hmac(email: str) -> bytes:
    return hmac.new(
        settings.email_hmac_key.encode(),
        email.strip().lower().encode(),
        hashlib.sha256,
    ).digest()