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
from datetime import timedelta
from typing import TypedDict

import pytest
from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone
from django_dynamic_fixture import G

from apigateway.apps.data_plane.constants import DataPlaneStatusEnum
from apigateway.apps.data_plane.models import DataPlane, GatewayDataPlaneBinding
from apigateway.apps.gateway.models import GatewayAppBinding
from apigateway.apps.metrics.models import StatisticsGatewayRequestByDay
from apigateway.apps.monitor.models import AlarmStrategy
from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.apps.skill.constants import SkillStatusEnum
from apigateway.apps.skill.models import SkillMetadata, SkillVersion
from apigateway.apps.support.models import ReleasedResourceDoc
from apigateway.biz.gateway import OPERATION_STATUS_DELTA_DAYS, GatewayHandler
from apigateway.biz.iam.constants import BK_IAM_V4_SYSTEM_ID
from apigateway.common.exceptions import RequestValidationError
from apigateway.core.constants import (
    ContextScopeTypeEnum,
    ContextTypeEnum,
    GatewayKindEnum,
    GatewayOperationStatusEnum,
    GatewayStatusEnum,
    GatewayTypeEnum,
    StageStatusEnum,
)
from apigateway.core.models import (
    JWT,
    Context,
    Gateway,
    GatewayRelatedApp,
    Release,
    Resource,
    Stage,
)
from apigateway.tests.biz.skill.conftest import create_skill


class _ResourceCountCase(TypedDict):
    gateway_ids: list[int]
    expected: dict[int, int]


class TestGatewayHandler:
    @pytest.fixture(autouse=True)
    def setup_fixtures(self):
        self.gateway = G(Gateway, created_by="admin", tenant_mode="single", tenant_id="default")

    def test_get_gateways_by_user(self):
        gateway_1 = G(Gateway, tenant_mode="single", tenant_id="default")
        gateway_2 = G(Gateway, tenant_mode="single", tenant_id="default")
        gateway_3 = G(Gateway, tenant_mode="single", tenant_id="abc")
        gateway_4 = G(Gateway, tenant_mode="single", tenant_id="system")
        gateway_5 = G(Gateway, tenant_mode="global", tenant_id="")
        for gateway, username, role in [
            (gateway_1, "admin1", GatewayRoleEnum.ADMINISTRATOR.value),
            (gateway_2, "admin1", GatewayRoleEnum.ADMINISTRATOR.value),
            (gateway_2, "admin2", GatewayRoleEnum.OPERATOR.value),
            (gateway_3, "admin3", GatewayRoleEnum.ADMINISTRATOR.value),
            (gateway_4, "admin4", GatewayRoleEnum.ADMINISTRATOR.value),
            (gateway_5, "admin4", GatewayRoleEnum.OPERATOR.value),
        ]:
            G(GatewayMember, gateway=gateway, username=username, role=role)

        gateways = GatewayHandler.list_gateways_by_user("admin1", "default")
        assert len(gateways) >= 2

        gateways = GatewayHandler.list_gateways_by_user("admin2", "default")
        assert len(gateways) == 0

        gateways = GatewayHandler.list_gateways_by_user(
            "admin2",
            "default",
            roles=(GatewayRoleEnum.OPERATOR.value,),
        )
        assert len(gateways) == 1

        gateways = GatewayHandler.list_gateways_by_user("not_exist_user", "default")
        assert len(gateways) == 0

        gateways = GatewayHandler.list_gateways_by_user("admin1", "not_exit_tenant")
        assert len(gateways) == 0

        # other tenant
        gateways = GatewayHandler.list_gateways_by_user("admin3", "abc")
        assert len(gateways) == 1
        # system tenant: admin role can only get single-tenant gateway
        gateways = GatewayHandler.list_gateways_by_user("admin4", "system")
        assert len(gateways) == 1

    def test_get_stages_with_release_status(self, fake_gateway):
        Gateway.objects.filter(id=fake_gateway.id).update(status=GatewayStatusEnum.ACTIVE.value)
        stage_1 = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        stage_2 = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)

        G(Release, gateway=fake_gateway, stage=stage_1)
        expected = {
            fake_gateway.id: [
                {
                    "id": stage_1.id,
                    "name": stage_1.name,
                    "released": True,
                },
                {
                    "id": stage_2.id,
                    "name": stage_2.name,
                    "released": False,
                },
            ]
        }

        result = GatewayHandler.get_stages_with_release_status([fake_gateway.id])
        result[fake_gateway.id] = sorted(result[fake_gateway.id], key=lambda x: x["id"])
        assert result == expected

    def test_list_public_released_gateways_excludes_unreleased(self, fake_gateway):
        unreleased = G(Gateway, status=GatewayStatusEnum.ACTIVE.value, is_public=True)
        released = G(Gateway, status=GatewayStatusEnum.ACTIVE.value, is_public=True)
        inactive = G(Gateway, status=GatewayStatusEnum.INACTIVE.value, is_public=True)
        G(Release, gateway=released)
        G(Release, gateway=inactive)

        gateway_ids = list(GatewayHandler.list_public_released_gateways().values_list("id", flat=True))

        assert released.id in gateway_ids
        assert unreleased.id not in gateway_ids
        assert inactive.id not in gateway_ids

    @pytest.mark.parametrize("has_created_time", [True, False])
    def test_get_operation_statuses_checks_recent_start_time_only(self, has_created_time):
        now = timezone.now()
        gateway = G(
            Gateway,
            status=GatewayStatusEnum.ACTIVE.value,
            created_time=now - timedelta(days=OPERATION_STATUS_DELTA_DAYS + 1),
        )
        G(
            StatisticsGatewayRequestByDay,
            gateway_id=gateway.id,
            start_time=now - timedelta(days=1),
            end_time=now + timedelta(days=1),
            stage_name="prod",
            resource_id=1,
        )

        if not has_created_time:
            Gateway.objects.filter(pk=gateway.pk).update(created_time=None)
            gateway.refresh_from_db()

        result = GatewayHandler.get_operation_statuses([gateway])

        assert result[gateway.id]["status"] == GatewayOperationStatusEnum.ACTIVE.value

    @pytest.mark.parametrize(
        "user_conf, api_type, allow_update_api_auth, unfiltered_sensitive_keys, allow_auth_from_params, allow_delete_sensitive_params, expected",
        [
            # update user_conf
            (
                {
                    "from_username": False,
                },
                None,
                None,
                None,
                None,
                None,
                {
                    "user_auth_type": "default",
                    "api_type": GatewayTypeEnum.CLOUDS_API.value,
                    "allow_update_api_auth": True,
                    "user_conf": {
                        "user_type": "default",
                        "from_bk_token": True,
                        "from_username": False,
                    },
                    "unfiltered_sensitive_keys": [],
                },
            ),
            # update api_type
            (
                None,
                GatewayTypeEnum.OFFICIAL_API,
                None,
                None,
                None,
                None,
                {
                    "user_auth_type": "default",
                    "api_type": GatewayTypeEnum.OFFICIAL_API.value,
                    "allow_update_api_auth": True,
                    "user_conf": {
                        "user_type": "default",
                        "from_bk_token": True,
                        "from_username": True,
                    },
                    "unfiltered_sensitive_keys": [],
                },
            ),
            # update allow_update_api_auth
            (
                None,
                None,
                False,
                None,
                None,
                None,
                {
                    "user_auth_type": "default",
                    "api_type": GatewayTypeEnum.CLOUDS_API.value,
                    "allow_update_api_auth": False,
                    "user_conf": {
                        "user_type": "default",
                        "from_bk_token": True,
                        "from_username": True,
                    },
                    "unfiltered_sensitive_keys": [],
                },
            ),
            (
                {
                    "from_username": False,
                    "not_exist_field": True,
                },
                GatewayTypeEnum.OFFICIAL_API,
                False,
                None,
                None,
                None,
                {
                    "user_auth_type": "default",
                    "api_type": GatewayTypeEnum.OFFICIAL_API.value,
                    "allow_update_api_auth": False,
                    "user_conf": {
                        "user_type": "default",
                        "from_bk_token": True,
                        "from_username": False,
                    },
                    "unfiltered_sensitive_keys": [],
                },
            ),
            # update unfiltered_sensitive_keys/allow_auth_from_params=True/allow_delete_sensitive_params=True
            (
                None,
                None,
                None,
                ["bk_token", "bk_app_secret"],
                True,
                True,
                {
                    "user_auth_type": "default",
                    "api_type": GatewayTypeEnum.CLOUDS_API.value,
                    "allow_update_api_auth": True,
                    "user_conf": {
                        "user_type": "default",
                        "from_bk_token": True,
                        "from_username": True,
                    },
                    "unfiltered_sensitive_keys": ["bk_token", "bk_app_secret"],
                    "allow_auth_from_params": True,
                    "allow_delete_sensitive_params": True,
                },
            ),
            # update allow_auth_from_params=False/allow_delete_sensitive_params=False
            (
                None,
                None,
                None,
                None,
                False,
                False,
                {
                    "user_auth_type": "default",
                    "api_type": GatewayTypeEnum.CLOUDS_API.value,
                    "allow_update_api_auth": True,
                    "user_conf": {
                        "user_type": "default",
                        "from_bk_token": True,
                        "from_username": True,
                    },
                    "unfiltered_sensitive_keys": [],
                    "allow_auth_from_params": False,
                    "allow_delete_sensitive_params": False,
                },
            ),
        ],
    )
    def test_save_auth_config(
        self,
        mocker,
        fake_gateway,
        user_conf,
        api_type,
        allow_update_api_auth,
        unfiltered_sensitive_keys,
        allow_auth_from_params,
        allow_delete_sensitive_params,
        expected,
    ):
        mocker.patch(
            "apigateway.biz.gateway.gateway.GatewayHandler.get_gateway_auth_config",
            return_value={
                "user_auth_type": "default",
                "api_type": GatewayTypeEnum.CLOUDS_API.value,
                "unfiltered_sensitive_keys": [],
                "allow_update_api_auth": True,
                "user_conf": {
                    "user_type": "default",
                    "from_bk_token": True,
                    "from_username": True,
                },
            },
        )

        result, _ = GatewayHandler.save_auth_config(
            fake_gateway.id,
            user_auth_type="default",
            user_conf=user_conf,
            api_type=api_type,
            allow_update_api_auth=allow_update_api_auth,
            unfiltered_sensitive_keys=unfiltered_sensitive_keys,
            allow_auth_from_params=allow_auth_from_params,
            allow_delete_sensitive_params=allow_delete_sensitive_params,
        )
        assert result.scope_type == ContextScopeTypeEnum.GATEWAY.value
        assert result.type == ContextTypeEnum.GATEWAY_AUTH.value
        assert result.scope_id == fake_gateway.id
        assert result.config == expected

    def test_save_auth_config_does_not_update_gateway_is_official(self, fake_gateway):
        fake_gateway.is_official = True
        fake_gateway.save()

        GatewayHandler.save_auth_config(fake_gateway.id, user_auth_type="default", api_type=GatewayTypeEnum.CLOUDS_API)

        fake_gateway.refresh_from_db()
        assert fake_gateway.is_official is True

    def test_save_related_data(self, mocker, fake_gateway):
        mocker.patch(
            "apigateway.biz.gateway.gateway.GatewayAuthConfig.config",
            new_callable=mocker.PropertyMock(
                return_value={
                    "user_auth_type": "default",
                    "api_type": GatewayTypeEnum.CLOUDS_API.value,
                    "unfiltered_sensitive_keys": [],
                    "allow_update_api_auth": True,
                    "allow_auth_from_params": False,
                    "allow_delete_sensitive_params": False,
                    "user_conf": {
                        "user_type": "default",
                        "from_bk_token": True,
                        "from_bk_username": False,
                    },
                }
            ),
        )
        GatewayHandler.save_related_data(
            fake_gateway,
            "default",
            "admin",
            "test",
            allow_auth_from_params=False,
            allow_delete_sensitive_params=False,
            app_codes_to_binding=["app1"],
        )

        context = Context.objects.filter(
            scope_type=ContextScopeTypeEnum.GATEWAY.value,
            type=ContextTypeEnum.GATEWAY_AUTH.value,
            scope_id=fake_gateway.id,
        ).get()
        assert context.config["allow_auth_from_params"] is False
        assert context.config["allow_delete_sensitive_params"] is False

        assert JWT.objects.filter(gateway=fake_gateway).exists()
        assert Stage.objects.filter(gateway=fake_gateway).exists()
        assert AlarmStrategy.objects.filter(gateway=fake_gateway).exists()
        assert GatewayRelatedApp.objects.filter(gateway=fake_gateway, bk_app_code="test").exists()
        assert GatewayAppBinding.objects.filter(gateway=fake_gateway).exists()

    def test_delete_gateway(
        self,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_version,
        fake_openapi_resource_schema_version,
        fake_openapi_file_resource_schema_version,
        fake_release,
        echo_plugin,
        echo_plugin_stage_binding,
        echo_plugin_resource_binding,
    ):
        GatewayHandler.delete_gateway(gateway_id=fake_gateway.pk)

        for model in [
            fake_stage,
            fake_resource,
            fake_resource_version,
            fake_release,
            echo_plugin,
            echo_plugin_stage_binding,
            echo_plugin_resource_binding,
        ]:
            with pytest.raises(ObjectDoesNotExist):
                model.refresh_from_db()

    def test_delete_gateway_cascades_gateway_skills(self, fake_gateway):
        published = create_skill("published", gateway=fake_gateway)
        archived = create_skill("archived", gateway=fake_gateway)
        SkillMetadata.objects.filter(id=archived.id).update(status=SkillStatusEnum.ARCHIVED.value)
        other = create_skill("published", gateway=G(Gateway, name="other-gateway"))
        platform = create_skill("platform-skill")

        GatewayHandler.delete_gateway(gateway_id=fake_gateway.pk)

        assert not SkillMetadata.objects.filter(id__in=[published.id, archived.id]).exists()
        assert not SkillVersion.objects.filter(metadata_id__in=[published.id, archived.id]).exists()
        assert set(SkillMetadata.objects.values_list("id", flat=True)) == {other.id, platform.id}

    def test_delete_gateway_revokes_member_authorizations(self, settings, mocker, fake_gateway):
        settings.BK_IAM_V4_ENABLED = True
        G(
            GatewayMember,
            gateway=fake_gateway,
            username="alice",
            role=GatewayRoleEnum.ADMINISTRATOR.value,
        )
        revoke_authorization = mocker.patch(
            "apigateway.biz.iam.authorization.revoke_authorization",
        )

        GatewayHandler.delete_gateway(fake_gateway.id, operated_by="request-user")

        revoke_authorization.assert_called_once_with(
            [
                {
                    "subject": {"type": "user", "id": "admin"},
                    "role_id": GatewayRoleEnum.ADMINISTRATOR.value,
                    "related_resource_type_id": "gateway",
                    "resources": [{"type": "gateway", "id": str(fake_gateway.id)}],
                },
                {
                    "subject": {"type": "user", "id": "alice"},
                    "role_id": GatewayRoleEnum.ADMINISTRATOR.value,
                    "related_resource_type_id": "gateway",
                    "resources": [{"type": "gateway", "id": str(fake_gateway.id)}],
                },
            ],
            "request-user",
            tenant_id="default",
        )

    def test_delete_gateway_does_not_call_iam_when_disabled(self, settings, mocker, fake_gateway):
        settings.BK_IAM_V4_ENABLED = False
        apply_snapshots = mocker.patch(
            "apigateway.biz.gateway.gateway.apply_gateway_member_snapshots_to_iam",
        )

        GatewayHandler.delete_gateway(fake_gateway.id)

        apply_snapshots.assert_not_called()

    def test_delete_gateway_rolls_back_local_deletions_when_iam_fails(self, settings, mocker, fake_gateway):
        settings.BK_IAM_V4_ENABLED = True
        GatewayHandler.save_auth_config(fake_gateway.id, user_auth_type="default")
        context = Context.objects.get(
            scope_type=ContextScopeTypeEnum.GATEWAY.value,
            type=ContextTypeEnum.GATEWAY_AUTH.value,
            scope_id=fake_gateway.id,
        )
        member = G(
            GatewayMember,
            gateway=fake_gateway,
            username="alice",
            role=GatewayRoleEnum.ADMINISTRATOR.value,
        )
        mocker.patch(
            "apigateway.biz.gateway.gateway.apply_gateway_member_snapshots_to_iam",
            side_effect=RuntimeError("IAM unavailable"),
        )

        with pytest.raises(RuntimeError, match="IAM unavailable"):
            GatewayHandler.delete_gateway(fake_gateway.id)

        assert Gateway.objects.filter(id=fake_gateway.id).exists()
        assert Context.objects.filter(id=context.id).exists()
        assert GatewayMember.objects.filter(id=member.id).exists()

    def test_delete_gateway_restores_iam_when_final_delete_fails(self, settings, mocker, fake_gateway):
        settings.BK_IAM_V4_ENABLED = True
        settings.ENABLE_MULTI_TENANT_MODE = True
        fake_gateway.tenant_mode = "global"
        fake_gateway.tenant_id = ""
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
        G(
            GatewayMember,
            gateway=fake_gateway,
            username="alice",
            role=GatewayRoleEnum.ADMINISTRATOR.value,
        )
        revoke_authorization = mocker.patch("apigateway.biz.iam.authorization.revoke_authorization")
        add_authorization = mocker.patch("apigateway.biz.iam.authorization.add_authorization")
        mocker.patch.object(Gateway, "delete", side_effect=RuntimeError("delete failed"))

        with pytest.raises(RuntimeError, match="delete failed"):
            GatewayHandler.delete_gateway(fake_gateway.id, operated_by="request-user")

        revoke_authorization.assert_called_once()
        add_authorization.assert_called_once()
        assert revoke_authorization.call_args.kwargs == {"tenant_id": "system"}
        assert add_authorization.call_args.kwargs == {
            "tenant_id": "system",
            "skip_missing_users": False,
            "gateway_id": fake_gateway.id,
            "gateway_name": fake_gateway.name,
        }
        assert Gateway.objects.filter(id=fake_gateway.id).exists()

    def test_delete_gateway_revokes_iam_when_operated_by_is_omitted(self, settings, mocker, fake_gateway):
        settings.BK_IAM_V4_ENABLED = True
        apply_snapshots = mocker.patch(
            "apigateway.biz.gateway.gateway.apply_gateway_member_snapshots_to_iam",
        )

        GatewayHandler.delete_gateway(fake_gateway.id)

        apply_snapshots.assert_called_once()
        assert apply_snapshots.call_args.args[3] == BK_IAM_V4_SYSTEM_ID

    def test_get_docs_url(self, settings, fake_gateway, fake_stage, fake_resource_version):
        settings.API_DOCS_URL_TMPL = "http://apigw.example.com/docs/{api_name}"
        result = GatewayHandler.get_docs_url(fake_gateway)
        assert result == ""

        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=fake_resource_version)
        G(ReleasedResourceDoc, gateway=fake_gateway)
        result = GatewayHandler.get_docs_url(fake_gateway)
        assert result == f"http://apigw.example.com/docs/{fake_gateway.name}"

        fake_gateway.status = 0
        result = GatewayHandler.get_docs_url(fake_gateway)
        assert result == ""

        fake_gateway.is_public = False
        result = GatewayHandler.get_docs_url(fake_gateway)
        assert result == ""

    def test_get_gateway_id_to_bk_api_url_tmpl(self, mocker, settings):
        settings.BK_API_URL_TMPL = "http://default.example.com/{api_name}"
        mock_logger_warning = mocker.patch("apigateway.biz.gateway.gateway.logger.warning")
        gateway_with_multiple_data_planes = G(Gateway, tenant_mode="single", tenant_id="default")
        gateway_with_empty_data_plane_tmpl = G(Gateway, tenant_mode="single", tenant_id="default")
        gateway_without_data_plane = G(Gateway, tenant_mode="single", tenant_id="default")
        first_data_plane = G(DataPlane, name="dp-first", bk_api_url_tmpl="http://first.example.com/{api_name}")
        second_data_plane = G(DataPlane, name="dp-second", bk_api_url_tmpl="http://second.example.com/{api_name}")
        empty_tmpl_data_plane = G(DataPlane, name="dp-empty", bk_api_url_tmpl="")

        G(GatewayDataPlaneBinding, gateway=gateway_with_multiple_data_planes, data_plane=first_data_plane)
        G(GatewayDataPlaneBinding, gateway=gateway_with_multiple_data_planes, data_plane=second_data_plane)
        G(GatewayDataPlaneBinding, gateway=gateway_with_empty_data_plane_tmpl, data_plane=empty_tmpl_data_plane)

        result = GatewayHandler.get_gateway_id_to_bk_api_url_tmpl(
            [
                gateway_with_multiple_data_planes.id,
                gateway_with_empty_data_plane_tmpl.id,
                gateway_without_data_plane.id,
            ]
        )

        assert result == {
            gateway_with_multiple_data_planes.id: first_data_plane.bk_api_url_tmpl,
            gateway_with_empty_data_plane_tmpl.id: settings.BK_API_URL_TMPL,
            gateway_without_data_plane.id: settings.BK_API_URL_TMPL,
        }
        assert mock_logger_warning.call_count == 2
        warning_gateway_ids = {call.args[1] for call in mock_logger_warning.call_args_list}
        assert warning_gateway_ids == {
            gateway_with_empty_data_plane_tmpl.id,
            gateway_without_data_plane.id,
        }

    def test_get_resource_count(self):
        gateway_1 = G(Gateway)
        gateway_2 = G(Gateway)
        gateway_3 = G(Gateway)

        G(Resource, gateway=gateway_1)
        G(Resource, gateway=gateway_1)
        G(Resource, gateway=gateway_2)

        data: list[_ResourceCountCase] = [
            {
                "gateway_ids": [gateway_1.id, gateway_2.id, gateway_3.id],
                "expected": {
                    gateway_1.id: 2,
                    gateway_2.id: 1,
                },
            },
            {
                "gateway_ids": [gateway_1.id, gateway_2.id],
                "expected": {
                    gateway_1.id: 2,
                    gateway_2.id: 1,
                },
            },
        ]

        for test in data:
            result = GatewayHandler.get_resource_count(test["gateway_ids"])
            assert result == test["expected"]

    def test_bind_to_data_planes(self):
        gateway = G(Gateway, tenant_mode="single", tenant_id="default")
        dp1 = G(DataPlane, name="dp-1", status=DataPlaneStatusEnum.ACTIVE.value)
        dp2 = G(DataPlane, name="dp-2", status=DataPlaneStatusEnum.ACTIVE.value)

        GatewayHandler.bind_to_data_planes(
            gateway=gateway,
            data_plane_ids=[dp1.id, dp2.id],
            username="admin",
        )

        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway, data_plane=dp1).exists()
        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway, data_plane=dp2).exists()

    def test_bind_to_data_planes_skips_missing(self):
        gateway = G(Gateway, tenant_mode="single", tenant_id="default")
        dp = G(DataPlane, name="dp-exists", status=DataPlaneStatusEnum.ACTIVE.value)

        GatewayHandler.bind_to_data_planes(
            gateway=gateway,
            data_plane_ids=[dp.id, 99999],
            username="admin",
        )

        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway, data_plane=dp).exists()
        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway).count() == 1

    def test_bind_to_data_planes_idempotent(self):
        gateway = G(Gateway, tenant_mode="single", tenant_id="default")
        dp = G(DataPlane, name="dp-idem", status=DataPlaneStatusEnum.ACTIVE.value)

        GatewayHandler.bind_to_data_planes(gateway=gateway, data_plane_ids=[dp.id], username="admin")
        GatewayHandler.bind_to_data_planes(gateway=gateway, data_plane_ids=[dp.id], username="admin")

        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway, data_plane=dp).count() == 1

    def test_bind_ai_gateway_rejects_older_data_plane(self):
        gateway = G(Gateway, kind=GatewayKindEnum.AI.value, tenant_mode="single", tenant_id="default")
        data_plane = G(DataPlane, name="apisix-3-13", apisix_version="3.13")

        with pytest.raises(RequestValidationError, match="APISIX 3.16 or later"):
            GatewayHandler.bind_to_data_planes(gateway=gateway, data_plane_ids=[data_plane.id])

        assert not GatewayDataPlaneBinding.objects.filter(gateway=gateway).exists()
