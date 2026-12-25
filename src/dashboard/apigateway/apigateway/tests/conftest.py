# -*- coding: utf-8 -*-
#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
# Copyright (C) Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
#     http://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.
#
import json
import tempfile
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from ddf import C, G, teach
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from apigateway.apps.data_plane.constants import DEFAULT_DATA_PLANE_NAME
from apigateway.apps.data_plane.models import DataPlane
from apigateway.apps.plugin.models import PluginConfig, PluginType
from apigateway.apps.rbac.constants import GATEWAY_MEMBER_EXPIRE_DAYS, GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.resource_version import ResourceVersionHandler
from apigateway.common.cache import CACHE_REGIONS
from apigateway.core.constants import (
    ResourceVersionSchemaEnum,
)
from apigateway.core.models import (
    Backend,
    BackendConfig,
    Context,
    Gateway,
    Release,
    ResourceVersion,
    Schema,
    Stage,
)
from apigateway.schema.data.meta_schema import init_meta_schemas
from apigateway.service.contexts import GatewayAuthContext

FAKE_USERNAME = "admin"


# pytest fixtures


@pytest.fixture(scope="session")
def live_server(request):
    # Disable the public key cache before middleware starts on the shared server.
    with override_settings(APIGW_JWT_PUBLIC_KEY_CACHE_MINUTES=0):
        yield request.getfixturevalue("live_server")


_TEST_ROOT = Path(__file__).parent
_UNIT_DB_FIXTURES = {
    "db",
    "transactional_db",
    "django_db_setup",
    "django_db_reset_sequences",
    "django_db_serialized_rollback",
    "live_server",
}


def _check_acceptance(item, marker, scenarios):
    scenario = None
    if marker and not marker.kwargs and len(marker.args) == 1:
        scenario = marker.args[0]
    elif marker and not marker.args and marker.kwargs.keys() == {"scenario"}:
        scenario = marker.kwargs["scenario"]
    if not isinstance(scenario, str) or not scenario.strip():
        raise pytest.UsageError(f"{item.nodeid}: add @pytest.mark.acceptance('scenario-id')")
    # Parameter variants of a single test share a scenario.
    owner = (item.parent.nodeid, item.originalname)
    if scenarios.setdefault(scenario.strip(), owner) != owner:
        raise pytest.UsageError(f"{item.nodeid}: duplicate scenario {scenario!r}")
    if "live_server" not in item.fixturenames:
        raise pytest.UsageError(f"{item.nodeid}: use the acceptance HTTP clients with live_server")


def _check_unit(item):
    # pytest-django itself requests django_db_blocker for its autouse unittest hook.
    if (
        item.get_closest_marker("django_db")
        or _UNIT_DB_FIXTURES.intersection(item.fixturenames)
        or "django_db_blocker" in item._fixtureinfo.initialnames
        or any(
            "django_db_blocker" in definitions[-1].argnames
            for name, definitions in item._fixtureinfo.name2fixturedefs.items()
            if definitions and name != "_django_setup_unittest"
        )
    ):
        raise pytest.UsageError(f"{item.nodeid}: database tests belong under tests/integration/")
    # Skip both the implicit django_db marker and seed rows. pytest-django blocks unmarked SQL.
    if not item.get_closest_marker("no_meta_schema"):
        item.add_marker(pytest.mark.no_meta_schema)


@pytest.hookimpl(tryfirst=True)
def pytest_fixture_setup(fixturedef, request):
    # Dynamically requested fixtures are absent from item.fixturenames at collection.
    if fixturedef.argname in _UNIT_DB_FIXTURES and request.node.path.is_relative_to(_TEST_ROOT / "unit"):
        pytest.fail(f"{request.node.nodeid}: database tests belong under tests/integration/")


def _check_layer(item, scenarios):
    # pytester exercises the migration hook on temporary, standalone suites too.
    if not item.path.is_relative_to(_TEST_ROOT):
        return
    layer = item.path.relative_to(_TEST_ROOT).parts[0]
    if layer not in {"unit", "integration", "acceptance"}:
        raise pytest.UsageError(f"{item.nodeid}: place test in unit/, integration/ or acceptance/")
    marker = item.get_closest_marker("acceptance")
    if layer != "integration":
        if isinstance(item.cls, type) and issubclass(item.cls, SimpleTestCase):
            raise pytest.UsageError(f"{item.nodeid}: Django TestCase belongs under tests/integration/")
        clients = {"client", "async_client", "admin_client"}
        if layer == "acceptance":
            clients.update({"rf", "async_rf"})
        if clients.intersection(item.fixturenames):
            raise pytest.UsageError(f"{item.nodeid}: Django client tests belong under tests/integration/")
    if layer == "acceptance":
        _check_acceptance(item, marker, scenarios)
    elif marker:
        raise pytest.UsageError(f"{item.nodeid}: acceptance scenarios belong under tests/acceptance/")
    if layer == "unit":
        _check_unit(item)
    if layer != "integration" and item.get_closest_marker("migration"):
        raise pytest.UsageError(f"{item.nodeid}: migrations belong under tests/integration/")


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    # Apply the filename convention before pytest evaluates its -m expression.
    scenarios = {}
    for item in items:
        if item.path.match("test_migration*.py") and item.get_closest_marker("migration") is None:
            item.add_marker(pytest.mark.migration)
        _check_layer(item, scenarios)
        # Declare dynamic DB access before pytest-django chooses database aliases.
        if (
            "meta_schemas" in item.fixturenames
            and not item.get_closest_marker("no_meta_schema")
            and not item.get_closest_marker("django_db")
        ):
            item.add_marker(pytest.mark.django_db)


def pytest_sessionstart(session):
    # DDF 负责生成完整的测试数据，展示名默认值由业务入口处理。
    teach(Gateway, display_name=C("name"))


@pytest.fixture
def fake_gateway(faker, db):
    gateway = G(
        Gateway,
        name=faker.pystr(),
        status=1,
        is_public=True,
        tenant_mode="single",
        tenant_id="default",
    )
    # A fresh gateway has no members or auth context to reconcile.
    GatewayMember.objects.create(
        gateway=gateway,
        username=FAKE_USERNAME,
        role=GatewayRoleEnum.ADMINISTRATOR.value,
        expires=timezone.now() + timedelta(days=GATEWAY_MEMBER_EXPIRE_DAYS),
        created_by=FAKE_USERNAME,
        updated_by=FAKE_USERNAME,
    )
    auth = GatewayAuthContext()
    Context.objects.create(
        scope_type=auth.scope_type, scope_id=gateway.pk, type=auth.type, schema=auth.schema, config={}
    )

    return gateway


@pytest.fixture
def default_data_plane(db):
    return G(DataPlane, name=DEFAULT_DATA_PLANE_NAME)


@pytest.fixture
def fake_stage(fake_gateway, faker):
    return G(Stage, gateway=fake_gateway, status=1, name=faker.pystr(), description=faker.bothify("????????"))


@pytest.fixture
def fake_backend(fake_gateway, fake_stage, faker):
    backend = G(
        Backend,
        gateway=fake_gateway,
        name=faker.pystr(),
    )

    G(
        BackendConfig,
        gateway=fake_gateway,
        stage=fake_stage,
        backend=backend,
        _config={
            "type": "node",
            "timeout": 30,
            "loadbalance": "roundrobin",
            "hosts": [{"scheme": "http", "host": "www.example.com", "weight": 100}],
        },
    )

    return backend


@pytest.fixture
def fake_default_backend(fake_gateway, fake_stage, faker):
    backend = G(
        Backend,
        gateway=fake_gateway,
        name="default",
    )

    G(
        BackendConfig,
        gateway=fake_gateway,
        stage=fake_stage,
        backend=backend,
        _config={
            "type": "node",
            "timeout": 30,
            "loadbalance": "roundrobin",
            "hosts": [{"scheme": "http", "host": "www.example.com", "weight": 100}],
        },
    )

    return backend


# FIXME: remove this, replaced with fake_resource_version_v2
@pytest.fixture
def fake_resource_version(faker, fake_gateway, fake_resource, fake_resource1, fake_resource2):
    resource_version = G(
        ResourceVersion, gateway=fake_gateway, version=faker.pystr(), schema_version=ResourceVersionSchemaEnum.V2.value
    )
    resource_version.data = ResourceVersionHandler.make_version(fake_gateway)
    resource_version.save()
    return resource_version


@pytest.fixture
def fake_release(fake_gateway, fake_stage, fake_resource_version):
    return G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=fake_resource_version)


@pytest.fixture(autouse=True)
def meta_schemas(request):
    if request.node.get_closest_marker("no_meta_schema"):
        return

    # Existing integration fixtures rely on both DB access and these schema rows.
    request.getfixturevalue("db")
    _ensure_meta_schemas()


def _ensure_meta_schemas():
    """Restore seed data without rewriting rows that already match."""
    schemas = init_meta_schemas()
    existing = {
        schema.natural_key(): schema for schema in Schema.objects.filter(name__in=[schema.name for schema in schemas])
    }
    if not existing:
        # --nomigrations starts without seed rows, and each test rolls back its inserts.
        Schema.objects.bulk_create(schemas)
        return

    for s in schemas:
        current = existing.get(s.natural_key())
        # Preserve per-test isolation while avoiding saves of unchanged seed data.
        try:
            unchanged = (
                current is not None
                and (
                    current._schema == s._schema
                    or json.dumps(current.schema, sort_keys=True) == json.dumps(s.schema, sort_keys=True)
                )
                and current.description == s.description
                and current.example == s.example
            )
        except json.JSONDecodeError:
            # Repair malformed seed rows through the normal save path below.
            unchanged = False
        if unchanged:
            continue
        Schema.objects.update_or_create(
            name=s.name,
            type=s.type,
            version=s.version,
            defaults={
                "schema": s.schema,
                "description": s.description,
                "example": s.example,
            },
        )


@pytest.fixture
def unique_id():
    return uuid.uuid4().hex


@pytest.fixture
def unique_gateway_name(unique_id):
    return f"a{unique_id[:19]}"


@pytest.fixture
def fake_tgz_file(faker):
    fp = tempfile.TemporaryFile()
    fp.write(faker.tar(compression="gz"))
    fp.seek(0)
    return fp


@pytest.fixture
def fake_zip_file(faker):
    fp = tempfile.TemporaryFile()
    fp.write(faker.zip())
    fp.seek(0)
    return fp


@pytest.fixture
def fake_text_file(faker):
    fp = tempfile.TemporaryFile()
    fp.write(faker.binary(length=64))
    fp.seek(0)
    return fp


@pytest.fixture(autouse=True)
def mock_rest_framework_settings(settings, request):
    # Legacy assertions use naive timestamps. Keep the normal wire format for acceptance.
    if request.node.get_closest_marker("acceptance") is None:
        settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DATETIME_FORMAT": "%Y-%m-%d %H:%M:%S"}


@pytest.fixture(autouse=True)
def memory_cache_regions():
    """use memory backend instead of redis, and isolate cache between tests"""
    for region in CACHE_REGIONS:
        # memory_pickle 与 redis 一样会序列化缓存值，可以发现无法 pickle 的返回值
        region.configure(
            "dogpile.cache.memory_pickle", expiration_time=region.expiration_time, replace_existing_backend=True
        )


@pytest.fixture(autouse=True)
def disable_iam_v4_by_default(settings):
    """Avoid dual-writing to a live IAM when local .env enables BK_IAM_V4_ENABLED."""
    settings.BK_IAM_V4_ENABLED = False


@pytest.fixture()
def fake_rsa_private_key():
    return """-----BEGIN RSA PRIVATE KEY-----
MIIEpAIBAAKCAQEArkgtL4OVsDVSlns1n5EAqs908uDoQMoPJ+2i3o/ddKXRObaN
aVK42iLtfRaFiuQNKWKr5jNP18mBrMi0Sc7J85nzrc7UW5wVsXovTqTxcIo0/twI
LfAJbe1j900rw4F/7P69bHypKsyLg8aevmL+Pl0DPBh25x+pFeOHfIeOqLeXFA4x
/8nGjr9dHYZ/XXUGV4tozrUqiUzLYyyFieJ/r9ZrSf1FnUFRrUr4d9WQ3k8/SB0a
MHNyqJy92U2wjZkMS04fIngNwNk+AVYCyPnOCmbfBsYnfo5X9mARGWI5suoF5Gy3
6Tsc9mA718bbm1pYOsEv2zkfXPVB/8VTRFr4UQIDAQABAoIBAEbKUnBGRnr4bb9p
9HIH9/lpots0t6H5cQaK4+j7DrzezYlfuTjavPL91PFGQKAV2bLBvYkXtoqz8tQ4
AeMo96bXFb+3j1JWqAka1DRhkyBfQv9yaHAgW/QmxMAivHABHfEp189FI4Ga6+Bu
wPQcSaETLskuNr3Sgl+9t77BYRTuMXkCvKLiRpNUEXxkJz3zK9gpSD2Abk2dBEMX
E+2znefQC/FtFYW9GA9yH3WMk1znAQ80ru2GhqnL/6nWXiHd+iP95NQO7lgZPJYE
/dj+om7AaSEBzd20Y+OIL/wBr3ZdgoQMBHQyrTPcy/olNKtuAHJOg1Zvwh5kc+SD
1kw4dXECgYEA5CIBoM2rL6JgQc1PfopJJjmhw0ZY/G4NyWpjjDUDF+hTclvhmP+3
A9DTOZ3IU8liv0sf0zcjkomxgGuIwERKHNgRCukj31Faj3TCzzXjJWrdrbO7y7iZ
omWLY9QiDmm+WW0VnVZIMdrcJW618wIsE6WAYqvln59dIaTlpauIad8CgYEAw5Iv
v7nEBgBjNwFhKrvp9rQd4aFbfVRWkfQ2uwuioXxdvQW3l6l6eg4R0VG5I+ju0908
sHfutIjBX5vLjidq5qkhh0ykSSQkMzrkyrtlyp1ua6po9eDIzX5AFQ2wE1vRYebL
TwqXMubL6FY0p/eXoY45PwAirboRqUA37v2oQ88CgYA5MUVTOPyHrp+PH5ekU6rP
CHfDaul4L2cJbcCTL98cqUPyUZKXNtR9AmdR9Hp6duxopL7Pxu0GGbsERPE9smEa
JhjvsU8q90xK1qzYIdxWTxpQJ9UW16q8idSOLGp1TpFH/g8DKNRkm0fBoqW+zHac
Xkt3cTzZ7av9eUeRZxWF5QKBgQCnHgpTaShKgJZHcJRZcg4xVCSco8eMRz9apTcH
ip/EIoPvfC0wGhCgr9kl5xGvz+IVhN3RZgrCloG3c2fz51cAF9KgzSstnQaaCF9t
pckL5I9wzUO3qAevIY0c8H9fa3x2jkN5HXGqe3IO7Ws9hOM7mE7uuOzpSzDAUjH5
tSPOHQKBgQCkkUVo9aYWA01sBGrGRjEGDcZOzU7T4N76b0ITFtiXbOzZ20z2teI5
+wiLqAKsX44QvBN7szPUTAnewDysyuyRZs3BHkKAn3dTY07+dxeEhxyvrhpe/+Zy
HzV20y86NzieCckY3hZ48rUexloYPVn+9T4NgPL8SYUkSoTygOJZ8w==
-----END RSA PRIVATE KEY-----"""


@pytest.fixture()
def fake_rsa_public_key():
    return """-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEArkgtL4OVsDVSlns1n5EA
qs908uDoQMoPJ+2i3o/ddKXRObaNaVK42iLtfRaFiuQNKWKr5jNP18mBrMi0Sc7J
85nzrc7UW5wVsXovTqTxcIo0/twILfAJbe1j900rw4F/7P69bHypKsyLg8aevmL+
Pl0DPBh25x+pFeOHfIeOqLeXFA4x/8nGjr9dHYZ/XXUGV4tozrUqiUzLYyyFieJ/
r9ZrSf1FnUFRrUr4d9WQ3k8/SB0aMHNyqJy92U2wjZkMS04fIngNwNk+AVYCyPnO
CmbfBsYnfo5X9mARGWI5suoF5Gy36Tsc9mA718bbm1pYOsEv2zkfXPVB/8VTRFr4
UQIDAQAB
-----END PUBLIC KEY-----"""


@pytest.fixture
def mock_board(settings):
    settings.ESB_BOARD_CONFIGS = {
        "open": {
            "name": "open",
            "label": "Open",
            "has_sdk": True,
            "sdk_name": "blueking-component-open",
            "sdk_package_prefix": "blueking.component.open",
            "sdk_description": "access open apis",
            "sdk_doc_templates": {
                "python_sdk_usage_example": "python_sdk_usage_example_v2.md",
            },
        },
    }

    return "open"


@pytest.fixture
def fake_openapi_content():
    return {
        "swagger": "2.0",
        "basePath": "/",
        "info": {},
        "schemes": ["http"],
        "paths": {},
    }


@pytest.fixture
def fake_plugin_config(faker):
    return PluginConfig(
        pk=1,
        name="cors",
        type=PluginType(code="bk-cors"),
        yaml="allow_origins:\n- '*'",
    )
