#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关 (BlueKing - APIGateway) available.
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


from apigateway.service.resource import (
    get_resource_url_tmpl,
    get_resource_use_stage_vars,
)


def test_get_resource_use_stage_vars():
    assert get_resource_use_stage_vars(
        {
            "proxy": {
                "config": (
                    '{"path": "/users/{env.region}/", "upstreams": '
                    '{"hosts": [{"host": "api-{env.region}.example.com"}]}}'
                )
            }
        }
    ) == {
        "in_path": ["region"],
        "in_host": ["region"],
    }


def test_get_resource_url_tmpl(settings):
    settings.API_RESOURCE_URL_TMPL = "http://bkapi.example.com/{api_name}/{stage_name}{resource_path}"

    assert get_resource_url_tmpl() == "http://bkapi.example.com/{api_name}/{stage_name}{resource_path}"
