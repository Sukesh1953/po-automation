from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from backend.app.core.config import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer_auth = HTTPBearer(auto_error=False)


def verify_api_key(
    api_key: str | None = Security(api_key_header),
    bearer: HTTPAuthorizationCredentials | None = Security(bearer_auth),
) -> str:
    """Verify client authentication when AUTH_ENABLED is True."""
    if not settings.AUTH_ENABLED:
        return "dev-user"

    configured_key = settings.AUTH_API_KEY
    if not configured_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication is enabled on the server but AUTH_API_KEY is not configured.",
        )

    # Check X-API-Key header
    if api_key and api_key.strip() == configured_key.strip():
        return "authenticated-client"

    # Check Bearer token
    if bearer and bearer.credentials and bearer.credentials.strip() == configured_key.strip():
        return "authenticated-client"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key.",
        headers={"WWW-Authenticate": "ApiKey"},
    )
