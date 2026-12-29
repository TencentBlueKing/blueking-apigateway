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
from unittest.mock import ANY, patch

import pytest
from django.db import connection
from django_dynamic_fixture import G

from apigateway.apps.audit.constants import OpObjectTypeEnum
from apigateway.apps.audit.models import AuditEventLog
from apigateway.apps.data_plane.constants import DataPlaneStatusEnum
from apigateway.apps.data_plane.models import DataPlane, GatewayDataPlaneBinding
from apigateway.apps.gateway.models import GatewayAppBinding
from apigateway.apps.mcp_server.constants import MCPServerStatusEnum
from apigateway.apps.mcp_server.models import MCPServer
from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.gateway import GatewayHandler
from apigateway.core.constants import GatewayKindEnum, GatewayStatusEnum, PublishSourceEnum, StageStatusEnum
from apigateway.core.models import (
    JWT,
    Gateway,
    GatewayRelatedApp,
    PublishEvent,
    Release,
    ReleaseHistory,
    ResourceVersion,
    Stage,
)
from apigateway.service.gateway_jwt import GatewayJWTHandler
from apigateway.tests.utils.testing import create_user


class TestGatewayListCreateApi:
    def test_list(self, request_view, fake_gateway):
        resp = request_view(
            method="GET",
            view_name="gateways.list_create",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) >= 1

    @pytest.mark.parametrize(
        "is_deprecated,deprecated_note",
        [(True, "请迁移至新版网关"), (False, ""), (False, None)],
    )
    def test_list_includes_deprecation(self, request_view, fake_gateway, is_deprecated, deprecated_note):
        fake_gateway.is_deprecated = is_deprecated
        fake_gateway.deprecated_note = deprecated_note
        fake_gateway.save(update_fields=["is_deprecated", "deprecated_note"])

        response = request_view(
            method="GET",
            view_name="gateways.list_create",
            data={"limit": 5, "offset": 0, "ordering": "updated_time"},
        )

        assert response.status_code == 200
        gateways = response.json()["data"]["results"]
        gateway = next(item for item in gateways if item["id"] == fake_gateway.id)
        assert gateway["is_deprecated"] is is_deprecated
        assert gateway["deprecated_note"] == deprecated_note

    def test_list_includes_operator_gateways(self, request_view, fake_gateway, mocker):
        GatewayMember.objects.create(
            gateway=fake_gateway,
            username="operator",
            role=GatewayRoleEnum.OPERATOR.value,
        )
        user = mocker.MagicMock(
            username="operator",
            is_authenticated=True,
            is_anonymous=False,
        )

        response = request_view(
            method="GET",
            view_name="gateways.list_create",
            user=user,
        )

        assert response.status_code == 200
        assert [item["id"] for item in response.json()["data"]["results"]] == [fake_gateway.id]

    def test_create(self, request_view, faker, unique_gateway_name, default_data_plane):
        # 创建页也会为普通网关提交空的 Git 表单。
        data = {
            "name": unique_gateway_name,
            "description": faker.pystr(),
            "maintainers": ["admin"],
            "is_public": False,
            "bk_app_codes": ["app1"],
            "tenant_mode": "single",
            "tenant_id": "default",
            "kind": GatewayKindEnum.NORMAL.value,
            "programmable_gateway_git_info": {"repository": "", "account": "", "password": ""},
        }

        resp = request_view(
            method="POST",
            view_name="gateways.list_create",
            data=data,
        )
        result = resp.json()

        assert resp.status_code == 201

        gateway = Gateway.objects.get(name=unique_gateway_name)
        assert result["data"]["id"] == gateway.id
        assert Stage.objects.filter(gateway=gateway).exists()
        assert JWT.objects.filter(gateway=gateway).count() == 1
        assert GatewayAppBinding.objects.filter(gateway=gateway).count() == 1
        assert gateway.kind == GatewayKindEnum.NORMAL.value
        assert list(
            GatewayMember.objects.filter(
                gateway=gateway,
                role=GatewayRoleEnum.ADMINISTRATOR.value,
            ).values_list("username", flat=True)
        ) == ["admin"]

        auth_config = GatewayHandler.get_gateway_auth_config(gateway.id)
        assert auth_config["allow_auth_from_params"] is False
        assert auth_config["allow_delete_sensitive_params"] is False

        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway, data_plane=default_data_plane).exists()

    @pytest.mark.parametrize("kind", [GatewayKindEnum.NORMAL.value, GatewayKindEnum.AI.value])
    def test_create_ignores_stale_git_form(
        self, request_view, unique_gateway_name, default_data_plane, settings, mocker, kind
    ):
        settings.EDITION = "ee"
        probe = mocker.patch("apigateway.apis.web.gateway.views.check_git_credentials")
        name = f"bkai-{unique_gateway_name}" if kind == GatewayKindEnum.AI.value else unique_gateway_name
        response = request_view(
            method="POST",
            view_name="gateways.list_create",
            data={
                "name": name,
                "maintainers": ["admin"],
                "is_public": False,
                "kind": kind,
                "tenant_mode": "single",
                "tenant_id": "default",
                "programmable_gateway_git_info": {
                    "repository": "https://user@git.example.com/repo.git",
                    "account": "user",
                    "password": "",
                },
            },
        )
        assert response.status_code == 201
        assert Gateway.objects.get(name=name).kind == kind
        probe.assert_not_called()

    def test_create_and_filter_ai_gateway(self, request_view, unique_gateway_name, default_data_plane):
        gateway_name = f"bkai-{unique_gateway_name}"
        response = request_view(
            method="POST",
            view_name="gateways.list_create",
            data={
                "name": gateway_name,
                "description": "AI gateway",
                "maintainers": ["admin"],
                "is_public": False,
                "kind": GatewayKindEnum.AI.value,
                "tenant_mode": "single",
                "tenant_id": "default",
            },
        )

        assert response.status_code == 201
        gateway = Gateway.objects.get(name=gateway_name)
        assert gateway.kind == GatewayKindEnum.AI.value

        response = request_view(
            method="GET",
            view_name="gateways.list_create",
            data={"kind": GatewayKindEnum.AI.value},
        )

        assert response.status_code == 200
        assert [item["id"] for item in response.json()["data"]["results"]] == [gateway.id]

    def test_create_ai_gateway_rejects_older_default_data_plane(
        self, request_view, unique_gateway_name, default_data_plane
    ):
        gateway_name = f"bkai-{unique_gateway_name}"
        DataPlane.objects.filter(id=default_data_plane.id).update(apisix_version="3.13")

        response = request_view(
            method="POST",
            view_name="gateways.list_create",
            data={
                "name": gateway_name,
                "description": "AI gateway",
                "maintainers": ["admin"],
                "is_public": False,
                "kind": GatewayKindEnum.AI.value,
                "tenant_mode": "single",
                "tenant_id": "default",
            },
        )

        assert response.status_code == 400
        assert "APISIX 3.16 or later" in response.json()["error"]["message"]
        assert not Gateway.objects.filter(name=gateway_name).exists()

    @pytest.mark.parametrize("name", ["bkaidev", "bkaidev-demo"])
    def test_create_ai_gateway_allows_implicit_bkaidev_name(self, request_view, name, default_data_plane):
        response = request_view(
            method="POST",
            view_name="gateways.list_create",
            data={
                "name": name,
                "description": "gateway",
                "maintainers": ["admin"],
                "is_public": False,
                "kind": GatewayKindEnum.AI.value,
                "tenant_mode": "single",
                "tenant_id": "default",
            },
        )

        assert response.status_code == 201
        assert Gateway.objects.get(name=name).kind == GatewayKindEnum.AI.value

    def test_create_non_ai_gateway_rejects_bkai_prefix(self, request_view):
        response = request_view(
            method="POST",
            view_name="gateways.list_create",
            data={
                "name": "bkai-demo",
                "description": "gateway",
                "maintainers": ["admin"],
                "is_public": False,
                "kind": GatewayKindEnum.NORMAL.value,
                "tenant_mode": "single",
                "tenant_id": "default",
            },
        )

        assert response.status_code == 400
        assert "前缀【bkai-】仅供 AI 网关使用" in response.json()["error"]["message"]
        assert not Gateway.objects.filter(name="bkai-demo").exists()

    @pytest.mark.parametrize("failure", [200, 302, 401, 403, 404, 429, 500, 418, ConnectionError])
    def test_create_programmable_gateway_git_probe_failure(
        self, request_view, unique_gateway_name, mocker, caplog, failure
    ):
        gateway_name = unique_gateway_name[:16]
        mocker.patch("apigateway.apis.web.gateway.views.settings.EDITION", "ee")
        mocker.patch("apigateway.apis.web.gateway.validators.is_app_code_occupied", return_value=False)
        create_paas_app = mocker.patch("apigateway.apis.web.gateway.views.create_paas_app")
        secret = "secret-user:secret-password/private-repository"
        mocker.patch("requests.utils.get_environ_proxies", return_value={})
        mocker.patch("apigateway.common.git._resolve_git_host", return_value=["10.1.2.3"])
        conn = mocker.patch("apigateway.common.git.HTTPSConnection").return_value
        if isinstance(failure, int):
            conn.getresponse.return_value.status = failure
            conn.getresponse.return_value.headers = {"Location": f"https://git.example.com/{secret}"}
        else:
            conn.request.side_effect = failure(secret)

        response = request_view(
            method="POST",
            view_name="gateways.list_create",
            data={
                "name": gateway_name,
                "maintainers": ["admin"],
                "is_public": False,
                "tenant_mode": "single",
                "tenant_id": "default",
                "kind": GatewayKindEnum.PROGRAMMABLE.value,
                "extra_info": {"language": "python"},
                "programmable_gateway_git_info": {
                    "repository": "https://git.example.com/private-repository.git",
                    "account": "secret-user",
                    "password": "secret-password",
                },
            },
        )

        assert response.status_code == 400
        error = response.json()["error"]
        assert error["code"] == "INVALID_ARGUMENT"
        assert error["message"] == "Git 凭据检查失败，请检查仓库地址、账号、密码或访问令牌，以及仓库访问权限。"
        for value in ("secret-user", "secret-password", "private-repository"):
            assert value not in response.content.decode() + caplog.text
        assert "request_id=" in caplog.text
        assert not Gateway.objects.filter(name=gateway_name).exists()
        create_paas_app.assert_not_called()

    def test_create_programmable_gateway_without_repo_authorization__non_te(
        self,
        request_view,
        faker,
        mocker,
    ):
        name = f"pgw-{faker.pyint(min_value=10000, max_value=99999)}"
        data = {
            "name": name,
            "description": faker.pystr(),
            "maintainers": ["admin"],
            "is_public": False,
            "tenant_mode": "single",
            "tenant_id": "default",
            "kind": GatewayKindEnum.PROGRAMMABLE.value,
            "extra_info": {
                "language": "python",
                "repository": f"https://git.example.com/bkapps/{name}.git",
            },
        }
        data["programmable_gateway_git_info"] = {"repository": "invalid", "account": "", "password": ""}
        mocker.patch("apigateway.apis.web.gateway.views.settings.EDITION", "ce")
        mocker.patch("apigateway.apis.web.gateway.validators.is_app_code_occupied", return_value=False)
        mock_create_paas_app = mocker.patch("apigateway.apis.web.gateway.views.create_paas_app")
        mocker.patch(
            "apigateway.apis.web.gateway.views.get_paas_repo_authorization",
            return_value={
                "authorized": False,
                "message": "用户未关联 oauth 授权",
                "address": "https://git.example.com/oauth/authorize",
                "auth_docs": "http://docs.example.com/tc_git_oauth",
            },
        )

        resp = request_view(
            method="POST",
            view_name="gateways.list_create",
            data=data,
        )
        result = resp.json()

        assert resp.status_code == 403
        assert result["error"]["message"] == "用户未关联 oauth 授权"
        assert result["error"]["data"]["address"] == "https://git.example.com/oauth/authorize"
        assert not Gateway.objects.filter(name=name).exists()
        mock_create_paas_app.assert_not_called()

    @pytest.mark.parametrize("multi_tenant", [False, True])
    def test_create_programmable_gateway_skip_repo_authorization_in_te(
        self,
        request_view,
        faker,
        mocker,
        default_data_plane,
        settings,
        multi_tenant,
    ):
        settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
        settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})
        user = create_user()
        user.tenant_id = "default"
        name = f"pgw-{faker.pyint(min_value=10000, max_value=99999)}"
        data = {
            "name": name,
            "description": faker.pystr(),
            "maintainers": ["admin", "alice", "bk_admin"],
            "is_public": False,
            "tenant_mode": "single",
            "tenant_id": "default",
            "kind": GatewayKindEnum.PROGRAMMABLE.value,
            "extra_info": {
                "language": "python",
                "repository": f"https://git.example.com/bkapps/{name}.git",
            },
        }
        mocker.patch("apigateway.apis.web.gateway.views.settings.EDITION", "te")
        mocker.patch("apigateway.apis.web.gateway.validators.is_app_code_occupied", return_value=False)
        mock_repo_authorization = mocker.patch(
            "apigateway.apis.web.gateway.views.get_paas_repo_authorization",
            return_value={
                "authorized": False,
                "message": "用户未关联 oauth 授权",
                "address": "https://git.example.com/oauth/authorize",
                "auth_docs": "http://docs.example.com/tc_git_oauth",
            },
        )
        mock_create_paas_app = mocker.patch("apigateway.apis.web.gateway.views.create_paas_app", return_value=True)
        mock_update_app_maintainers = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")

        resp = request_view(
            method="POST",
            view_name="gateways.list_create",
            data=data,
            user=user,
        )
        result = resp.json()

        assert resp.status_code == 201
        gateway = Gateway.objects.get(name=name)
        assert result["data"]["id"] == gateway.id
        assert gateway.kind == GatewayKindEnum.PROGRAMMABLE.value
        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway, data_plane=default_data_plane).exists()
        mock_repo_authorization.assert_not_called()
        mock_create_paas_app.assert_called_once_with(
            app_code=name,
            language="python",
            git_info=None,
            user_credentials=ANY,
        )
        expected = ["alice"] if multi_tenant else ["admin", "alice", "bk_admin"]
        mock_update_app_maintainers.assert_called_once_with(name, expected, user_credentials=ANY)
        assert GatewayMember.objects.list_gateway_administrators(gateway.id) == expected

    @pytest.mark.parametrize(
        "data, expected_status_code, expected_error",
        [
            (
                {
                    "name": "test1",
                    "description": "test description",
                    "maintainers": ["admin"],
                    "is_public": False,
                    "bk_app_codes": ["app1"],
                    "tenant_mode": "global",
                    "tenant_id": "",
                },
                403,
                "只有运营租户下的用户才能创建全租户网关。",
            ),
            (
                {
                    "name": "test2",
                    "description": "test description",
                    "maintainers": ["admin"],
                    "is_public": False,
                    "bk_app_codes": ["app1"],
                    "tenant_mode": "single",
                    "tenant_id": "invalid_tenant",
                },
                403,
                "普通租户（非运营租户）只能创建当前用户租户下的单租户网关。",
            ),
            (
                {
                    "name": "test3",
                    "description": "test description",
                    "maintainers": ["alice"],
                    "is_public": False,
                    "bk_app_codes": ["app1"],
                    "tenant_mode": "single",
                    "tenant_id": "valid_tenant_id",
                },
                201,
                None,
            ),
        ],
    )
    @patch("apigateway.apis.web.gateway.views.settings.ENABLE_MULTI_TENANT_MODE", True)
    def test_create_with_multi_tenant_mode(
        self,
        request_view,
        faker,
        unique_gateway_name,
        default_data_plane,
        data,
        expected_status_code,
        expected_error,
    ):
        with patch("apigateway.apis.web.gateway.views.get_user_tenant_id", return_value="valid_tenant_id"):
            resp = request_view(
                method="POST",
                view_name="gateways.list_create",
                data=data,
            )
            result = resp.json()

            assert resp.status_code == expected_status_code
            if expected_error:
                assert expected_error in result["error"]["message"]
            else:
                gateway = Gateway.objects.get(name=data["name"])
                assert result["data"]["id"] == gateway.id
                assert Stage.objects.filter(gateway=gateway).exists()
                assert JWT.objects.filter(gateway=gateway).count() == 1
                assert GatewayAppBinding.objects.filter(gateway=gateway).count() == 1

                auth_config = GatewayHandler.get_gateway_auth_config(gateway.id)
                assert auth_config["allow_auth_from_params"] is False
                assert auth_config["allow_delete_sensitive_params"] is False

                assert GatewayDataPlaneBinding.objects.filter(gateway=gateway, data_plane=default_data_plane).exists()


class TestGatewayRetrieveUpdateDestroyApi:
    def test_retrieve(self, request_view, fake_gateway):
        GatewayJWTHandler.create_jwt(fake_gateway)
        GatewayHandler.save_auth_config(fake_gateway.id, "default")

        resp = request_view(
            method="GET",
            view_name="gateways.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["id"] == fake_gateway.id
        assert result["data"]["oauth2_app_enabled"] is True

    def test_update(self, request_view, faker, fake_gateway):
        data = {
            "description": faker.pystr(),
            "maintainers": ["admin"],
            "doc_maintainers": {
                "type": "user",
                "contacts": ["admin1", "admin2", "admin3"],
                "service_account": {
                    "name": "",
                    "link": "",
                },
            },
            "is_public": faker.random_element([True, False]),
            "bk_app_codes": ["app1"],
            "related_app_codes": ["app2"],
        }
        resp = request_view(
            method="PUT",
            view_name="gateways.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        gateway = Gateway.objects.get(id=fake_gateway.id)

        assert resp.status_code == 204
        assert gateway.description == data["description"]
        assert gateway.is_public is data["is_public"]
        assert list(
            GatewayMember.objects.filter(
                gateway=gateway,
                role=GatewayRoleEnum.ADMINISTRATOR.value,
            ).values_list("username", flat=True)
        ) == ["admin"]
        assert GatewayAppBinding.objects.filter(gateway=gateway).count() == 1
        assert GatewayRelatedApp.objects.filter(gateway=gateway).count() == 1

        auth_config = GatewayHandler.get_gateway_auth_config(gateway.id)
        assert "allow_auth_from_params" not in auth_config
        assert "allow_delete_sensitive_params" not in auth_config
        # 未传 oauth2_app_enabled 时保留当前值
        assert gateway.oauth2_app_enabled is True

    def test_partial_update_oauth2_app_enabled(self, request_view, fake_gateway):
        resp = request_view(
            method="PATCH",
            view_name="gateways.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id},
            data={"oauth2_app_enabled": False},
        )

        assert resp.status_code == 204
        fake_gateway.refresh_from_db()
        assert fake_gateway.oauth2_app_enabled is False

    @pytest.mark.parametrize(
        ("multi_tenant", "maintainers", "expected"),
        [
            (True, ["admin", "alice", "bk_admin"], ["alice"]),
            (False, ["admin", "alice", "bk_admin"], ["admin", "alice", "bk_admin"]),
            (True, None, []),
        ],
    )
    def test_update_programmable_gateway_uses_member_policy(
        self, settings, request_view, fake_gateway, mocker, multi_tenant, maintainers, expected
    ):
        settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
        settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})
        fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
        fake_gateway.save(update_fields=["kind"])
        paas = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")
        user = create_user()
        user.is_superuser = True
        user.tenant_id = "default"
        data = {"description": "updated"}
        if maintainers is not None:
            data["maintainers"] = maintainers

        resp = request_view(
            method="PATCH",
            view_name="gateways.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
            user=user,
        )

        assert resp.status_code == 204
        if expected:
            paas.assert_called_once_with(fake_gateway.name, expected, user_credentials=ANY)
            assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == expected
        else:
            paas.assert_not_called()
            assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]

    def test_destroy(self, request_view, fake_gateway):
        fake_gateway.status = GatewayStatusEnum.INACTIVE.value
        fake_gateway.save()

        resp = request_view(
            method="DELETE",
            view_name="gateways.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id},
        )

        assert resp.status_code == 204
        assert fake_gateway.id is not None
        assert not Gateway.objects.filter(id=fake_gateway.id).exists()

    def test_destroy__failed(self, request_view, fake_gateway):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()

        resp = request_view(
            method="DELETE",
            view_name="gateways.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id},
        )

        assert resp.status_code == 400


class TestGatewayUpdateStatusApi:
    @pytest.mark.django_db(transaction=True)
    @pytest.mark.parametrize("fail_at", [None, 1, 2])
    def test_programmable_disable_commits_before_paas_offline(
        self, mocker, request_view, fake_gateway, fake_release, fail_at
    ):
        fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
        fake_gateway.save()
        stage = G(Stage, gateway=fake_gateway, name="prod", status=StageStatusEnum.ACTIVE.value)
        G(Release, gateway=fake_gateway, stage=stage, resource_version=fake_release.resource_version)
        plane = G(DataPlane, name="online", status=DataPlaneStatusEnum.ACTIVE.value)
        GatewayDataPlaneBinding.objects.bind_gateway_to_data_plane(fake_gateway, plane)
        histories = ReleaseHistory.objects.filter(gateway=fake_gateway, source=PublishSourceEnum.GATEWAY_DISABLE.value)
        observations = []
        enable_attempts = []

        def offline(url, *args, **kwargs):
            observations.append((connection.in_atomic_block, histories.count()))
            if len(observations) == 1:
                # A concurrent enable must not overtake the next stage's offline request.
                enable_attempts.append(
                    request_view(
                        method="PUT",
                        view_name="gateways.update_status",
                        path_params={"gateway_id": fake_gateway.id},
                        data={"status": GatewayStatusEnum.ACTIVE.value},
                    )
                )
            if len(observations) == fail_at:
                return False, {"error": "PaaS offline failed"}
            return True, {"offline_operation_id": "accepted"}

        mocker.patch("apigateway.components.bkpaas.http_post", side_effect=offline)
        dispatch = mocker.patch("apigateway.controller.publisher.publish.revoke_release.apply_async")
        resp = request_view(
            method="PUT",
            view_name="gateways.update_status",
            path_params={"gateway_id": fake_gateway.id},
            data={"status": GatewayStatusEnum.INACTIVE.value},
        )

        assert enable_attempts[0].status_code == 400
        assert enable_attempts[0].json()["error"]["code"] == "FAILED_PRECONDITION"
        assert resp.status_code == (500 if fail_at else 204)
        if fail_at:
            assert resp.json()["error"]["code"] == "REMOTE_REQUEST_ERROR"
        fake_gateway.refresh_from_db()
        assert not fake_gateway.is_active
        assert observations == [(False, 2)] * (fail_at or 2)
        assert histories.count() == 2
        dispatched = [call.kwargs["kwargs"]["publish_id"] for call in dispatch.call_args_list]
        assert len(dispatched) == (fail_at - 1 if fail_at else 2)
        events = PublishEvent.objects.get_release_history_id_to_latest_publish_event_map([h.pk for h in histories])
        for history in histories:
            assert history.get_status(events[history.pk]) == ("doing" if history.pk in dispatched else "failure")

    def test_update(self, request_view, faker, fake_gateway):
        data = {
            "status": faker.random_element(GatewayStatusEnum.get_values()),
        }
        resp = request_view(
            method="PUT",
            view_name="gateways.update_status",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        gateway = Gateway.objects.get(id=fake_gateway.id)

        assert resp.status_code == 204
        assert gateway.status == data["status"]

    @pytest.mark.parametrize(
        "old_gateway_status, new_gateway_status, expected_comment",
        [
            (GatewayStatusEnum.INACTIVE.value, GatewayStatusEnum.ACTIVE.value, "发布环境"),
            (GatewayStatusEnum.ACTIVE.value, GatewayStatusEnum.INACTIVE.value, "下架环境"),
        ],
    )
    @patch("apigateway.apis.web.gateway.views.trigger_gateway_publish")
    def test_update_record_stage_audit(
        self,
        mock_trigger_gateway_publish,
        request_view,
        fake_gateway,
        old_gateway_status,
        new_gateway_status,
        expected_comment,
    ):
        fake_gateway.status = old_gateway_status
        fake_gateway.save()
        stage = G(Stage, gateway=fake_gateway, name="prod", status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=stage, status=MCPServerStatusEnum.ACTIVE.value)
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        G(Release, gateway=fake_gateway, stage=stage, resource_version=resource_version)

        resp = request_view(
            method="PUT",
            view_name="gateways.update_status",
            path_params={"gateway_id": fake_gateway.id},
            data={"status": new_gateway_status},
        )

        assert resp.status_code == 204
        mock_trigger_gateway_publish.assert_called_once()
        assert AuditEventLog.objects.filter(
            op_object_id=str(stage.id),
            op_object=stage.name,
            comment=expected_comment,
        ).exists()
        if new_gateway_status == GatewayStatusEnum.INACTIVE.value:
            mcp_server.refresh_from_db()
            assert mcp_server.status == MCPServerStatusEnum.INACTIVE.value
            mcp_server_audit_log = AuditEventLog.objects.get(
                op_object_type=OpObjectTypeEnum.MCP_SERVER.value,
                op_object_id=mcp_server.id,
            )
            assert mcp_server_audit_log.comment == "网关停用，同步停用其 MCP Server"


class TestGatewayCheckNameAvailableApi:
    def test_check_name_available__true(self, request_view, unique_gateway_name):
        """Test when gateway name is available (doesn't exist)"""
        resp = request_view(
            method="GET",
            view_name="gateways.check_name_available",
            data={"name": unique_gateway_name},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["is_available"] is True

    def test_check_name_available__false(self, request_view, fake_gateway):
        """Test when gateway name is not available (already exists)"""
        resp = request_view(
            method="GET",
            view_name="gateways.check_name_available",
            data={"name": fake_gateway.name},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["is_available"] is False


class TestGatewayRepoAuthorizationApi:
    def test_retrieve(self, request_view, mocker):
        mocker.patch(
            "apigateway.apis.web.gateway.views.get_paas_repo_authorization",
            return_value={
                "authorized": False,
                "message": "用户未关联 oauth 授权",
                "address": "https://git.example.com/oauth/authorize",
                "auth_docs": "http://docs.example.com/tc_git_oauth",
            },
        )

        resp = request_view(
            method="GET",
            view_name="gateways.repo_authorization",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"] == {
            "authorized": False,
            "message": "用户未关联 oauth 授权",
            "address": "https://git.example.com/oauth/authorize",
            "auth_docs": "http://docs.example.com/tc_git_oauth",
        }
