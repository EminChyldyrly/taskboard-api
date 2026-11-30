from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.deps import DbSession
from app.models import User
from app.schemas import TokenOut, UserCreate, UserLogin, UserOut
from app.rate_limit import limit_auth
from app.security import create_access_token, hash_password, password_needs_rehash, verify_password

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(limit_auth)])


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: UserCreate, db: DbSession):
    if db.scalar(select(User).where(User.email == payload.email)) is not None:
        raise HTTPException(status_code=409, detail="Пользователь с таким e-mail уже есть")
    user = User(email=payload.email, password_hash=hash_password(payload.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.scalar(select(User).where(User.email == payload.email)) is not None:
            raise HTTPException(status_code=409, detail="Пользователь с таким e-mail уже есть")
        raise
    db.refresh(user)
    return user


_DUMMY_HASH = hash_password("unused-password")


@router.post("/login", response_model=TokenOut)
def login(payload: UserLogin, db: DbSession):
    user = db.scalar(select(User).where(User.email == payload.email))
    stored = user.password_hash if user else _DUMMY_HASH
    if not verify_password(payload.password, stored) or user is None:
        raise HTTPException(status_code=401, detail="Неверный e-mail или пароль")
    if password_needs_rehash(stored):
        db.execute(
            update(User).where(User.id == user.id, User.password_hash == stored)
            .values(password_hash=hash_password(payload.password))
        )
        db.commit()
    return TokenOut(access_token=create_access_token(user.id))
