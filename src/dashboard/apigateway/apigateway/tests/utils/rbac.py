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


@pytest.fixture
def iam_v4_enabled(settings):
    settings.BK_IAM_V4_ENABLED = True
    settings.BK_APP_CODE = "bk-apigateway"


@pytest.fixture
def renewal_lock(mocker, iam_v4_enabled):
    lock = mocker.Mock()
    lock.acquire.return_value = True
    mocker.patch("apigateway.apps.rbac.tasks.get_default_redis_client")
    constructor = mocker.patch("apigateway.apps.rbac.tasks.redis_lock.Lock", return_value=lock)
    return lock, constructor
