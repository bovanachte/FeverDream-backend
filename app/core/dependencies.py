import json
import logging

import firebase_admin
from firebase_admin import auth, credentials
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings

logger = logging.getLogger(__name__)

def _init_firebase() -> None:
    """Initialise the Firebase Admin SDK from the JSON credentials stored in
    the environment variable FIREBASE_CREDENTIALS_JSON.  No-ops if the app
    is already initialised or if the variable is not set."""
    if firebase_admin._apps:
        return
    if not settings.FIREBASE_CREDENTIALS_JSON:
        logger.warning(
            "FIREBASE_CREDENTIALS_JSON not set — Firebase Auth verification disabled"
        )
        return
    cred = credentials.Certificate(json.loads(settings.FIREBASE_CREDENTIALS_JSON))
    firebase_admin.initialize_app(cred)


_init_firebase()

_bearer_scheme = HTTPBearer(auto_error=True)


async def verify_firebase_token(
        credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
) -> dict:
    if not firebase_admin._apps:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured on this server.",
        )

    token = credentials.credentials
    try:
        decoded = auth.verify_id_token(token)
        return decoded
    except auth.ExpiredIdTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Firebase token has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except auth.RevokedIdTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Firebase token has been revoked. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except auth.InvalidIdTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid Firebase token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as exc:
        logger.error("Unexpected error verifying Firebase token: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )