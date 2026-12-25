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
from io import BytesIO
from zipfile import ZipFile

import pytest
from django.urls import reverse

from apigateway.core.models import Gateway
from apigateway.tests.utils.skill import (
    FIXTURES_DIR,
    build_skill_zip,
    gateway_skill_data,
    load_declaration_data,
    set_version,
)
from apigateway.tests.utils.skill_db import release_fixture_gateway

NAME = "job-plan-run-and-log"


@pytest.fixture
def skill_admin(gateway_admin_client):
    resources = json.loads((FIXTURES_DIR / "resources.json").read_text(encoding="utf-8"))
    release_fixture_gateway(resources, "jobv3-cloud")
    gateway = Gateway.objects.get(name="jobv3-cloud")
    return gateway.id, gateway_admin_client(gateway)


def _upload(admin, gateway_id, version, *, marker=None, overwrite=False):
    declaration = set_version(gateway_skill_data(load_declaration_data(NAME)), version)
    declaration["orchestration"]["description"] = f"Workflow marker {marker or version}"
    fields = {k: declaration[k] for k in ("display_name", "display_name_en", "description", "tags", "version")}
    fields["overwrite"] = "true" if overwrite else "false"
    return admin.post(
        reverse("skill.list_create", kwargs={"gateway_id": gateway_id}),
        data=fields,
        files={"file": ("skill.zip", build_skill_zip(declaration), "application/zip")},
    )


def _check_package(response, version, *, marker=None, management=False):
    assert response.status_code == 200, response.content
    assert version in response.headers["Content-Disposition"]
    with ZipFile(BytesIO(response.content)) as archive:
        assert (f"{NAME}/declaration.yaml" in archive.namelist()) is management
        assert f"Workflow marker {marker or version}" in archive.read(f"{NAME}/SKILL.md").decode()


@pytest.mark.acceptance("skill.versioned-installation-and-archive")
def test_uploaded_versions_are_installable_until_archived(skill_admin, app_client, user_client, anonymous_client):
    gateway_id, admin = skill_admin
    app = app_client()
    reader = user_client("reader")
    initial = _upload(admin, gateway_id, "1.0.0")
    assert initial.status_code == 201, initial.content
    skill = {"skill_id": initial.json()["data"]["skill_id"]}
    managed = {"gateway_id": gateway_id, **skill}
    status = reverse("skill.status.update", kwargs=managed)
    download = reverse("openapi.v2.open.skill.download", kwargs=skill)
    market = reverse("skill_marketplace.skill.download", kwargs=skill)
    pinned = reverse("skill_marketplace.skill.version.download", kwargs={**skill, "version": "1.0.0"})
    public = reverse("skill_marketplace.skill.public_download", kwargs=skill)
    source = reverse("skill.download", kwargs=managed)

    newer = _upload(admin, gateway_id, "1.1.0")
    assert newer.status_code == 201, newer.content
    assert newer.json()["data"] == skill
    _check_package(app.get(download), "1.1.0")
    _check_package(app.get(download, params={"version": "1.0.0"}), "1.0.0")
    _check_package(admin.get(source), "1.1.0", management=True)
    _check_package(reader.get(market), "1.1.0")
    _check_package(reader.get(pinned), "1.0.0")
    _check_package(anonymous_client.get(public), "1.1.0")

    archived = admin.put(status, json={"status": "archived"})
    assert archived.status_code == 204, archived.content
    for actor, url in ((app, download), (reader, market), (reader, pinned), (anonymous_client, public)):
        unavailable = actor.get(url)
        assert unavailable.status_code == 404, unavailable.content
    _check_package(admin.get(source), "1.1.0", management=True)

    restored = admin.put(status, json={"status": "published"})
    assert restored.status_code == 204, restored.content
    _check_package(app.get(download), "1.1.0")
    _check_package(reader.get(market), "1.1.0")


@pytest.mark.acceptance("skill.overwrite-needs-explicit-confirmation")
def test_overwriting_an_older_version_changes_the_default_only_after_confirmation(skill_admin, app_client):
    gateway_id, admin = skill_admin
    first = _upload(admin, gateway_id, "1.0.0", marker="initial workflow")
    assert first.status_code == 201, first.content
    created = _upload(admin, gateway_id, "1.1.0")
    assert created.status_code == 201, created.content
    skill = created.json()["data"]
    assert first.json()["data"] == skill
    download = reverse("openapi.v2.open.skill.download", kwargs=skill)
    pinned = {"version": "1.0.0"}
    app = app_client()
    conflict = _upload(admin, gateway_id, "1.0.0", marker="revised workflow")
    assert conflict.status_code == 409, conflict.content
    assert conflict.json()["error"]["data"]["is_current"] is False
    _check_package(app.get(download), "1.1.0")
    _check_package(app.get(download, params=pinned), "1.0.0", marker="initial workflow")
    confirmed = _upload(admin, gateway_id, "1.0.0", marker="revised workflow", overwrite=True)
    assert confirmed.status_code == 201, confirmed.content
    _check_package(app.get(download), "1.0.0", marker="revised workflow")
    _check_package(app.get(download, params=pinned), "1.0.0", marker="revised workflow")
    versions = admin.get(reverse("skill.version.list_create", kwargs={"gateway_id": gateway_id, **skill}))
    assert versions.status_code == 200, versions.content
    assert sorted((entry["version"], entry["is_current"]) for entry in versions.json()["data"]) == [
        ("1.0.0", True),
        ("1.1.0", False),
    ]
