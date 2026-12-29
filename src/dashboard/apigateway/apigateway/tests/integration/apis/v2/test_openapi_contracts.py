# -*- coding: utf-8 -*-
#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
# Copyright (C) Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.
#
import pytest
from drf_spectacular.generators import SchemaGenerator

from apigateway.apis.v2.sync.serializers import MCPServerSLZ

pytestmark = pytest.mark.no_meta_schema


@pytest.fixture(scope="module")
def document():
    return SchemaGenerator().get_schema(request=None, public=True)


def resolve(document, schema):
    if "$ref" in schema:
        return document["components"]["schemas"][schema["$ref"].rsplit("/", 1)[1]]
    return schema


def response_data(document, path, method="get", code="200"):
    schema = document["paths"][path][method]["responses"][code]["content"]["application/json"]["schema"]
    return resolve(document, schema["properties"]["data"])


def test_sync_api_response_status_schema_matches_runtime(document):
    for path, method, code in [
        ("/api/v2/sync/gateways/{gateway_name}/resource-docs/", "post", "201"),
        ("/api/v2/sync/gateways/{gateway_name}/resource_versions/", "get", "200"),
        ("/api/v2/sync/gateways/{gateway_name}/resource_versions/release/", "post", "200"),
        ("/api/v2/sync/gateways/{gateway_name}/permissions/revoke/", "delete", "200"),
    ]:
        assert set(document["paths"][path][method]["responses"]) == {code}


def test_sync_permission_revoke_schema_has_delete_request_body(document):
    path = "/api/v2/sync/gateways/{gateway_name}/permissions/revoke/"
    request = document["paths"][path]["delete"]["requestBody"]["content"]["application/json"]["schema"]
    assert set(resolve(document, request)["properties"]) == {"target_app_codes", "grant_dimension", "resource_names"}


def test_sdk_generate_schema_matches_runtime_payload(document):
    path = "/api/v2/sync/gateways/{gateway_name}/sdks/"
    request = document["paths"][path]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert "languages" in resolve(document, request)["properties"]
    assert response_data(document, path, "post", "201")["type"] == "array"


def test_sync_mcp_server_schemas(document, registered_resource_paths):
    base = "/api/v2/sync/gateways/{gateway_name}/mcp-servers/"
    detail = base + "{mcp_server_id}/"
    for path, operation_id in [(base, "v2_sync_list_mcp_servers"), (detail, "v2_sync_retrieve_mcp_server")]:
        operation = registered_resource_paths[path]["get"]
        assert operation["operationId"] == operation_id
        resource = operation["x-bk-apigateway-resource"]
        assert resource["backend"]["path"] == "/backend" + path
        assert resource["backend"]["method"] == "get"
        assert resource["isPublic"] is True
        assert resource["allowApplyPermission"] is False
        assert resource["authConfig"] == {
            "appVerifiedRequired": True,
            "userVerifiedRequired": False,
            "resourcePermissionRequired": False,
        }
        assert set(document["paths"][path]["get"]["responses"]) == set(operation["responses"]) == {"200"}
        registered = operation["responses"]["200"]["content"]["application/json"]["schema"]["properties"]["data"]
        generated = response_data(document, path)
        if path == base:
            assert set(generated["properties"]) == set(registered["properties"]) == {"count", "results"}
            generated = resolve(document, generated["properties"]["results"]["items"])
            registered = registered["properties"]["results"]["items"]
        assert set(generated["properties"]) == set(registered["properties"])

    page = response_data(document, base)
    item = resolve(document, page["properties"]["results"]["items"])
    assert set(item["properties"]) == {"id", "name", "title", "stage", "status", "updated_time"}
    fields = response_data(document, detail)["properties"]
    config_fields = set(MCPServerSLZ().fields) - {"stage_id", "target_app_codes"}
    assert set(fields) == config_fields | {
        "id",
        "stage",
        "tools_count",
        "url",
        "created_time",
        "updated_time",
        "prompts",
        "user_custom_doc",
    }
    assert "target_app_codes" not in fields
    stage = fields["stage"]
    assert set(resolve(document, stage.get("allOf", [stage])[0])["properties"]) == {"id", "name"}
    for key in ["labels", "resource_names", "tool_names", "category_names"]:
        assert fields[key]["type"] == "array"
        assert fields[key]["items"]["type"] == "string"


def test_open_permission_apply_record_list_response_is_paginated(document):
    schema = response_data(document, "/api/v2/open/mcp-servers/permissions/apply-records/")
    assert set(schema["properties"]) == {"count", "results"}
    assert schema["properties"]["results"]["type"] == "array"


def test_released_resource_list_schema_is_paginated_count_results_object(document):
    schema = response_data(document, "/api/v2/open/gateways/{gateway_name}/released/stages/{stage_name}/resources/")
    assert set(schema["properties"]) == {"count", "results"}
    item = resolve(document, schema["properties"]["results"]["items"])
    assert "count" not in item["properties"]


def test_inner_permission_apply_record_retrieve_response_is_object(document):
    schema = response_data(document, "/api/v2/inner/mcp-server/permissions/apply-records/{record_id}/")
    assert set(schema["properties"]) == {"mcp_server", "record"}
    server = resolve(document, schema["properties"]["mcp_server"])
    assert server["properties"]["tools_count"]["type"] == "integer"
    record = resolve(document, schema["properties"]["record"])
    assert record["properties"]["handled_by"]["type"] == "array"


def test_request_log_response_schema_uses_standard_paginated_object(document):
    schema = response_data(document, "/api/v2/inner/apps/{app_code}/monitor/request-logs/")
    assert set(schema["properties"]) == {"count", "results"}
    assert schema["properties"]["results"]["type"] == "array"


def test_registered_resource_schemas_match_runtime_contracts(registered_resource_paths):
    paths = registered_resource_paths

    sdk_operation = paths["/api/v2/sync/gateways/{gateway_name}/sdks/"]["post"]
    assert set(sdk_operation["responses"]) == {"201"}
    sdk_data_schema = sdk_operation["responses"]["201"]["content"]["application/json"]["schema"]["properties"]["data"]
    assert sdk_data_schema["type"] == "array"

    retrieve_operation = paths["/api/v2/inner/mcp-server/permissions/apply-records/{record_id}/"]["get"]
    assert {parameter["name"] for parameter in retrieve_operation["parameters"]} == {
        "record_id",
        "target_app_code",
    }
    retrieve_data_schema = retrieve_operation["responses"]["200"]["content"]["application/json"]["schema"][
        "properties"
    ]["data"]
    assert retrieve_data_schema["type"] == "object"
    assert set(retrieve_data_schema["properties"]) == {"mcp_server", "record"}
    assert retrieve_data_schema["properties"]["mcp_server"]["properties"]["tools_count"]["type"] == "integer"
    assert retrieve_data_schema["properties"]["record"]["properties"]["handled_by"]["type"] == "array"


def test_registered_v2_list_responses_use_standard_pagination_contract(registered_resource_paths):
    paths = registered_resource_paths
    released_resources_operation = paths[
        "/api/v2/open/gateways/{gateway_name}/released/stages/{stage_name}/resources/"
    ]["get"]
    operations = [
        paths["/api/v2/sync/gateways/{gateway_name}/resource_versions/"]["get"],
        paths["/api/v2/open/mcp-servers/permissions/apply-records/"]["get"],
        released_resources_operation,
        paths["/api/v2/inner/apps/{app_code}/monitor/request-logs/"]["get"],
    ]

    for operation in operations:
        data_schema = operation["responses"]["200"]["content"]["application/json"]["schema"]["properties"]["data"]
        assert data_schema["type"] == "object"
        assert set(data_schema["properties"]) == {"count", "results"}
        assert data_schema["properties"]["results"]["type"] == "array"

    query_parameter_names = {
        parameter["name"] for parameter in released_resources_operation["parameters"] if parameter["in"] == "query"
    }
    assert query_parameter_names == {"limit", "offset"}


def test_v2_permission_application_requires_public_resource_and_permission_check(registered_resource_paths):
    for path, methods in registered_resource_paths.items():
        if not path.startswith("/api/v2/"):
            continue
        for operation in methods.values():
            resource = operation["x-bk-apigateway-resource"]
            if not resource["isPublic"] or not resource["authConfig"]["resourcePermissionRequired"]:
                assert resource["allowApplyPermission"] is False, operation["operationId"]


def test_sync_mcp_server_contract(document, registered_resource_paths):
    path = "/api/v2/sync/gateways/{gateway_name}/stages/{stage_name}/mcp-servers/"
    request = registered_resource_paths[path]["post"]["requestBody"]["content"]["application/json"]["schema"]
    server = request["properties"]["mcp_servers"]["items"]
    assert "status" in server["required"]
    assert server["properties"]["raw_response_enabled"]["default"] is False
    assert response_data(document, path, "post")["type"] == "array"
    registered = response_data({"paths": registered_resource_paths}, path, "post")
    assert registered["type"] == "array"
    assert set(registered["items"]["properties"]["action"]["enum"]) == {"created", "updated", "pending"}


def test_mcp_server_discovery_auth_contracts(registered_resource_paths):
    paths = registered_resource_paths
    app_path = "/api/v2/open/mcp-servers/{mcp_server_id}/"
    user_path = "/api/v2/open/user/mcp-servers/{mcp_server_id}/"
    for path, operation_id, requires_user, requires_permission in [
        ("/api/v2/open/mcp-servers/", "v2_open_list_mcp_server", False, False),
        (app_path, "v2_open_retrieve_mcp_server", False, False),
        ("/api/v2/open/user/mcp-servers/", "v2_open_list_user_mcp_server", True, True),
        (user_path, "v2_open_retrieve_user_mcp_server", True, True),
    ]:
        operation = paths[path]["get"]
        assert operation["operationId"] == operation_id
        resource = operation["x-bk-apigateway-resource"]
        assert resource["backend"]["path"] == f"/backend{path}"
        assert resource["isPublic"] is True
        assert resource["allowApplyPermission"] is requires_permission
        assert resource["authConfig"] == {
            "appVerifiedRequired": True,
            "userVerifiedRequired": requires_user,
            "resourcePermissionRequired": requires_permission,
        }


def test_mcp_server_official_filter_contracts(registered_resource_paths):
    for path in ["/api/v2/open/mcp-servers/", "/api/v2/open/user/mcp-servers/"]:
        operation = registered_resource_paths[path]["get"]
        param = next(p for p in operation["parameters"] if p["name"] == "is_official")
        assert param["in"] == "query"
        assert param["schema"]["type"] == "boolean"
        assert not param.get("required", False)
        response = operation["responses"]["200"]["content"]["application/json"]["schema"]["properties"]["data"]
        fields = response["properties"]["results"]["items"]["properties"]
        assert fields["is_official"]["type"] == "boolean"
        assert fields["gateway"]["properties"]["is_official"]["type"] == "boolean"


def test_mcp_server_install_contracts(registered_resource_paths):
    def fields(path):
        response = registered_resource_paths[path]["get"]["responses"]["200"]
        return response["content"]["application/json"]["schema"]["properties"]["data"]["properties"]

    public_detail = fields("/api/v2/open/mcp-servers/{mcp_server_id}/")
    user_detail = fields("/api/v2/open/user/mcp-servers/{mcp_server_id}/")
    assert "guideline" not in public_detail
    assert user_detail["guideline"]["type"] == "string"
    assert {key: value for key, value in user_detail.items() if key != "guideline"} == public_detail

    install = public_detail["install"]
    assert set(install["properties"]) == {"headers", "prompt"}
    for path in ["/api/v2/open/mcp-servers/", "/api/v2/open/user/mcp-servers/"]:
        assert fields(path)["results"]["items"]["properties"]["install"] == install


@pytest.mark.parametrize(
    "path", ["/api/v2/open/mcp-servers/{mcp_server_id}/", "/api/v2/open/user/mcp-servers/{mcp_server_id}/"]
)
def test_mcp_server_retrieve_label_contracts(registered_resource_paths, path):
    data = response_data({"paths": registered_resource_paths}, path)["properties"]
    assert data["labels"]["items"]["type"] == "string"
    tool_labels = data["tools"]["items"]["properties"]["labels"]
    assert tool_labels["items"]["type"] == "object"
    assert set(tool_labels["items"]["properties"]) == {"id", "name"}


def test_registered_inner_permission_application_responses(registered_resource_paths):
    paths = registered_resource_paths
    gateway = paths["/api/v2/inner/gateways/{gateway_name}/permissions/app-permissions/apply/"]["post"]
    assert set(gateway["responses"]) == {"201"}
    schema = gateway["responses"]["201"]["content"]["application/json"]["schema"]
    data = schema["properties"]["data"]
    assert data["type"] == "object"
    assert set(data["properties"]) == {"record_id", "itsm_ticket_id", "itsm_ticket_url", "approval_url"}

    mcp = paths["/api/v2/inner/mcp-server/permissions/apply/"]["post"]
    assert set(mcp["responses"]) == {"200"}
    schema = mcp["responses"]["200"]["content"]["application/json"]["schema"]
    data = schema["properties"]["data"]
    assert data["type"] == "array"
    assert set(data["items"]["properties"]) == {
        "record_id",
        "bk_app_code",
        "mcp_server_id",
        "itsm_ticket_id",
        "approval_url",
    }


@pytest.mark.parametrize(
    ("path", "ids"),
    [
        ("/api/v2/inner/gateways/permissions/renew/", "resource_ids"),
        ("/api/v2/inner/esb/systems/permissions/renew/", "component_ids"),
    ],
)
def test_registered_inner_permission_renewal_contract(registered_resource_paths, path, ids):
    operation = registered_resource_paths[path]["post"]
    assert set(operation["responses"]) == {"204"}
    assert "content" not in operation["responses"]["204"]
    schema = operation["requestBody"]["content"]["application/json"]["schema"]
    assert set(schema["required"]) == {"target_app_code", ids}
    assert set(schema["properties"]) == {"target_app_code", ids, "expire_days"}
    assert schema["properties"][ids]["minItems"] == 1
    assert schema["properties"][ids]["maxItems"] == 100
    assert schema["properties"]["expire_days"]["default"] == 180


@pytest.mark.parametrize("endpoint", ["alarm-records", "request-logs"])
def test_registered_inner_monitor_response(registered_resource_paths, endpoint):
    operation = registered_resource_paths[f"/api/v2/inner/apps/{{app_code}}/monitor/{endpoint}/"]["get"]
    schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert set(schema["properties"]) == {"data"}
    page = schema["properties"]["data"]["properties"]
    assert set(page) == {"count", "results"}
    assert page["results"]["type"] == "array"
    if endpoint == "request-logs":
        summary = page["results"]["items"]["properties"]["llm_summary"]
        assert summary["type"] == "object"
        assert summary["nullable"] is True


def test_itsm_callback_contract_matches_registered_resource(document, registered_resource_paths):
    path = "/api/v2/inner/itsm/callback/"
    for operation in (document["paths"][path]["post"], registered_resource_paths[path]["post"]):
        request = operation["requestBody"]["content"]["application/json"]["schema"]
        assert set(resolve(document, request)["required"]) == {"callback_token", "ticket"}
        response = operation["responses"]["200"]["content"]["application/json"]["schema"]
        assert set(resolve(document, response)["properties"]) == {"result", "message"}


def test_registered_sync_permission_query(registered_resource_paths):
    operation = registered_resource_paths["/api/v2/sync/gateways/{gateway_name}/permissions/"]["get"]
    query = {param["name"]: param for param in operation["parameters"] if param["in"] == "query"}
    assert query["grant_dimension"]["required"] is True
    assert {"limit", "offset"} <= query.keys()
