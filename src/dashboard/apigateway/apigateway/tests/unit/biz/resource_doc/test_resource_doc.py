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

from apigateway.biz.resource_doc import ResourceDocHandler


class TestResourceDocHandler:
    def test_get_resource_doc_tmpl(self):
        result = ResourceDocHandler.get_resource_doc_tmpl("bk-user", "zh")
        assert result != ""

        result = ResourceDocHandler.get_resource_doc_tmpl("bk-user", "en")
        assert result != ""

        result = ResourceDocHandler.get_resource_doc_tmpl("bk-user", "unknown")
        assert result == ""

    def test_get_docs_by_resource_ids_empty(self):
        assert ResourceDocHandler.get_docs_by_resource_ids([]) == {}
