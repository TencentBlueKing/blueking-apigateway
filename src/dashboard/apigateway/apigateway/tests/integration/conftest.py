"""Request factories for View-level contracts. Acceptance tests use the live HTTP server."""

from functools import partial

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import resolve, reverse
from rest_framework.test import APIRequestFactory as DRFAPIRequestFactory

from apigateway.tests.conftest import FAKE_USERNAME
from apigateway.tests.utils.testing import get_response_json

UserModel = get_user_model()


class APIRequestFactory(DRFAPIRequestFactory):
    def request(self, *args, **kwargs):
        request = super().request(*args, **kwargs)
        request.user = UserModel(username=FAKE_USERNAME, is_superuser=True)
        request.COOKIES[settings.BK_LOGIN_TICKET_KEY] = "access_token"
        return request


@pytest.fixture(scope="class")
def request_factory():
    return APIRequestFactory()


@pytest.fixture
def fake_admin_user(mocker):
    return mocker.MagicMock(
        is_active=True,
        username="admin",
        is_authenticated=True,
        is_anonymous=False,
        is_superuser=True,
        token=mocker.MagicMock(access_token="access_token"),
    )


@pytest.fixture
def fake_request(request_factory):
    return request_factory.get("")


@pytest.fixture()
def request_to_view():
    def fn(request, view_name, path_params=None):
        path = reverse(view_name, kwargs=path_params)
        resolved = resolve(path)
        return resolved.func(request, *resolved.args, **resolved.kwargs)

    return fn


@pytest.fixture()
def request_view(request_factory):
    def fn(method, view_name, path_params=None, gateway=None, user=None, app=None, **kwargs):
        path = reverse(view_name, kwargs=path_params)
        resolved = resolve(path)

        handler = getattr(request_factory, method.lower())
        request = handler(path=path, **kwargs)
        request.gateway = gateway
        if user is not None:
            request.user = user
        if app is not None:
            request.app = app

        response = resolved.func(request, *resolved.args, **resolved.kwargs)
        response.json = partial(get_response_json, response)

        return response

    return fn
