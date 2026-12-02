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
import pytest
from ddf import G

from apigateway.apps.support.constants import DocLanguageEnum
from apigateway.apps.support.models import ResourceDoc
from apigateway.biz.resource_doc.importer import ArchiveDoc, DocImporter
from apigateway.core.models import Resource
from apigateway.tests.utils.testing import require_value


class TestDocImporter:
    def test_import_docs(self, fake_resource_doc, faker):
        fake_gateway = fake_resource_doc.gateway
        fake_resource = Resource.objects.get(id=fake_resource_doc.resource_id)
        resource_2 = G(Resource, gateway=fake_gateway)

        docs = [
            ArchiveDoc(
                resource_name=require_value(fake_resource.name),
                language=DocLanguageEnum(fake_resource_doc.language),
                content=faker.pystr(),
                resource=fake_resource,
                resource_doc=fake_resource_doc,
                content_changed=True,
            ),
            ArchiveDoc(
                resource_name=require_value(resource_2.name),
                language=DocLanguageEnum.ZH,
                content=faker.pystr(),
                resource=resource_2,
            ),
            ArchiveDoc(
                resource_name=require_value(resource_2.name),
                language=DocLanguageEnum.ZH,
                content=faker.pystr(),
            ),
        ]

        importer = DocImporter(fake_gateway.id, None)
        importer.import_docs(docs)

        assert ResourceDoc.objects.filter(gateway=fake_gateway).count() == 2
        for doc in docs[:2]:
            saved = ResourceDoc.objects.get(
                gateway=fake_gateway, resource_id=require_value(doc.resource).id, language=doc.language.value
            )
            assert saved.content == doc.content

    def test_filter_valid_docs(self, faker, fake_resource):
        importer = DocImporter(1, None)

        docs = [
            ArchiveDoc(
                language=DocLanguageEnum.ZH,
                resource_name=faker.pystr(),
                content=faker.pystr(),
            )
        ]
        docs = importer._filter_valid_docs(docs)
        assert docs == []

        docs = [
            ArchiveDoc(
                language=DocLanguageEnum.ZH,
                resource_name=faker.pystr(),
                content=faker.pystr(),
                resource=fake_resource,
            )
        ]
        docs = importer._filter_valid_docs(docs)
        assert len(docs) == 1

    @pytest.mark.parametrize(
        "docs, selected_resource_docs, expected",
        [
            (
                [
                    {
                        "language": DocLanguageEnum.ZH,
                        "resource_name": "test",
                    },
                ],
                [
                    {
                        "language": "zh",
                        "resource_name": "test",
                    },
                ],
                1,
            ),
            (
                [
                    {
                        "language": DocLanguageEnum.ZH,
                        "resource_name": "test",
                    },
                ],
                [
                    {
                        "language": "zh",
                        "resource_name": "another",
                    },
                ],
                0,
            ),
            (
                [
                    {
                        "language": DocLanguageEnum.ZH,
                        "resource_name": "test",
                    },
                ],
                None,
                1,
            ),
        ],
    )
    def test_filter_selected_docs(self, faker, docs, selected_resource_docs, expected):
        importer = DocImporter(1, selected_resource_docs=selected_resource_docs)

        docs = [ArchiveDoc(content=faker.pystr(), **doc) for doc in docs]
        docs = importer._filter_selected_docs(docs)

        assert len(docs) == expected

    def test_save_docs(self, faker, fake_resource_doc):
        fake_gateway = fake_resource_doc.gateway
        fake_resource = Resource.objects.get(id=fake_resource_doc.resource_id)
        resource_2 = G(Resource, gateway=fake_gateway)

        docs = [
            ArchiveDoc(
                resource_name=require_value(fake_resource.name),
                language=DocLanguageEnum(fake_resource_doc.language),
                content=faker.pystr(),
                resource=fake_resource,
                resource_doc=fake_resource_doc,
                content_changed=True,
            ),
            ArchiveDoc(
                resource_name=require_value(resource_2.name),
                language=DocLanguageEnum.ZH,
                content=faker.pystr(),
                resource=resource_2,
            ),
        ]

        importer = DocImporter(fake_gateway.id, None)
        importer._save_docs(docs)

        assert ResourceDoc.objects.filter(gateway=fake_gateway).count() == 2
        for doc in docs[:2]:
            saved = ResourceDoc.objects.get(
                gateway=fake_gateway, resource_id=require_value(doc.resource).id, language=doc.language.value
            )
            assert saved.content == doc.content

    @pytest.mark.parametrize(
        "selected_resource_docs, expected",
        [
            (
                [
                    {
                        "language": "en",
                        "resource_name": "test",
                    },
                    {
                        "language": "zh",
                        "resource_name": "another",
                    },
                ],
                {"en:test", "zh:another"},
            ),
            (
                None,
                None,
            ),
        ],
    )
    def test_get_selected_resource_doc_keys(self, selected_resource_docs, expected):
        importer = DocImporter(1, selected_resource_docs=selected_resource_docs)
        result = importer._get_selected_resource_doc_keys()
        assert result == expected


@pytest.mark.parametrize("changed", [True, False])
def test_import_preserves_or_updates_existing_content(fake_resource_doc, changed):
    resource = Resource.objects.get(id=fake_resource_doc.resource_id)
    before = ResourceDoc.objects.get(id=fake_resource_doc.id)
    incoming = ArchiveDoc(
        resource_name=require_value(resource.name),
        language=DocLanguageEnum(before.language),
        content="# updated documentation",
        resource=resource,
        resource_doc=fake_resource_doc,
        content_changed=changed,
    )
    DocImporter(require_value(before.gateway_id), None).import_docs([incoming])
    after = ResourceDoc.objects.get(id=before.id)
    assert after.content == (incoming.content if changed else before.content)
    assert after.resource_id == before.resource_id
    assert after.language == before.language
    if changed:
        assert after.type == "markdown"
        assert after.source == "import"
        assert require_value(after.updated_time) >= require_value(before.updated_time)
    else:
        assert (after.type, after.source, after.updated_time) == (before.type, before.source, before.updated_time)


def test_empty_selection_does_not_import(fake_resource):
    doc = ArchiveDoc(
        resource_name=require_value(fake_resource.name),
        language=DocLanguageEnum.ZH,
        content="not selected",
        resource=fake_resource,
    )
    DocImporter(fake_resource.gateway_id, []).import_docs([doc])
    assert not ResourceDoc.objects.filter(gateway_id=fake_resource.gateway_id).exists()
