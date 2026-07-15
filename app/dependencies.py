from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .models import User, UserRole
from .security import decode_access_token


def get_current_user(
    db: Session = Depends(get_db),
    access_token: str | None = Cookie(default=None),
    authorization: str | None = Header(default=None),
) -> User:
    token = access_token
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]
    username = decode_access_token(token) if token else None
    user = db.scalar(select(User).where(User.username == username, User.is_active.is_(True))) if username else None
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Требуется авторизация")
    return user


def require_responsible(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.RESPONSIBLE:
        raise HTTPException(status_code=403, detail="Изменение данных доступно только ответственному")
    return user

