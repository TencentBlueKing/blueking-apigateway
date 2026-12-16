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
from apigateway.biz.rbac import is_configured_excluded_username


def test_is_configured_excluded_username_follows_multi_tenant_and_exclude_list(settings):
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})

    settings.ENABLE_MULTI_TENANT_MODE = True
    assert is_configured_excluded_username("admin")
    assert is_configured_excluded_username("bk_admin")
    assert not is_configured_excluded_username("alice")

    settings.ENABLE_MULTI_TENANT_MODE = False
    assert not is_configured_excluded_username("admin")
