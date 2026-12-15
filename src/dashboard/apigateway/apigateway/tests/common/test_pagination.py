import pytest
from django.core.exceptions import ImproperlyConfigured
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apigateway.common.pagination import BoundedLimitOffsetPagination, require_page, require_standard_paginator


class _ExamplePagination(BoundedLimitOffsetPagination):
    default_limit = 10
    max_limit = 20


@pytest.mark.parametrize(
    ("query", "method_name"),
    [
        ({"limit": "invalid"}, "get_limit"),
        ({"limit": 0}, "get_limit"),
        ({"limit": 21}, "get_limit"),
        ({"offset": "invalid"}, "get_offset"),
        ({"offset": -1}, "get_offset"),
    ],
)
def test_bounded_limit_offset_pagination_rejects_invalid_params(query, method_name):
    request = Request(APIRequestFactory().get("/", query))
    pagination = _ExamplePagination()

    with pytest.raises(ValidationError):
        getattr(pagination, method_name)(request)


def test_bounded_limit_offset_pagination_accepts_valid_params():
    request = Request(APIRequestFactory().get("/", {"limit": 20, "offset": 5}))
    pagination = _ExamplePagination()

    assert pagination.get_limit(request) == 20
    assert pagination.get_offset(request) == 5


def test_require_page_preserves_empty_page():
    page: list[int] = []
    assert require_page(page) is page


def test_require_page_rejects_disabled_pagination():
    with pytest.raises(ImproperlyConfigured, match="This view requires pagination"):
        require_page(None)


def test_require_standard_paginator_preserves_subclass_instance():
    paginator = _ExamplePagination()
    assert require_standard_paginator(paginator) is paginator


@pytest.mark.parametrize("paginator", [None, PageNumberPagination()])
def test_require_standard_paginator_rejects_missing_or_incompatible_paginator(paginator):
    with pytest.raises(ImproperlyConfigured, match="This view requires the standard paginator"):
        require_standard_paginator(paginator)
