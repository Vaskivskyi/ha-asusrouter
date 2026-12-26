"""Tests for the errors module."""

from __future__ import annotations

from asusrouter.error import (
    AsusRouterConnectionError,
    AsusRouterError,
    AsusRouterFallbackError,
    AsusRouterTimeoutError,
)
from asusrouter.modules.common.access import ARAccessError
import pytest

from custom_components.asusrouter.const import (
    RESULT_ACCESS_ERROR,
    RESULT_ERROR,
    RESULT_LOGIN_BLOCKED,
    RESULT_UNKNOWN,
    RESULT_WRONG_CREDENTIALS,
)
from custom_components.asusrouter.errors import (
    get_error_result,
    is_auth_error,
    is_unreachable_error,
)
from tests.helpers import access_error

# ---------------------------
# ACCESS ERROR -->
# ---------------------------


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ARAccessError.CREDENTIALS, RESULT_WRONG_CREDENTIALS),
        (ARAccessError.TRY_AGAIN, RESULT_LOGIN_BLOCKED),
        (ARAccessError.RESET_REQUIRED, RESULT_LOGIN_BLOCKED),
        (ARAccessError.CAPTCHA, RESULT_LOGIN_BLOCKED),
        (ARAccessError.ANOTHER, RESULT_ERROR),
        (ARAccessError.UNKNOWN, RESULT_UNKNOWN),
        # An access error without a mapping of its own
        (ARAccessError.NO_TOKEN, RESULT_ACCESS_ERROR),
    ],
)
def test_get_error_result(error: ARAccessError, expected: str) -> None:
    """Test that each access error maps to its own result."""

    assert get_error_result(access_error(error)) == expected


# ---------------------------
# <-- ACCESS ERROR
# ---------------------------

# ---------------------------
# AUTHENTICATION -->
# ---------------------------


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (access_error(ARAccessError.CREDENTIALS), True),
        (access_error(ARAccessError.CAPTCHA), True),
        (access_error(ARAccessError.RESET_REQUIRED), True),
        # The device lifts this lock on its own
        (access_error(ARAccessError.TRY_AGAIN, timeout=60), False),
        (access_error(ARAccessError.ANOTHER), False),
        (access_error(), False),
        # Not an access error at all
        (AsusRouterConnectionError(), False),
    ],
)
def test_is_auth_error(error: Exception, expected: bool) -> None:
    """Test that only the errors needing new credentials are recognised."""

    assert is_auth_error(error) is expected


# ---------------------------
# <-- AUTHENTICATION
# ---------------------------

# ---------------------------
# UNREACHABLE -->
# ---------------------------


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (AsusRouterConnectionError(), True),
        (AsusRouterFallbackError(), True),
        (AsusRouterTimeoutError(), True),
        # The device answered
        (access_error(), False),
        (AsusRouterError(), False),
    ],
)
def test_is_unreachable_error(error: Exception, expected: bool) -> None:
    """Test that only a device without an answer is unreachable."""

    assert is_unreachable_error(error) is expected


# ---------------------------
# <-- UNREACHABLE
# ---------------------------
