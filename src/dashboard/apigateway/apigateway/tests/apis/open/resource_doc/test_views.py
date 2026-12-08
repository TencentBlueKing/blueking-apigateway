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

from apigateway.biz.resource_doc import DuplicateResourceDocError


class TestDocImportByArchiveApi:
    def test_post(self, request_view, mocker, fake_tgz_file, ignore_related_app_permission, fake_gateway):
        mocker.patch("apigateway.apis.open.resource_doc.views.ArchiveParser.parse", return_value=[])
        mocker.patch("apigateway.apis.open.resource_doc.views.DocImporter.import_docs")

        resp = request_view(
            method="POST",
            view_name="openapi.resource_doc.import.by_archive",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "file": fake_tgz_file,
            },
            format="multipart",
            gateway=fake_gateway,
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["code"] == 0

    def test_post__duplicate_docs(
        self, request_view, mocker, fake_tgz_file, ignore_related_app_permission, fake_gateway
    ):
        mocker.patch(
            "apigateway.apis.open.resource_doc.views.ArchiveParser.parse",
            side_effect=DuplicateResourceDocError({"zh:get_user": ["zh/a/get_user.md", "zh/b/get_user.md"]}),
        )
        importer = mocker.patch("apigateway.apis.open.resource_doc.views.DocImporter.import_docs")

        resp = request_view(
            method="POST",
            view_name="openapi.resource_doc.import.by_archive",
            path_params={"gateway_name": fake_gateway.name},
            data={"file": fake_tgz_file},
            format="multipart",
            gateway=fake_gateway,
        )

        assert resp.status_code == 400
        assert "zh:get_user -> zh/a/get_user.md, zh/b/get_user.md" in json.dumps(resp.json(), ensure_ascii=False)
        importer.assert_not_called()


class TestDocImportBySwaggerApi:
    def test_post(self, request_view, mocker, faker, ignore_related_app_permission, fake_gateway):
        mocker.patch("apigateway.apis.web.resource_doc.views.OpenAPIParser.parse", return_value=[])
        mocker.patch("apigateway.apis.web.resource_doc.views.DocImporter.import_docs")

        resp = request_view(
            method="POST",
            view_name="openapi.resource_doc.import.by_swagger",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "swagger": faker.pystr(),
                "language": "zh",
            },
            gateway=fake_gateway,
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["code"] == 0
