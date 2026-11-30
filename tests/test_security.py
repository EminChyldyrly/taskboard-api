from app.security import create_access_token, decode_access_token, hash_password, verify_password


def test_password_hash_roundtrip():
    stored = hash_password("секретный-пароль")
    assert stored != "секретный-пароль"
    assert verify_password("секретный-пароль", stored)
    assert not verify_password("другой", stored)
    assert not verify_password("x", "битая-строка")


def test_hashes_are_salted():
    assert hash_password("same-password") != hash_password("same-password")


def test_token_roundtrip():
    token = create_access_token(42)
    assert decode_access_token(token) == 42
    assert decode_access_token(token + "x") is None
    assert decode_access_token("not-a-token") is None


def test_token_rejects_wrong_audience_and_invalid_subject():
    import jwt

    from app.config import settings

    token = create_access_token(42)
    claims = jwt.decode(token, options={"verify_signature": False})
    wrong_audience = jwt.encode({**claims, "aud": "other"}, settings.secret_key, algorithm="HS256")
    oversized_subject = jwt.encode({**claims, "sub": str(2**64)}, settings.secret_key, algorithm="HS256")
    assert decode_access_token(wrong_audience) is None
    assert decode_access_token(oversized_subject) is None
