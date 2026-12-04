import logging
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKClientError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models import User

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)
ALLOWED_ALGORITHMS = ["ES256", "RS256"]
LOCAL_OWNER_EMAIL = "local-workspace@reviewintel.invalid"


@lru_cache(maxsize=8)
def _jwks_client(supabase_url: str) -> PyJWKClient:
    return PyJWKClient(
        f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json",
        cache_keys=True,
        timeout=5,
    )


def get_current_user(
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> User:
    settings = get_settings()
    if credentials is None:
        if settings.app_env == "development":
            owner = db.scalar(select(User).where(User.email == LOCAL_OWNER_EMAIL))
            if owner is None:
                owner = User(email=LOCAL_OWNER_EMAIL, display_name="Local workspace")
                db.add(owner)
                db.flush()
            return owner
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to access this resource.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not settings.supabase_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured on the API.",
        )

    claims = _verified_claims(credentials.credentials, settings.supabase_url)
    subject = claims.get("sub")
    email = claims.get("email")
    if not isinstance(subject, str) or not subject or not isinstance(email, str) or not email:
        raise _unauthorized()
    if claims.get("is_anonymous") is True or claims.get("email_verified") is False:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Anonymous and explicitly unverified accounts cannot access ReviewIntel AI.",
        )

    normalized_email = email.strip().casefold()
    user = db.scalar(select(User).where(User.auth_subject == subject))
    email_owner = db.scalar(select(User).where(User.email == normalized_email))
    if email_owner is not None and email_owner.auth_subject not in {None, subject}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This verified email is already associated with another account.",
        )

    metadata = claims.get("user_metadata")
    display_name: str | None = None
    if isinstance(metadata, dict):
        candidate = metadata.get("full_name") or metadata.get("name")
        if isinstance(candidate, str) and candidate.strip():
            display_name = candidate.strip()[:160]

    if user is None:
        if email_owner is not None and email_owner.auth_subject is None:
            user = email_owner
            user.auth_subject = subject
        else:
            user = User(
                auth_subject=subject,
                email=normalized_email,
                display_name=display_name,
            )
            db.add(user)
    else:
        user.email = normalized_email
        if display_name:
            user.display_name = display_name

    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        concurrent_user = db.scalar(select(User).where(User.auth_subject == subject))
        if concurrent_user is not None and concurrent_user.email == normalized_email:
            return concurrent_user
        logger.warning("Could not provision verified Supabase subject due to account uniqueness conflict.")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The authenticated account could not be linked to this workspace.",
        ) from exc
    return user


def _verified_claims(token: str, supabase_url: str) -> dict[str, Any]:
    issuer = f"{supabase_url.rstrip('/')}/auth/v1"
    try:
        signing_key = _jwks_client(supabase_url).get_signing_key_from_jwt(token)
    except PyJWKClientConnectionError as exc:
        logger.error("Supabase signing-key endpoint is unavailable.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication provider is temporarily unavailable.",
        ) from exc
    except (PyJWKClientError, jwt.PyJWTError) as exc:
        raise _unauthorized() from exc

    try:
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=ALLOWED_ALGORITHMS,
            audience="authenticated",
            issuer=issuer,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise _unauthorized() from exc
    return claims


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="The access token is invalid or expired.",
        headers={"WWW-Authenticate": "Bearer"},
    )
