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
from datetime import timedelta

from django.utils import timezone

from apigateway.biz.iam.authorization import (
    build_gateway_authorization,
    build_gateway_revoke_authorization,
)


def test_build_gateway_authorization_uses_default_expiry_for_null():
    now = timezone.now()

    payload = build_gateway_authorization("alice", "operator", 42, None, now=now)

    assert payload == {
        "subject": {"type": "user", "id": "alice"},
        "role_id": "operator",
        "expired_at": int((now + timedelta(days=365)).timestamp()),
        "related_resource_type_id": "gateway",
        "resources": [{"type": "gateway", "id": "42"}],
    }
    assert build_gateway_revoke_authorization("alice", "operator", 42) == {
        "subject": {"type": "user", "id": "alice"},
        "role_id": "operator",
        "related_resource_type_id": "gateway",
        "resources": [{"type": "gateway", "id": "42"}],
    }
