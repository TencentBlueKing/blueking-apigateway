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

from apigateway.apps.support.constants import DocLanguageEnum
from apigateway.biz.resource_doc.importer import ArchiveDoc, DocImporter


class TestDocImporter:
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
