"""AsusRouter errors module."""

from __future__ import annotations

from asusrouter.error import (
    AsusRouterAccessError,
    AsusRouterConnectionError,
    AsusRouterFallbackError,
    AsusRouterTimeoutError,
)
from asusrouter.modules.common.access import ARAccessError

from .const import (
    RESULT_ACCESS_ERROR,
    RESULT_ERROR,
    RESULT_LOGIN_BLOCKED,
    RESULT_UNKNOWN,
    RESULT_WRONG_CREDENTIALS,
)

# Maps a library access error onto the string shown to the user
ACCESS_ERRORS: dict[ARAccessError, str] = {
    ARAccessError.CREDENTIALS: RESULT_WRONG_CREDENTIALS,
    ARAccessError.TRY_AGAIN: RESULT_LOGIN_BLOCKED,
    ARAccessError.RESET_REQUIRED: RESULT_LOGIN_BLOCKED,
    ARAccessError.CAPTCHA: RESULT_LOGIN_BLOCKED,
    ARAccessError.ANOTHER: RESULT_ERROR,
    ARAccessError.UNKNOWN: RESULT_UNKNOWN,
}

# Access errors which only the user can clear
AUTH_ERRORS: frozenset[ARAccessError] = frozenset(
    {
        ARAccessError.CAPTCHA,
        ARAccessError.CREDENTIALS,
        ARAccessError.RESET_REQUIRED,
    }
)


def get_error_result(error: AsusRouterAccessError) -> str:
    """Get the string shown to the user for an access error."""

    return ACCESS_ERRORS.get(error.error, RESULT_ACCESS_ERROR)


def is_auth_error(error: Exception) -> bool:
    """Check whether an error can only be cleared by new credentials."""

    return (
        isinstance(error, AsusRouterAccessError) and error.error in AUTH_ERRORS
    )


def is_unreachable_error(error: Exception) -> bool:
    """Check whether the device did not answer at all."""

    return isinstance(
        error,
        (
            AsusRouterConnectionError,
            AsusRouterFallbackError,
            AsusRouterTimeoutError,
        ),
    )
