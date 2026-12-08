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
import io
import zipfile
from copy import deepcopy

import pytest
from ddf import G

from apigateway.apps.support.constants import DocLanguageEnum, OpenAPIFormatEnum
from apigateway.apps.support.models import ResourceDoc
from apigateway.biz.openapi import OpenAPIImportManager
from apigateway.biz.resource_doc import DuplicateResourceDocError, NoResourceDocError
from apigateway.biz.resource_doc.importer import ArchiveDoc, ArchiveParser, BaseParser, DocImporter, OpenAPIParser
from apigateway.common.exceptions import SchemaValidationError
from apigateway.core.models import Resource
from apigateway.service.resource_version import OpenAPIExportManager
from apigateway.utils.yaml import yaml_export_dumps, yaml_loads


class TestBaseParser:
    def test_enrich_docs(self, fake_resource_doc, faker):
        fake_gateway = fake_resource_doc.gateway
        fake_resource = Resource.objects.get(id=fake_resource_doc.resource_id)
        parser = BaseParser(fake_gateway.id)

        docs = [
            ArchiveDoc(
                resource_name="no_exist",
                language=DocLanguageEnum.ZH,
                content=faker.pystr(),
            )
        ]
        parser._enrich_docs(docs)
        assert docs[0].resource is None
        assert docs[0].resource_doc is None
        assert docs[0].content_changed is True

        docs = [
            ArchiveDoc(
                resource_name=fake_resource.name,
                language=DocLanguageEnum.ZH,
                content="new content",
            )
        ]
        parser._enrich_docs(docs)
        assert docs[0].resource == fake_resource
        assert docs[0].resource_doc == fake_resource_doc
        assert docs[0].content_changed is True

        docs = [
            ArchiveDoc(
                resource_name=fake_resource.name,
                language=DocLanguageEnum.ZH,
                content=fake_resource_doc.content,
            )
        ]
        parser._enrich_docs(docs)
        assert docs[0].content_changed is False


class TestArchiveParser:
    @pytest.mark.parametrize(
        "files, expected",
        [
            (
                {
                    "zh/get_user.md": "/path/to/zh/get_user.md",
                    "en/get_user.md": "/path/to/en/get_user.md",
                    "zh/create_user.md.j2": "/path/to/zh/create_user.md.j2",
                    "zh/v4/delete_user.md": "/path/to/zh/v4/delete_user.md",
                    "zz/get_user.md": "/path/to/zz/get_user.md",
                    "zh/get_user.txt": "/path/to/zh/get_user.txt",
                },
                [
                    ArchiveDoc(
                        language=DocLanguageEnum("zh"),
                        resource_name="get_user",
                        filename="zh/get_user.md",
                        content="",
                    ),
                    ArchiveDoc(
                        language=DocLanguageEnum("en"),
                        resource_name="get_user",
                        filename="en/get_user.md",
                        content="",
                    ),
                    ArchiveDoc(
                        language=DocLanguageEnum("zh"),
                        resource_name="create_user",
                        filename="zh/create_user.md.j2",
                        content="",
                    ),
                    ArchiveDoc(
                        language=DocLanguageEnum("zh"),
                        resource_name="delete_user",
                        filename="zh/v4/delete_user.md",
                        content="",
                    ),
                ],
            )
        ],
    )
    def test_parse(self, mocker, files, expected):
        mocker.patch(
            "apigateway.biz.resource_doc.importer.parsers.Jinja2ToMarkdownGenerator.generate_doc_content",
            return_value="",
        )
        result = ArchiveParser(1)._parse(files)
        assert result == expected

    def test_parse__error(self):
        with pytest.raises(NoResourceDocError):
            ArchiveParser(1)._parse({})

    @pytest.mark.parametrize(
        "filenames",
        [
            ["zh/a/foo.md", "zh/b/foo.md"],
            ["zh/foo.md", "docs/zh/foo.md"],
            ["zh/foo.md", "zh/foo.md.j2"],
        ],
    )
    def test_parse__duplicate(self, mocker, filenames):
        generate = mocker.patch(
            "apigateway.biz.resource_doc.importer.parsers.Jinja2ToMarkdownGenerator.generate_doc_content",
            return_value="",
        )
        files = {filename: f"/path/to/{filename}" for filename in filenames + ["en/foo.md", "zh/bar.md"]}

        with pytest.raises(DuplicateResourceDocError) as exc_info:
            ArchiveParser(1)._parse(files)

        assert exc_info.value.conflicts == {"zh:foo": sorted(filenames)}
        assert str(exc_info.value) == f"zh:foo -> {', '.join(sorted(filenames))}"
        generate.assert_not_called()

    def test_parse__same_resource_in_different_languages(self, mocker):
        mocker.patch(
            "apigateway.biz.resource_doc.importer.parsers.Jinja2ToMarkdownGenerator.generate_doc_content",
            return_value="",
        )

        result = ArchiveParser(1)._parse({"zh/foo.md": "/path/to/zh/foo.md", "en/foo.md": "/path/to/en/foo.md"})

        assert [(doc.language, doc.resource_name) for doc in result] == [
            (DocLanguageEnum.ZH, "foo"),
            (DocLanguageEnum.EN, "foo"),
        ]

    def test_parse_and_import__configmap_mounted_dir(self, fake_gateway):
        # Kubernetes ConfigMap 挂载后，语言目录下有指向 ..data 的软链接和实际存放文件的 ..时间戳 目录，
        # 打包时同一份文档会出现两个条目
        resource = G(Resource, gateway=fake_gateway, name="v4_query_sync")
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zip_:
            zip_.writestr("zh/v4_query_sync.md", "# v4_query_sync")
            zip_.writestr("zh/..2026_12_08_08_08_00.123/v4_query_sync.md", "# v4_query_sync")

        docs = ArchiveParser(fake_gateway.id).parse(archive)
        DocImporter(fake_gateway.id).import_docs(docs)

        assert [doc.filename for doc in docs] == ["zh/v4_query_sync.md"]
        saved = ResourceDoc.objects.get(gateway=fake_gateway, resource_id=resource.id, language="zh")
        assert saved.content == "# v4_query_sync"

    def test_filter_files(self):
        files = {
            "get_user.md": "",
            "en/get_user.md": "",
            "docs/en/get_user.md": "",
            "en/user/get_user.md": "",
            "docs/en/user/get_user.md": "",
            "other/docs/en/get_user.md": "",
            "other/docs/en/user/get_user.md": "",
            "zh/v4_query_sync.md": "",
            "zh/..2026_12_08_08_08_00.123/v4_query_sync.md": "",
            "zh/..data/v4_query_sync.md": "",
            "docs/zh/..2026_12_08_08_08_00.123/v4_query_sync.md": "",
            "zh/.hidden/get_user.md": "",
            ".git/zh/get_user.md": "",
            "./zh/get_user.md": "",
            "./zh/..data/get_user.md": "",
        }
        result = ArchiveParser(1)._filter_files(files)
        assert result == {
            "en/get_user.md": "",
            "docs/en/get_user.md": "",
            "en/user/get_user.md": "",
            "docs/en/user/get_user.md": "",
            "zh/v4_query_sync.md": "",
            "./zh/get_user.md": "",
        }

    @pytest.mark.parametrize(
        "filename, expected",
        [
            ("get_user.md", None),
            ("zh/get_user.md", "zh"),
            ("en/get_user.md", "en"),
            ("zz/get_user.md", None),
            ("docs/zh/get_user.md", "zh"),
            ("other/docs/zh/get_user.md", "zh"),
            ("zh/user/get_user.md", "zh"),
            ("docs/zh/user/get_user.md", "zh"),
        ],
    )
    def test_extract_language(self, filename, expected):
        result = ArchiveParser(1)._extract_language(filename)
        assert result == expected

    @pytest.mark.parametrize(
        "filename, expected",
        [
            ("zh/get_user.md", "get_user"),
            ("en/get_user.md", "get_user"),
            ("zh/get_user.md.j2", "get_user"),
            ("zz/get_user.txt", None),
            ("docs/zh/get_user.md", "get_user"),
            ("other/docs/zh/get_user.md", "get_user"),
            ("zh/user/get_user.md", "get_user"),
            ("docs/zh/user/get_user.md", "get_user"),
        ],
    )
    def test_extract_resource_name(self, filename, expected):
        result = ArchiveParser(1)._extract_resource_name(filename)
        assert result == expected


class TestSwagger:
    def test_parse(self, fake_gateway, fake_resource_swagger, fake_default_backend):
        docs = OpenAPIParser(fake_gateway.id)._parse(fake_resource_swagger, DocLanguageEnum.ZH)

        assert docs[0].resource_name == "http_get_mapping_user_id"
        assert docs[0].language == DocLanguageEnum.ZH
        assert docs[0].content != ""
        assert docs[0].openapi != ""

    def test_parse_resource_data(self, fake_resource, mocker):
        validate_openapi_import = mocker.patch("apigateway.biz.openapi.openapi.OpenAPIImportManager.validate")
        load_openapi = mocker.patch(
            "apigateway.biz.resource_doc.importer.parsers.OpenAPIImportManager.load_from_content",
            side_effect=AssertionError("validated resource data must not be serialized and imported again"),
        )
        export_openapi = mocker.patch(
            "apigateway.biz.resource_doc.importer.parsers.OpenAPIExportManager.export_openapi",
            side_effect=AssertionError("validated resource data must be passed as structured OpenAPI"),
        )
        mocker.patch(
            "apigateway.biz.resource_doc.importer.parsers.OpenAPIToMarkdownGenerator.generate_doc_content",
            return_value="doc content",
        )

        docs = OpenAPIParser(fake_resource.gateway_id).parse_resource_data(
            [
                {
                    "kind": fake_resource.kind,
                    "name": fake_resource.name,
                    "description": fake_resource.description,
                    "method": fake_resource.method,
                    "path": fake_resource.path,
                    "labels": [],
                    "openapi_schema": {},
                }
            ],
            DocLanguageEnum.ZH,
        )

        validate_openapi_import.assert_not_called()
        load_openapi.assert_not_called()
        export_openapi.assert_not_called()
        assert len(docs) == 1
        assert docs[0].resource == fake_resource
        assert docs[0].content == "doc content"
        assert yaml_loads(docs[0].openapi)["swagger"] == "2.0"

    @pytest.mark.parametrize("language", [DocLanguageEnum.ZH, DocLanguageEnum.EN])
    @pytest.mark.parametrize("version_key, version", [("swagger", "2.0"), ("openapi", "3.0.1"), ("openapi", "3.1.0")])
    def test_parse_resource_data_versions(
        self, fake_gateway, fake_default_backend, mocker, language, version_key, version
    ):
        parameter = {"in": "query", "name": "username", "required": True, "description": "User name"}
        response = {"description": "Success"}
        response_schema = {"type": "object", "properties": {"result": {"type": "string"}}}
        body_schema = {"type": "object", "properties": {"message": {"type": "string"}}}
        operation = {"operationId": "create_user", "description": "Create user", "parameters": [parameter]}
        if version_key == "swagger":
            parameter["type"] = "string"
            operation["parameters"].append({"in": "body", "name": "body", "required": True, "schema": body_schema})
            response["schema"] = response_schema
        else:
            parameter["schema"] = {"type": "string"}
            operation["requestBody"] = {"required": True, "content": {"application/json": {"schema": body_schema}}}
            response["content"] = {"application/json": {"schema": response_schema}}
        operation["responses"] = {"200": response}
        raw_openapi = yaml_export_dumps(
            {
                version_key: version,
                "info": {"title": "Users", "version": "1.0"},
                "paths": {"/users": {"post": operation}},
            }
        )
        parser = OpenAPIParser(fake_gateway.id)
        manager = OpenAPIImportManager.load_from_content(fake_gateway, raw_openapi)
        errors = manager.validate()
        assert errors == [], [error.to_dict() for error in errors]
        raw_docs = parser.parse(raw_openapi, language)
        resource_data = manager.get_resource_list(raw=True)
        # Capture the existing YAML handoff before blocking it in the DTO path.
        exported = OpenAPIExportManager(include_bk_apigateway_resource=False).export_openapi(
            deepcopy(resource_data), file_type=OpenAPIFormatEnum.YAML.value
        )
        expected_docs = parser._parse_paths(yaml_loads(exported)["paths"], language=language, is_openapi_v2=False)
        mocker.patch(
            "apigateway.biz.resource_doc.importer.parsers.OpenAPIImportManager.load_from_content",
            side_effect=AssertionError("validated DTOs must not be imported again"),
        )
        mocker.patch(
            "apigateway.biz.resource_doc.importer.parsers.OpenAPIExportManager.export_openapi",
            side_effect=AssertionError("validated DTOs must not be serialized before parsing paths"),
        )

        docs = parser.parse_resource_data(resource_data, language)

        assert docs == expected_docs
        assert len(docs) == 1
        assert docs[0].resource_name == "create_user"
        assert docs[0].language == language
        assert docs[0].content == raw_docs[0].content
        for text in ("Create user", "username", "message", "result"):
            assert text in docs[0].content
        swagger = yaml_loads(docs[0].openapi)
        assert swagger["swagger"] == "2.0"
        result_operation = swagger["paths"]["/users"]["post"]
        assert result_operation["operationId"] == "create_user"
        query = next(item for item in result_operation["parameters"] if item["in"] == "query")
        assert query["type"] == "string"
        assert "schema" not in query
        body = next(item for item in result_operation["parameters"] if item["in"] == "body")
        assert body["schema"] == body_schema
        assert result_operation["responses"]["200"]["schema"] == response_schema

    def test_parse_resource_data_keeps_resources_separate(self, fake_gateway):
        resources = [
            {
                "name": name,
                "description": description,
                "method": method,
                "path": "/users",
                "openapi_schema": {"version": version},
            }
            for name, description, method, version in [
                ("create_user", "Create user", "POST", "OpenAPIV3.1"),
                ("list_users", "List users", "GET", "OpenAPIV3.0"),
            ]
        ]
        docs = OpenAPIParser(fake_gateway.id).parse_resource_data(resources, DocLanguageEnum.EN)

        assert [doc.resource_name for doc in docs] == ["create_user", "list_users"]
        for doc, resource in zip(docs, resources):
            operations = yaml_loads(doc.openapi)["paths"]["/users"]
            assert list(operations) == [resource["method"].lower()]
            assert resource["description"] in doc.content
            assert doc.language == DocLanguageEnum.EN

    @pytest.mark.parametrize("version_key, version", [("swagger", "2.0"), ("openapi", "3.0.1"), ("openapi", "3.1.0")])
    def test_parse_raw_openapi_still_validates(self, fake_gateway, version_key, version):
        # A supported version with the required info object missing is invalid.
        with pytest.raises(SchemaValidationError):
            OpenAPIParser(fake_gateway.id).parse(
                yaml_export_dumps({version_key: version, "paths": {}}), DocLanguageEnum.ZH
            )
