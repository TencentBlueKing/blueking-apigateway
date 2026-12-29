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
import datetime
import json
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from django.urls import path
from django_dynamic_fixture import G
from drf_spectacular.generators import SchemaGenerator
from jsonschema.exceptions import ValidationError
from jsonschema.validators import validate
from openapi_schema_to_json_schema import to_json_schema

from apigateway.apis.web.release.views import ProgrammableDeployRetrieveApi
from apigateway.apps.openapi.models import OpenAPIResourceSchemaVersion
from apigateway.core.constants import PublishEventNameTypeEnum, PublishEventStatusTypeEnum
from apigateway.core.models import PublishEvent, Release, ReleaseHistory, ResourceVersion, Stage
from apigateway.tests.utils.testing import dummy_time
from apigateway.utils.time import now_datetime

pytestmark = pytest.mark.django_db


def test_programmable_deploy_retrieve_api_description():
    document = SchemaGenerator(
        patterns=[path("deploy/<str:deploy_id>/", ProgrammableDeployRetrieveApi.as_view())]
    ).get_schema(public=True)
    schema = document["paths"]["/deploy/{deploy_id}/"]["get"]
    assert schema["description"] == "可编程网关 PaaS 部署详情查询"


class TestReleaseCreateApi:
    def test_rejects_release_while_stage_operation_is_running(
        self,
        request_view,
        fake_admin_user,
        fake_gateway,
        fake_stage,
        fake_resource_version,
        fake_release_history,
        fake_publish_event,
        mocker,
    ):
        fake_publish_event.created_time = now_datetime()
        fake_publish_event.save(update_fields=["created_time"])
        mocker.patch("apigateway.apis.web.release.views.stage_publish_lock", return_value=MagicMock())
        mocker.patch(
            "apigateway.apis.web.release.views.release_biz.release_gateway",
            return_value=fake_release_history,
        )

        response = request_view(
            method="POST",
            view_name="gateway.release.create",
            gateway=fake_gateway,
            path_params={"gateway_id": fake_gateway.id},
            data={
                "stage_id": fake_stage.id,
                "resource_version_id": fake_resource_version.id,
            },
            user=fake_admin_user,
        )

        assert response.status_code == 400
        assert response.json()["error"] == {
            "code": "FAILED_PRECONDITION",
            "message": "当前环境正在发布或下架，请稍后再试。",
            "data": None,
        }

    def test_release_delegates_stage_version_and_returns_history(
        self, request_view, fake_admin_user, mocker, fake_gateway, fake_resource_version, fake_stage
    ):
        history = G(
            ReleaseHistory,
            gateway=fake_gateway,
            stage=fake_stage,
            resource_version=fake_resource_version,
            created_time=dummy_time.time,
        )
        mocker.patch("apigateway.apis.web.release.views.stage_publish_lock", return_value=MagicMock())
        mocker.patch(
            "apigateway.apis.web.release.views.release_biz.ReleaseHandler.batch_get_stage_release_status",
            return_value={},
        )
        release = mocker.patch("apigateway.apis.web.release.views.release_biz.release_gateway", return_value=history)
        response = request_view(
            method="POST",
            view_name="gateway.release.create",
            gateway=fake_gateway,
            path_params={"gateway_id": fake_gateway.id},
            user=fake_admin_user,
            data={
                "stage_id": fake_stage.id,
                "resource_version_id": fake_resource_version.id,
                "comment": "release test",
            },
        )
        assert response.status_code == 200
        release.assert_called_once_with(
            gateway=fake_gateway,
            stage_id=fake_stage.id,
            resource_version_id=fake_resource_version.id,
            comment="release test",
            username=fake_admin_user.username,
        )
        assert response.json()["data"]["id"] == history.id


class TestReleaseAvailableResourceListApi:
    def test_list(self, request_view, fake_gateway, fake_stage):
        stage_1 = G(Stage, gateway=fake_gateway, name="prod", status=0)
        resource_version = G(
            ResourceVersion,
            gateway=fake_gateway,
            _data=json.dumps(
                [
                    {
                        "id": 1,
                        "name": "test",
                        "method": "get",
                        "path": "/test/",
                        "description": "test...",
                        "description_en": "",
                        "match_subpath": "",
                        "is_public": True,
                        "allow_apply_permission": True,
                        "disabled_stages": [],
                        "contexts": {
                            "resource_auth": {
                                "config": json.dumps(
                                    {
                                        "app_verified_required": True,
                                        "skip_auth_verification": True,
                                        "auth_verified_required": True,
                                        "resource_perm_required": True,
                                        "oauth2_public_client_enabled": True,
                                        "oauth2_personal_client_enabled": False,
                                    }
                                )
                            }
                        },
                        "api_labels": "",
                    }
                ]
            ),
        )

        G(Release, gateway=fake_gateway, stage=stage_1, resource_version=resource_version)

        response = request_view(
            method="GET",
            view_name="gateway.releases.available_resources",
            path_params={"gateway_id": fake_gateway.id, "stage_id": stage_1.id},
        )

        result = response.json()

        assert response.status_code == 200
        assert result == {
            "data": [
                {
                    "id": 1,
                    "name": "test",
                    "description": "test...",
                    "method": "get",
                    "path": "/test/",
                    "kind": "standard",
                    "verified_user_required": False,
                    "verified_app_required": True,
                    "resource_perm_required": True,
                    "oauth2_public_client_enabled": True,
                    "oauth2_personal_client_enabled": False,
                    "is_public": True,
                    "labels": [],
                }
            ]
        }


class TestReleaseResourceSchemaRetrieve:
    def test_retry(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_release,
        fake_resource,
        fake_resource_version,
        fake_resource_schema_with_body,
        request_factory,
    ):
        openapi_schema_version = G(
            OpenAPIResourceSchemaVersion,
            resource_version=fake_resource_version,
            schema=[
                {
                    "resource_id": fake_resource.id,
                    "schema": fake_resource_schema_with_body.schema,
                }
            ],
        )

        resp = request_view(
            method="GET",
            view_name="gateway.releases.available_resource.schema",
            path_params={"gateway_id": fake_gateway.id, "stage_id": fake_stage.id, "resource_id": fake_resource.id},
        )
        result = resp.json()
        assert result["data"]["body_schema"] == fake_resource_schema_with_body.schema["requestBody"]

        json_schema = to_json_schema(
            fake_resource_schema_with_body.schema["requestBody"]["content"]["application/json"]["schema"]
        )

        # 验证生成的示例数据是否符合 JSON Schema
        try:
            validate(instance=result["data"]["body_example"], schema=json_schema)
        except ValidationError as e:
            pytest.fail(f"Example data is invalid: {e}")


class TestReleaseAvailableResourceDocRetrieveApi:
    def test_retrieve_hidden_resource(
        self, request_view, fake_gateway, fake_stage, fake_released_resource, fake_released_resource_doc
    ):
        resource = fake_released_resource
        resource.is_public = False
        resource.data = {**resource.data, "is_public": False}
        resource.save()

        resp = request_view(
            method="GET",
            view_name="gateway.releases.available_resource.doc",
            path_params={
                "gateway_id": fake_gateway.id,
                "stage_id": fake_stage.id,
                "resource_id": resource.resource_id,
            },
        )

        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["method"] == resource.data["method"]
        assert data["resource_url"] in data["content"]

    @pytest.mark.parametrize("target", ["unreleased_stage", "missing_resource"])
    def test_not_found(self, request_view, fake_gateway, fake_stage, fake_released_resource, target):
        stage_id, resource_id = fake_stage.id, fake_released_resource.resource_id
        if target == "unreleased_stage":
            stage_id = G(Stage, gateway=fake_gateway).id
        else:
            resource_id += 1

        resp = request_view(
            method="GET",
            view_name="gateway.releases.available_resource.doc",
            path_params={"gateway_id": fake_gateway.id, "stage_id": stage_id, "resource_id": resource_id},
        )

        assert resp.status_code == 404


class TestReleaseAvailableResourceSDKUsageExampleRetrieveApi:
    def test_retrieve_hidden_resource(
        self, request_view, fake_gateway, fake_stage, fake_released_resource, fake_openapi_resource_schema_version
    ):
        resource = fake_released_resource
        resource.is_public = False
        resource.data = {**resource.data, "is_public": False}
        resource.save()
        schema = {"parameters": [{"in": "query", "name": "page", "example": "sample-page"}]}
        fake_openapi_resource_schema_version.schema = [{"resource_id": resource.resource_id, "schema": schema}]
        fake_openapi_resource_schema_version.save()

        resp = request_view(
            method="GET",
            view_name="gateway.releases.available_resource.sdk_usage_example",
            path_params={
                "gateway_id": fake_gateway.id,
                "stage_id": fake_stage.id,
                "resource_id": resource.resource_id,
            },
            data={"language": "python"},
        )

        assert resp.status_code == 200
        content = resp.json()["data"]["content"]
        assert resource.resource_name in content
        assert "sample-page" in content


class TestReleaseHistoryListApi:
    def test_list(self, request_view, fake_gateway, request_factory):
        stage_1 = G(Stage, gateway=fake_gateway, name="test-01")
        stage_2 = G(Stage, gateway=fake_gateway)

        resource_version = G(ResourceVersion, gateway=fake_gateway)

        history = G(ReleaseHistory, gateway=fake_gateway, stage=stage_1, resource_version=resource_version)

        history = G(
            ReleaseHistory, gateway=fake_gateway, stage=stage_2, resource_version=resource_version, created_by="admin"
        )

        data = [
            (
                {
                    "keyword": "test",
                },
                1,
            ),
            (
                {
                    "stage_id": stage_1.id,
                },
                1,
            ),
            (
                {
                    "created_by": "admin",
                },
                1,
            ),
        ]
        for params, expected_count in data:
            resp = request_view(
                method="GET",
                view_name="gateway.release_histories.list",
                path_params={"gateway_id": fake_gateway.id},
                data=params,
            )

            result = resp.json()
            assert result["data"]["count"] == expected_count

    def test_list_selects_stage_and_resource_version(self, request_view, django_assert_num_queries, fake_gateway):
        for index in range(3):
            stage = G(Stage, gateway=fake_gateway, name=f"stage-{index}")
            resource_version = G(ResourceVersion, gateway=fake_gateway, version=f"1.0.{index}")
            G(ReleaseHistory, gateway=fake_gateway, stage=stage, resource_version=resource_version)

        # Gateway permission now reads the exact administrator membership.
        with django_assert_num_queries(5):
            resp = request_view(
                method="GET",
                view_name="gateway.release_histories.list",
                path_params={"gateway_id": fake_gateway.id},
            )
            result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 3


class TestReleaseHistoryEventsRetrieveAPI:
    def test_retrieve(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway)
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        G(ReleaseHistory, gateway=fake_gateway, created_time=dummy_time.time)
        history = G(
            ReleaseHistory,
            gateway=fake_gateway,
            stage=stage,
            resource_version=resource_version,
            created_time=dummy_time.time,
        )

        event_1 = G(
            PublishEvent,
            publish=history,
            name=PublishEventNameTypeEnum.VALIDATE_CONFIGURATION.value,
            status=PublishEventStatusTypeEnum.FAILURE.value,
            created_time=dummy_time.time + datetime.timedelta(seconds=10),
        )

        resp = request_view(
            method="GET",
            view_name="gateway.release_histories.events",
            path_params={"gateway_id": fake_gateway.id, "history_id": history.id},
        )

        result = resp.json()
        assert resp.status_code == 200
        assert len(result["data"]) >= 1

    def test_retrieve_prefetches_stage_and_resource_version(
        self, request_view, django_assert_num_queries, fake_gateway
    ):
        stage = G(Stage, gateway=fake_gateway)
        resource_version = G(ResourceVersion, gateway=fake_gateway, version="1.0.0")
        history = G(
            ReleaseHistory,
            gateway=fake_gateway,
            stage=stage,
            resource_version=resource_version,
            created_time=dummy_time.time,
        )
        G(
            PublishEvent,
            publish=history,
            name=PublishEventNameTypeEnum.VALIDATE_CONFIGURATION.value,
            status=PublishEventStatusTypeEnum.FAILURE.value,
            created_time=dummy_time.time + datetime.timedelta(seconds=10),
        )

        # Gateway permission now reads the exact administrator membership.
        with django_assert_num_queries(5):
            resp = request_view(
                method="GET",
                view_name="gateway.release_histories.events",
                path_params={"gateway_id": fake_gateway.id, "history_id": history.id},
            )
            result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["stage"] == {"id": stage.id, "name": stage.name}
        assert result["data"]["resource_version_display"] == resource_version.object_display


@pytest.mark.parametrize("age_seconds, allowed", [(60, False), (601, True)])
def test_release_entry_after_missing_events_timeout(
    request_view,
    fake_admin_user,
    fake_gateway,
    fake_stage,
    fake_resource_version,
    fake_release_history,
    mocker,
    age_seconds,
    allowed,
):
    ReleaseHistory.objects.filter(pk=fake_release_history.pk).update(
        created_time=now_datetime() - timedelta(seconds=age_seconds)
    )
    mocker.patch("apigateway.apis.web.release.views.stage_publish_lock", return_value=MagicMock())
    # Only the actual distribution is replaced; the status query and API gate are real.
    release = mocker.patch(
        "apigateway.apis.web.release.views.release_biz.release_gateway", return_value=fake_release_history
    )
    response = request_view(
        method="POST",
        view_name="gateway.release.create",
        gateway=fake_gateway,
        path_params={"gateway_id": fake_gateway.id},
        data={"stage_id": fake_stage.id, "resource_version_id": fake_resource_version.id},
        user=fake_admin_user,
    )
    assert response.status_code == (200 if allowed else 400)
    assert release.call_count == int(allowed)
    if not allowed:
        assert response.json()["error"]["code"] == "FAILED_PRECONDITION"
