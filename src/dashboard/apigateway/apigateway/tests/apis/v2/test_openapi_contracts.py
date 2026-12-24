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
