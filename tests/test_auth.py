from tests.conftest import make_user


def test_register_and_login(client):
    user_id, headers = make_user(client, "Anna@Example.com")
    assert user_id == 1
    assert client.get("/tasks", headers=headers).status_code == 200


def test_duplicate_email_is_rejected(client):
    make_user(client, "a@example.com")
    again = client.post("/auth/register", json={"email": "A@example.com", "password": "password123"})
    assert again.status_code == 409


def test_invalid_registration_data(client):
    assert client.post("/auth/register", json={"email": "not-an-email", "password": "password123"}).status_code == 422
    assert client.post("/auth/register", json={"email": "a@example.com", "password": "short"}).status_code == 422


def test_wrong_password(client):
    make_user(client, "a@example.com")
    response = client.post("/auth/login", json={"email": "a@example.com", "password": "wrong-password"})
    assert response.status_code == 401


def test_protected_routes_need_a_valid_token(client):
    assert client.get("/tasks").status_code == 401
    assert client.get("/tasks", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_login_upgrades_existing_password(client):
    import hashlib

    from sqlalchemy import select

    from app.database import get_db
    from app.main import app
    from app.models import User

    email = "legacy@example.com"
    salt = bytes(range(16))
    digest = hashlib.pbkdf2_hmac("sha256", b"legacy-pass", salt, 210_000).hex()
    legacy = f"pbkdf2_sha256$210000${salt.hex()}${digest}"
    dependency = app.dependency_overrides[get_db]
    sessions = dependency()
    db = next(sessions)
    db.add(User(email=email, password_hash=legacy))
    db.commit()
    sessions.close()

    assert client.post("/auth/login", json={"email": email, "password": "wrong"}).status_code == 401
    assert client.post("/auth/login", json={"email": email, "password": "legacy-pass"}).status_code == 200
    sessions = dependency()
    db = next(sessions)
    assert db.scalar(select(User.password_hash).where(User.email == email)).startswith("$argon2id$")
    sessions.close()
