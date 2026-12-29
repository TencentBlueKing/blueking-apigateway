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
from io import BytesIO
from zipfile import ZipFile

import pytest
from django.urls import reverse

from apigateway.tests.acceptance.helpers import openapi, read


@pytest.mark.acceptance("resource.document-import-isolation")
def test_document_import_only_changes_selected_resource_and_language(
    deployer, admin, fake_gateway, fake_default_backend
):
    sync = {"gateway_name": fake_gateway.name}
    gateway = {"gateway_id": fake_gateway.id}
    paths = {
        f"/{name}": {
            "get": {
                "operationId": name,
                "description": f"{name} user guide",
                "responses": {"200": {"description": "OK"}},
            }
        }
        for name in ("orders", "catalog")
    }
    document = openapi(paths)
    created = deployer.post(reverse("openapi.v2.sync.gateway.resources.sync", kwargs=sync), json={"content": document})
    assert created.status_code == 200, created.content
    resource_ids = {
        r["name"]: r["id"] for r in read(admin, reverse("resource.list_create", kwargs=gateway))["results"]
    }

    def documents(name):
        url = reverse("resource_doc.list_create", kwargs={**gateway, "resource_id": resource_ids[name]})
        return {d["language"]: d["content"] for d in read(admin, url) if d["id"] is not None}

    def upload(files):
        archive = BytesIO()
        with ZipFile(archive, "w") as bundle:
            for path, content in files.items():
                bundle.writestr(path, content)
        return deployer.post(
            reverse("openapi.v2.sync.resource_doc.import", kwargs=sync),
            files={"file": ("docs.zip", archive.getvalue(), "application/zip")},
        )

    seeded = upload(
        {
            "en/orders.md": "Original English",
            "en/..timestamp/orders.md": "Hidden ConfigMap copy",
            "zh/catalog.md": "Original catalog",
        }
    )
    assert seeded.status_code == 201, seeded.content
    assert documents("orders")["en"].strip() == "Original English"
    original = documents("catalog")
    assert original["zh"].strip() == "Original catalog"
    imported = admin.post(
        reverse("resource_doc.import.by_swagger", kwargs=gateway),
        json={"language": "zh", "selected_resource_docs": [{"resource_name": "orders"}], "swagger": document},
    )
    assert imported.status_code == 204, imported.content
    saved = documents("orders")
    assert "orders user guide" in saved["zh"]
    assert saved["en"].strip() == "Original English"
    assert documents("catalog") == original

    # ConfigMap metadata directories are ignored, including when only hidden copies remain.
    invalid = upload({"zh/..timestamp/orders.md": "Hidden replacement", "readme.txt": "Not a resource doc"})
    assert invalid.status_code == 400, invalid.content
    assert invalid.json()["error"]["code"] == "INVALID_ARGUMENT"
    assert documents("orders") == saved
    assert documents("catalog") == original
