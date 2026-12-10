"""Typed domain exceptions mapped to clean HTTP status codes in the Arena API."""


class ArenaError(Exception):
    """Base error for arena domain violations."""

    status_code: int = 400

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        if status_code is not None:
            self.status_code = status_code


class ArenaValidationError(ArenaError):
    """Invalid input violating domain validation rules."""

    status_code: int = 422


class BadRequestError(ArenaError):
    """Semantically invalid operation (e.g., identical no-op prompt update)."""

    status_code: int = 400


class AuthenticationError(ArenaError):
    """Missing or invalid authentication credentials."""

    status_code: int = 401


class PermissionDeniedError(ArenaError):
    """Authenticated or anonymous caller lacks permission for the operation."""

    status_code: int = 403


class NotFoundError(ArenaError):
    """Requested resource does not exist."""

    status_code: int = 404


class ConflictError(ArenaError):
    """Uniqueness or capacity cap conflict (e.g., duplicate name, max 3 active agents)."""

    status_code: int = 409


class RateLimitError(ArenaError):
    """Caller exceeded creation rate limit."""

    status_code: int = 429
