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

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from apigateway.core.models import ResourceVersion


def get_resource_auth_config(resource: dict) -> dict:
    """Decode published authentication config; missing config means no flags."""
    config = resource.get("contexts", {}).get("resource_auth", {}).get("config")
    if not config:
        return {}
    return json.loads(config)


def resource_version_uses_oauth2(resource_version: "ResourceVersion") -> bool:
    """Check the public and personal clients that require the version gate."""
    for resource in resource_version.data:
        auth_config = get_resource_auth_config(resource)
        if auth_config.get("oauth2_public_client_enabled", False):
            return True
        if auth_config.get("oauth2_personal_client_enabled", False):
            return True
    return False
