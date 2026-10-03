import hashlib
import hmac


def verify_meta_signature(body: bytes, signature_header: str | None, app_secret: str) -> bool:
    """Validate X-Hub-Signature-256. Missing secret or header fails closed."""

    if not app_secret or not signature_header:
        return False
    prefix = "sha256="
    if not signature_header.startswith(prefix):
        return False
    provided = signature_header[len(prefix) :].strip()
    expected = hmac.new(app_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    if len(provided) != len(expected):
        return False
    return hmac.compare_digest(provided, expected)


def verify_subscription(mode: str, token: str, expected_token: str) -> bool:
    if mode != "subscribe" or not expected_token or not token:
        return False
    if len(token) != len(expected_token):
        return False
    return hmac.compare_digest(token, expected_token)
