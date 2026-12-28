"""Auth router: register, login, logout and me (owner W2)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, get_db
from app.core.rate_limit import check_rate_limit
from app.core.security import (
    clear_session_cookie,
    create_session_token,
    set_session_cookie,
)
from app.models import User as UserModel
from app.schemas.auth import LoginRequest, RegisterRequest, User
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _to_user_schema(user: UserModel) -> User:
    return User(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        created_at=user.created_at,
    )


@router.post("/register", status_code=201, response_model=User)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    check_rate_limit("auth:register", get_client_ip(request))
    user = auth_service.register_user(
        db,
        email=payload.email,
        password=payload.password,
        display_name=payload.display_name,
    )
    set_session_cookie(response, create_session_token(user.id))
    return _to_user_schema(user)


@router.post("/login", response_model=User)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    check_rate_limit("auth:login", get_client_ip(request))
    user = auth_service.authenticate_user(db, payload.email, payload.password)
    set_session_cookie(response, create_session_token(user.id))
    return _to_user_schema(user)


@router.post("/logout", status_code=204)
def logout(user: UserModel = Depends(get_current_user)) -> Response:
    del user  # authentication is required per the contract table
    response = Response(status_code=204)
    clear_session_cookie(response)
    return response


@router.get("/me", response_model=User)
def me(user: UserModel = Depends(get_current_user)) -> User:
    return _to_user_schema(user)


__all__ = ["router"]
