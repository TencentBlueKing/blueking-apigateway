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
from copy import deepcopy
from datetime import timedelta
from pathlib import Path

import pytest
from celery import shared_task
from ddf import C, G, teach
from django.utils import timezone

from apigateway.apps.data_plane.constants import DEFAULT_DATA_PLANE_NAME
from apigateway.apps.data_plane.models import DataPlane
from apigateway.apps.openapi.models import (
    OpenAPIFileResourceSchemaVersion,
    OpenAPIResourceSchema,
    OpenAPIResourceSchemaVersion,
)
from apigateway.apps.plugin.constants import PluginBindingScopeEnum, PluginTypeCodeEnum
from apigateway.apps.plugin.models import PluginBinding, PluginConfig, PluginType
from apigateway.apps.rbac.constants import GATEWAY_MEMBER_EXPIRE_DAYS, GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.apps.support.models import GatewaySDK, ReleasedResourceDoc, ResourceDoc, ResourceDocVersion
from apigateway.biz.resource import ResourceHandler
from apigateway.biz.resource.models import ResourceAuthConfig, ResourceBackendConfig, ResourceData
from apigateway.biz.resource_version import ResourceDocVersionHandler, ResourceVersionHandler
from apigateway.common.cache import CACHE_REGIONS
from apigateway.common.factories import SchemaFactory
from apigateway.core.constants import (
    ContextScopeTypeEnum,
    ContextTypeEnum,
    ProxyTypeEnum,
    PublishEventNameTypeEnum,
    PublishEventStatusTypeEnum,
    ResourceVersionSchemaEnum,
)
from apigateway.core.models import (
    Backend,
    BackendConfig,
    Context,
    Gateway,
    Proxy,
    PublishEvent,
    Release,
    ReleasedResource,
    ReleaseHistory,
    Resource,
    ResourceVersion,
    Schema,
    Stage,
)
from apigateway.schema.data.meta_schema import init_meta_schemas
from apigateway.service.contexts import GatewayAuthContext
from apigateway.tests.utils.testing import dummy_time
from apigateway.utils.yaml import yaml_dumps, yaml_loads

FAKE_USERNAME = "admin"


# pytest fixtures


_TEST_ROOT = Path(__file__).parent
_UNIT_DB_FIXTURES = {
    "db",
    "transactional_db",
    "django_db_setup",
    "django_db_reset_sequences",
    "django_db_serialized_rollback",
    "live_server",
}


def _check_layer(item):
    # pytester exercises the migration hook on temporary, standalone suites too.
    if not item.path.is_relative_to(_TEST_ROOT):
        return
    layer = item.path.relative_to(_TEST_ROOT).parts[0]
    if layer not in {"unit", "integration", "acceptance"}:
        raise pytest.UsageError(f"{item.nodeid}: place test in unit/, integration/ or acceptance/")
    marker = item.get_closest_marker("acceptance")
    if layer != "integration" and {"client", "async_client", "admin_client"}.intersection(item.fixturenames):
        raise pytest.UsageError(f"{item.nodeid}: Django client tests belong under tests/integration/")
    if layer == "acceptance":
        if not marker or len(marker.args) != 1 or not isinstance(marker.args[0], str) or not marker.args[0].strip():
            raise pytest.UsageError(f"{item.nodeid}: add @pytest.mark.acceptance('scenario-id')")
        if "live_server" not in item.fixturenames:
            raise pytest.UsageError(f"{item.nodeid}: use the acceptance HTTP clients with live_server")
    elif marker:
        raise pytest.UsageError(f"{item.nodeid}: acceptance scenarios belong under tests/acceptance/")
    if layer == "unit":
        if item.get_closest_marker("django_db") or _UNIT_DB_FIXTURES.intersection(item.fixturenames):
            raise pytest.UsageError(f"{item.nodeid}: database tests belong under tests/integration/")
        # Skip both the implicit django_db marker and seed rows. pytest-django blocks unmarked SQL.
        if not item.get_closest_marker("no_meta_schema"):
            item.add_marker(pytest.mark.no_meta_schema)
    if layer != "integration" and item.get_closest_marker("migration"):
        raise pytest.UsageError(f"{item.nodeid}: migrations belong under tests/integration/")


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    # Apply the filename convention before pytest evaluates its -m expression.
    for item in items:
        if item.path.match("test_migration*.py") and item.get_closest_marker("migration") is None:
            item.add_marker(pytest.mark.migration)
        _check_layer(item)
        # Declare dynamic DB access before pytest-django chooses database aliases.
        if (
            "meta_schemas" in item.fixturenames
            and not item.get_closest_marker("no_meta_schema")
            and not item.get_closest_marker("django_db")
        ):
            item.add_marker(pytest.mark.django_db)


def pytest_sessionstart(session):
    # pytest-django 4.3.0, https://pytest-django.readthedocs.io/en/latest/helpers.html
    # databases defaults to only the `default` database.
    # Error:
    #   Add 'bkcore' to pytest_django.fixtures._django_db_helper.<locals>.PytestDjangoTestCase.databases
    #   to ensure proper test isolation and silence this failure
    from django.test import TestCase  # noqa

    # DDF 负责生成完整的测试数据，展示名默认值由业务入口处理。
    teach(Gateway, display_name=C("name"))

    TestCase.databases = "__all__"


@pytest.fixture(scope="session")
def registered_resource_paths():
    # Read-only contract shared by the registration and sync tests in each worker.
    path = Path(__file__).resolve().parents[1] / "data/apigw-definitions/bk-apigateway-resources.yaml"
    return yaml_loads(path.read_text(encoding="utf-8"))["paths"]


@pytest.fixture
def fake_gateway(faker):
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
def default_data_plane():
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
def fake_grpc_backend(fake_gateway, fake_stage, faker):
    backend = G(Backend, gateway=fake_gateway, name=faker.pystr(), type="grpc")

    G(
        BackendConfig,
        gateway=fake_gateway,
        stage=fake_stage,
        backend=backend,
        _config={
            "type": "node",
            "timeout": 30,
            "loadbalance": "roundrobin",
            "hosts": [{"scheme": "grpc", "host": "example.com:999", "weight": 100}],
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


@pytest.fixture
def fake_default_empty_backend(fake_gateway, fake_stage, faker):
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
            "hosts": [{"scheme": "http", "host": "", "weight": 100}],
        },
    )

    return backend


@pytest.fixture
def fake_resource(faker, fake_gateway, fake_backend):
    resource = G(
        Resource,
        gateway=fake_gateway,
        name=faker.color_name(),
        method=faker.http_method(),
        path=faker.uri_path(),
    )
    ResourceHandler.save_auth_config(
        resource.id,
        {
            "skip_auth_verification": False,
            "auth_verified_required": True,
            "app_verified_required": True,
            "resource_perm_required": True,
        },
    )
    G(
        Proxy,
        type=ProxyTypeEnum.HTTP.value,
        resource=resource,
        backend=fake_backend,
        _config=json.dumps(
            {
                "method": faker.http_method(),
                "path": faker.uri_path(),
                "match_subpath": False,
                "timeout": faker.random_int(),
            }
        ),
        schema=SchemaFactory().get_proxy_schema(ProxyTypeEnum.HTTP.value),
    )

    return resource


@pytest.fixture
def fake_resource_echo(faker, fake_gateway, fake_backend):
    resource = G(
        Resource,
        gateway=fake_gateway,
        name="echo",
        method="GET",
        path="/echo",
    )
    ResourceHandler.save_auth_config(
        resource.id,
        {
            "skip_auth_verification": False,
            "auth_verified_required": True,
            "app_verified_required": True,
            "resource_perm_required": True,
        },
    )
    G(
        Proxy,
        type=ProxyTypeEnum.HTTP.value,
        resource=resource,
        backend=fake_backend,
        _config=json.dumps(
            {
                "method": faker.http_method(),
                "path": faker.uri_path(),
                "match_subpath": False,
                "timeout": faker.random_int(),
            }
        ),
        schema=SchemaFactory().get_proxy_schema(ProxyTypeEnum.HTTP.value),
    )

    return resource


@pytest.fixture
def fake_resource1(faker, fake_resource):
    resource = deepcopy(fake_resource)
    resource.pk = None
    resource.is_public = True
    resource.name = faker.bothify("?????")
    resource.save()

    ResourceHandler.save_auth_config(
        resource.id,
        {
            "skip_auth_verification": False,
            "auth_verified_required": True,
            "app_verified_required": True,
            "resource_perm_required": True,
        },
    )

    proxy = Proxy.objects.get(resource_id=fake_resource.id)
    Proxy.objects.create(
        resource=resource,
        type=proxy.type,
        backend_id=proxy.backend_id,
        schema_id=proxy.schema_id,
        _config=proxy._config,
        created_by=proxy.created_by,
        updated_by=proxy.updated_by,
    )

    return resource


@pytest.fixture
def fake_resource2(faker, fake_resource):
    resource = deepcopy(fake_resource)
    resource.pk = None
    resource.name = faker.bothify("?????")
    resource.save()

    ResourceHandler.save_auth_config(resource.id, {})

    proxy = Proxy.objects.get(resource_id=fake_resource.id)
    Proxy.objects.create(
        resource=resource,
        type=proxy.type,
        backend_id=proxy.backend_id,
        schema_id=proxy.schema_id,
        _config=proxy._config,
        created_by=proxy.created_by,
        updated_by=proxy.updated_by,
    )

    return resource


@pytest.fixture
def fake_resource_ctx(fake_gateway):
    resource1 = G(Resource, gateway=fake_gateway)
    resource2 = G(Resource, gateway=fake_gateway)
    resource3 = G(Resource, gateway=fake_gateway)
    resource4 = G(Resource, gateway=fake_gateway)
    resource5 = G(Resource, gateway=fake_gateway)

    G(
        Context,
        scope_type=ContextScopeTypeEnum.RESOURCE.value,
        type=ContextTypeEnum.RESOURCE_AUTH.value,
        scope_id=resource1.id,
        _config=json.dumps(
            {
                "resource_perm_required": True,
                "app_verified_required": True,
            }
        ),
    )
    G(
        Context,
        scope_type=ContextScopeTypeEnum.RESOURCE.value,
        type=ContextTypeEnum.RESOURCE_AUTH.value,
        scope_id=resource2.id,
        _config=json.dumps(
            {
                "resource_perm_required": True,
                "app_verified_required": True,
            }
        ),
    )
    G(
        Context,
        scope_type=ContextScopeTypeEnum.RESOURCE.value,
        type=ContextTypeEnum.RESOURCE_AUTH.value,
        scope_id=resource3.id,
        _config=json.dumps(
            {
                "resource_perm_required": True,
                "app_verified_required": True,
            }
        ),
    )
    G(
        Context,
        scope_type=ContextScopeTypeEnum.RESOURCE.value,
        type=ContextTypeEnum.RESOURCE_AUTH.value,
        scope_id=resource4.id,
        _config=json.dumps(
            {
                "resource_perm_required": False,
                "app_verified_required": True,
            }
        ),
    )
    G(
        Context,
        scope_type=ContextScopeTypeEnum.RESOURCE.value,
        type=ContextTypeEnum.RESOURCE_AUTH.value,
        scope_id=resource5.id,
        _config=json.dumps(
            {
                "resource_perm_required": True,
                "app_verified_required": False,
            }
        ),
    )
    return [resource1, resource2, resource3, resource4, resource5]


@pytest.fixture
def fake_resource_schema(fake_gateway, fake_resource):
    return G(
        OpenAPIResourceSchema,
        resource=fake_resource,
        schema={
            "parameters": [
                {
                    "name": "userId",
                    "in": "path",
                    "description": "ID of User",
                    "required": True,
                    "type": "integer",
                    "format": "int64",
                }
            ],
        },
    )


@pytest.fixture
def fake_resource_schema_with_body(fake_gateway, fake_resource):
    return G(
        OpenAPIResourceSchema,
        resource=fake_resource,
        schema={
            "requestBody": {
                "description": "Update an existent pet in the store",
                "content": {
                    "application/json": {
                        "schema": {
                            "required": ["name", "photoUrls"],
                            "type": "object",
                            "properties": {
                                "id": {"type": "integer", "format": "int64", "example": 10},
                                "name": {"type": "string", "example": "doggie"},
                                "status": {
                                    "type": "string",
                                    "description": "pet status in the store",
                                    "enum": ["available", "pending", "sold"],
                                },
                            },
                            "xml": {"name": "pet"},
                        }
                    }
                },
                "required": True,
            },
        },
    )


# FIXME: remove this, replaced with fake_resource_version_v2
@pytest.fixture
def fake_resource_version(faker, fake_gateway, fake_resource1, fake_resource2):
    resource_version = G(
        ResourceVersion, gateway=fake_gateway, version=faker.pystr(), schema_version=ResourceVersionSchemaEnum.V2.value
    )
    resource_version.data = ResourceVersionHandler.make_version(fake_gateway)
    resource_version.save()
    return resource_version


@pytest.fixture
def fake_resource_version_v2(faker, fake_gateway, fake_resource):
    resource_version = G(
        ResourceVersion,
        gateway=fake_gateway,
        version=faker.pystr(),
        schema_version=ResourceVersionSchemaEnum.V2.value,
    )
    resource_version.data = ResourceVersionHandler.make_version(fake_gateway)
    resource_version.save()
    return resource_version


@pytest.fixture
def fake_resource_version_v1(faker, fake_gateway, fake_resource):
    resource_version = G(
        ResourceVersion,
        gateway=fake_gateway,
        version=faker.pystr(),
        schema_version=ResourceVersionSchemaEnum.V1.value,
    )
    resource_version.data = ResourceVersionHandler.make_version(fake_gateway)
    resource_version.save()
    return resource_version


@pytest.fixture
def fake_release(fake_gateway, fake_stage, fake_resource_version):
    return G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=fake_resource_version)


@pytest.fixture
def fake_release_v2(fake_gateway, fake_stage, fake_resource_version_v2):
    return G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=fake_resource_version_v2)


@pytest.fixture
def fake_release_history(fake_gateway, fake_stage, fake_resource_version):
    return G(
        ReleaseHistory,
        gateway=fake_gateway,
        stage=fake_stage,
        resource_version=fake_resource_version,
        created_time=dummy_time.time,
    )


@pytest.fixture
def fake_publish_event(fake_release_history):
    return G(
        PublishEvent,
        publish=fake_release_history,
        name=PublishEventNameTypeEnum.VALIDATE_CONFIGURATION.value,
        status=PublishEventStatusTypeEnum.DOING.value,
        created_time=dummy_time.time,
    )


@pytest.fixture
def fake_publish_success_event(fake_release_history):
    return G(
        PublishEvent,
        publish=fake_release_history,
        name=PublishEventNameTypeEnum.LOAD_CONFIGURATION.value,
        status=PublishEventStatusTypeEnum.SUCCESS.value,
        created_time=dummy_time.time,
    )


@pytest.fixture
def fake_released_resource(fake_gateway, fake_resource1, fake_resource_version, fake_release):
    resource_id_to_data = {item["id"]: item for item in fake_resource_version.data}
    resource_data = resource_id_to_data[fake_resource1.id]
    auth_config = json.loads(resource_data["contexts"]["resource_auth"]["config"])
    return G(
        ReleasedResource,
        gateway=fake_gateway,
        resource_version_id=fake_resource_version.id,
        resource_id=fake_resource1.id,
        resource_name=fake_resource1.name,
        resource_method=fake_resource1.method,
        resource_path=fake_resource1.path,
        data=resource_data,
        is_public=resource_data.get("is_public", False),
        oauth2_public_client_enabled=auth_config.get("oauth2_public_client_enabled", False),
        oauth2_personal_client_enabled=auth_config.get("oauth2_personal_client_enabled", False),
    )


@pytest.fixture
def fake_resource_doc1(fake_resource1):
    return G(ResourceDoc, gateway=fake_resource1.gateway, resource_id=fake_resource1.id)


@pytest.fixture
def fake_resource_doc2(fake_resource2):
    return G(ResourceDoc, gateway=fake_resource2.gateway, resource_id=fake_resource2.id)


@pytest.fixture
def fake_resource_doc_version(fake_gateway, fake_resource_version, fake_resource_doc1, fake_resource_doc2):
    resource_doc_version = G(ResourceDocVersion, gateway=fake_gateway, resource_version=fake_resource_version)
    resource_doc_version.data = ResourceDocVersionHandler().make_version(fake_gateway.id)
    resource_doc_version.save()
    return resource_doc_version


@pytest.fixture
def fake_released_resource_doc(fake_gateway, fake_resource_version, fake_resource_doc_version, fake_resource1):
    resource_id_to_data = {item["resource_id"]: item for item in fake_resource_doc_version.data}
    return G(
        ReleasedResourceDoc,
        gateway=fake_gateway,
        resource_version_id=fake_resource_version.id,
        resource_id=fake_resource1.id,
        language="zh",
        data=resource_id_to_data[fake_resource1.id],
    )


@pytest.fixture
def fake_openapi_resource_schema_version(fake_resource_version):
    return G(
        OpenAPIResourceSchemaVersion,
        resource_version=fake_resource_version,
        schema={},
    )


@pytest.fixture
def fake_openapi_file_resource_schema_version(fake_resource_version):
    return G(
        OpenAPIFileResourceSchemaVersion,
        gateway=fake_resource_version.gateway,
        resource_version=fake_resource_version,
        schema={},
    )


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


@pytest.fixture
def celery_task_eager_mode(settings):
    settings.CELERY_TASK_ALWAYS_EAGER = True


@pytest.fixture()
def fake_sdk(fake_gateway, fake_resource_version):
    return G(
        GatewaySDK,
        gateway=fake_gateway,
        resource_version=fake_resource_version,
        language="python",
        is_recommended=True,
        is_public=True,
        _config="{}",
    )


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


@shared_task(name="testing.mock")
def celery_mock_task_for_testing(celery_task_mocker=None, *args, **kwargs):
    if celery_task_mocker:
        celery_task_mocker(*args, **kwargs)


@pytest.fixture()
def celery_mock_task():
    return celery_mock_task_for_testing


@pytest.fixture()
def echo_plugin_type_schema():
    # apisix echo plugin schema
    return G(
        Schema,
        name="echo_schema",
        _schema=json.dumps(
            {
                "type": "object",
                "properties": {
                    "before_body": {"description": "body before the filter phase.", "type": "string"},
                    "body": {"description": "body to replace upstream response.", "type": "string"},
                    "after_body": {"description": "body after the modification of filter phase.", "type": "string"},
                    "headers": {
                        "description": "new headers for response",
                        "type": "object",
                        "minProperties": 1,
                    },
                },
                "anyOf": [
                    {"required": ["before_body"]},
                    {"required": ["body"]},
                    {"required": ["after_body"]},
                ],
                "minProperties": 1,
            }
        ),
    )


@pytest.fixture()
def echo_plugin_type(echo_plugin_type_schema):
    return G(
        PluginType,
        code="echo",
        name="echo",
        schema=echo_plugin_type_schema,
        is_public=True,
    )


@pytest.fixture()
def echo_plugin(echo_plugin_type, fake_gateway, faker):
    return G(
        PluginConfig,
        gateway=fake_gateway,
        name="echo-plugin",
        type=echo_plugin_type,
        yaml=json.dumps(
            {
                faker.random_element(["before_body", "body", "after_body"]): faker.pystr(),
            }
        ),
    )


@pytest.fixture()
def echo_plugin_stage_binding(echo_plugin, fake_stage):
    return G(
        PluginBinding,
        gateway=echo_plugin.gateway,
        config=echo_plugin,
        scope_type=PluginBindingScopeEnum.STAGE.value,
        scope_id=fake_stage.pk,
    )


@pytest.fixture()
def echo_plugin_resource_binding(echo_plugin, fake_resource):
    return G(
        PluginBinding,
        gateway=echo_plugin.gateway,
        config=echo_plugin,
        scope_type=PluginBindingScopeEnum.RESOURCE.value,
        scope_id=fake_resource.pk,
    )


@pytest.fixture()
def fake_plugin_type_bk_header_rewrite_schema():
    # apisix bk-header-rewrite plugin schema
    return G(
        Schema,
        name="bk_header_rewrite_schema",
        _schema=json.dumps(
            {
                "$comment": "this is a mark for our injected plugin schema",
                "type": "object",
                "description": "new headers for request",
                "minProperties": 1,
                "additionalProperties": False,
                "properties": {
                    "set": {
                        "type": "object",
                        "patternProperties": {"^[^:]+$": {"oneOf": [{"type": "string"}, {"type": "number"}]}},
                    },
                    "remove": {"type": "array", "items": {"type": "string", "pattern": "^[^:]+$"}},
                },
            }
        ),
    )


@pytest.fixture()
def fake_plugin_type_bk_header_rewrite(fake_gateway, fake_plugin_type_bk_header_rewrite_schema):
    return G(
        PluginType,
        code=PluginTypeCodeEnum.BK_HEADER_REWRITE.value,
        name=PluginTypeCodeEnum.BK_HEADER_REWRITE.value,
        is_public=True,
        schema=fake_plugin_type_bk_header_rewrite_schema,
    )


@pytest.fixture
def fake_plugin_bk_header_rewrite(fake_plugin_type_bk_header_rewrite, fake_gateway, faker):
    return G(
        PluginConfig,
        gateway=fake_gateway,
        name="bk-header-rewrite",
        type=fake_plugin_type_bk_header_rewrite,
        yaml=yaml_dumps(
            {
                "set": [{"key": "foo", "value": "bar"}],
                "remove": [{"key": "baz"}],
            }
        ),
    )


@pytest.fixture()
def fake_plugin_stage_bk_header_rewrite_binding(fake_plugin_bk_header_rewrite, fake_stage):
    return G(
        PluginBinding,
        gateway=fake_plugin_bk_header_rewrite.gateway,
        config=fake_plugin_bk_header_rewrite,
        scope_type=PluginBindingScopeEnum.STAGE.value,
        scope_id=fake_stage.pk,
    )


@pytest.fixture()
def fake_plugin_resource_bk_header_rewrite_binding(fake_plugin_bk_header_rewrite, fake_resource):
    return G(
        PluginBinding,
        gateway=fake_plugin_bk_header_rewrite.gateway,
        config=fake_plugin_bk_header_rewrite,
        scope_type=PluginBindingScopeEnum.RESOURCE.value,
        scope_id=fake_resource.pk,
    )


@pytest.fixture()
def fake_plugin_type_bk_cors(fake_plugin_type_bk_header_rewrite_schema):
    return G(
        PluginType,
        code=PluginTypeCodeEnum.BK_CORS.value,
        name=PluginTypeCodeEnum.BK_CORS.value,
        is_public=True,
        schema=fake_plugin_type_bk_header_rewrite_schema,  # 参数暂时用的是 bk-header-rewrite 的schema
    )


@pytest.fixture
def fake_plugin_bk_cors(fake_plugin_type_bk_cors, fake_gateway, faker):
    return G(
        PluginConfig,
        gateway=fake_gateway,
        name="bk-cors",
        type=fake_plugin_type_bk_cors,
        yaml=yaml_dumps(
            {
                "set": [{"key": "foo", "value": "bar"}],
                "remove": [{"key": "baz"}],
            }
        ),
    )


@pytest.fixture()
def fake_plugin_stage_bk_cors_binding(fake_plugin_bk_cors, fake_stage):
    return G(
        PluginBinding,
        gateway=fake_plugin_bk_cors.gateway,
        config=fake_plugin_bk_cors,
        scope_type=PluginBindingScopeEnum.STAGE.value,
        scope_id=fake_stage.pk,
    )


@pytest.fixture()
def fake_plugin_resource_bk_cors_binding(fake_plugin_bk_cors, fake_resource):
    return G(
        PluginBinding,
        gateway=fake_plugin_bk_cors.gateway,
        config=fake_plugin_bk_cors,
        scope_type=PluginBindingScopeEnum.RESOURCE.value,
        scope_id=fake_resource.pk,
    )


@pytest.fixture()
def fake_plugin_check_changed(fake_plugin_type_bk_header_rewrite, fake_gateway):
    return G(
        PluginConfig,
        gateway=fake_gateway,
        name="bk-test",
        type=fake_plugin_type_bk_header_rewrite,
        yaml=yaml_dumps(
            {
                "set": [{"key": "foo", "value": "bar"}],
                "remove": [{"key": "baz"}],
            }
        ),
    )


@pytest.fixture()
def fake_plugin_check_changed_binding(fake_plugin_bk_header_rewrite, fake_plugin_check_changed, fake_stage):
    bangding1 = G(
        PluginBinding,
        gateway=fake_plugin_bk_header_rewrite.gateway,
        config=fake_plugin_bk_header_rewrite,
        scope_type=PluginBindingScopeEnum.STAGE.value,
        scope_id=fake_stage.pk,
    )

    bangding2 = G(
        PluginBinding,
        gateway=fake_plugin_check_changed.gateway,
        config=fake_plugin_check_changed,
        scope_type=PluginBindingScopeEnum.STAGE.value,
        scope_id=fake_stage.pk,
    )
    return [bangding1, bangding2]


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
def fake_resource_doc(faker, fake_resource):
    return G(
        ResourceDoc,
        gateway=fake_resource.gateway,
        resource_id=fake_resource.id,
        language=faker.random_element(
            ["en", "zh"],
        ),
    )


@pytest.fixture
def fake_resource_swagger():
    return json.dumps(
        {
            "swagger": "2.0",
            "basePath": "/",
            "info": {
                "version": "1.0.0",
                "title": "API Gateway Swagger",
            },
            "schemes": ["http"],
            "paths": {
                "/http/get/mapping/{userId}": {
                    "get": {
                        "operationId": "http_get_mapping_user_id",
                        "description": "test",
                        "tags": ["pet"],
                        "schemes": ["http"],
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "allowApplyPermission": True,
                            "matchSubpath": True,
                            "backend": {
                                "name": "default",
                                "path": "/hello/",
                                "method": "get",
                                "matchSubpath": True,
                                "timeout": 30,
                            },
                        },
                    },
                },
                "/echo": {
                    "get": {
                        "operationId": "echo",
                        "description": "test",
                        "tags": ["pet"],
                        "schemes": ["http"],
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "allowApplyPermission": True,
                            "matchSubpath": True,
                            "backend": {
                                "name": "default",
                                "path": "/hello/2",
                                "method": "get",
                                "matchSubpath": True,
                                "timeout": 30,
                            },
                        },
                    },
                },
            },
        }
    )


@pytest.fixture
def fake_err_resource_swagger():
    return json.dumps(
        {
            "openapi": "3.0.3",
            "info": {
                "title": "custom-demo",
                "version": "1.0.0",
                "description": "这是应用 bk_apigateway 的 API 网关。由网关开发框架自动注册。",
            },
            "paths": {
                "/api/v1/demo/{id}/": {
                    "get": {
                        "operationId": "v1_demo_retrieve",
                        "description": "这是一个 demo api",
                        "parameters": [
                            {"in": "path", "name": "id", "schema": {"type": "integer"}, "required": True},
                            {
                                "in": "query",
                                "name": "name",
                                "schema": {"type": "string", "maxLength": 100, "minLength": 1},
                                "required": True,
                            },
                        ],
                        "tags": ["open"],
                        "security": [{"ApiGatewayJWTAuthentication": []}],
                        "responses": {
                            "200": {
                                "content": {
                                    "application/json": {
                                        "schema": {"$ref": "#/components/schemas/DemoRetrieveOutputSLZ"},
                                        "examples": {
                                            "Example": {
                                                "value": {"message": "hello, world, and my id is 1"},
                                                "summary": "example",
                                            }
                                        },
                                    }
                                },
                                "description": "",
                            }
                        },
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "matchSubpath": True,
                            "backend": {
                                "method": "get",
                                "path": "/api/v1/demo/{id}/",
                                "matchSubpath": True,
                                "timeout": 0,
                            },
                            "pluginConfigs": [
                                {
                                    "type": "bk-header-rewrite",
                                    "yaml": "remove:\n- X-Bar\nset:\n- key: X-Foo\n  value: test\n",
                                }
                            ],
                            "allowApplyPermission": True,
                            "authConfig": {
                                "userVerifiedRequired": True,
                                "appVerifiedRequired": True,
                                "resourcePermissionRequired": True,
                            },
                            "descriptionEn": "this is a demo api",
                        },
                    }
                }
            },
            "components": {
                "schemas": {
                    "DemoRetrieveOutputSLZ": {
                        "type": "object",
                        "properties": {"message": {"type": "string"}},
                        "required": ["message"],
                    }
                },
                "securitySchemes": {
                    "ApiGatewayJWTAuthentication": {"type": "apiKey", "in": "header", "name": "X-BKAPI-JWT"}
                },
            },
        }
    )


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
def fake_resource_dict():
    return {
        "method": "POST",
        "path": "/users",
        "match_subpath": False,
        "enable_websocket": False,
        "name": "add_user",
        "description": "创建新用户",
        "description_en": "Adds a new user",
        "labels": ["testing"],
        "is_public": True,
        "allow_apply_permission": True,
        "backend": {
            "name": "default",
            "config": {
                "method": "POST",
                "path": "/users",
                "match_subpath": False,
                "timeout": 0,
            },
        },
        "auth_config": {
            "auth_verified_required": True,
        },
    }


@pytest.fixture
def fake_plugin_config(faker):
    return PluginConfig(
        pk=1,
        name="cors",
        type=PluginType(code="bk-cors"),
        yaml="allow_origins:\n- '*'",
    )


@pytest.fixture
def fake_resource_data(faker):
    return ResourceData(
        resource=None,
        name=faker.pystr(),
        description=faker.pystr(),
        method="GET",
        path=faker.pystr(),
        auth_config=ResourceAuthConfig(),
        backend_config=ResourceBackendConfig(method="GET", path=faker.pystr()),
    )
