"""Password hashing and signed access tokens."""
import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import settings

_ALGORITHM = "HS256"
_ISSUER = "taskboard-api"
_AUDIENCE = "taskboard-api:access"
_HASHER = PasswordHasher()


def hash_password(password: str) -> str:
    return _HASHER.hash(password)


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("$argon2id$"):
        try:
            return _HASHER.verify(stored, password)
        except (InvalidHashError, VerificationError):
            return False

    scheme, _, encoded = stored.partition("$210000$")
    if scheme != "pbkdf2_sha256":
        return False
    salt_hex, separator, digest_hex = encoded.partition("$")
    if not separator or len(salt_hex) != 32 or len(digest_hex) != 64:
        return False
    try:
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 210_000)
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex().encode(), digest_hex.encode())


def password_needs_rehash(stored: str) -> bool:
    return not stored.startswith("$argon2id$") or _HASHER.check_needs_rehash(stored)


def create_access_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=_ALGORITHM)


def decode_access_token(token: str) -> int | None:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[_ALGORITHM],
            audience=_AUDIENCE,
            issuer=_ISSUER,
            options={"require": ["sub", "iss", "aud", "iat", "nbf", "exp"], "strict_aud": True},
        )
        user_id = int(payload["sub"])
        if 0 < user_id <= 2_147_483_647 and payload["sub"] == str(user_id):
            return user_id
    except (jwt.PyJWTError, KeyError, ValueError, TypeError, OverflowError):
        pass
    return None
