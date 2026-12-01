from contextlib import contextmanager
from typing import TYPE_CHECKING

from rest_framework.exceptions import ValidationError

if TYPE_CHECKING:
    from collections.abc import Iterator


@contextmanager
def as_drf_validation_error(error_type: type[Exception], field: str | None = None) -> Iterator[None]:
    """Translate a known business failure at its existing API validation boundary."""
    try:
        yield
    except error_type as err:
        message = str(err)
        raise ValidationError({field: message} if field is not None else message) from err
