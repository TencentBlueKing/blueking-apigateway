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

from apigateway.apps.esb.bkcore.models import AppComponentPermission
from apigateway.utils.time import to_datetime_from_now


@pytest.mark.django_db(databases=["default", "bkcore"])
class TestAppComponentPermissionManager:
    def test_renew_permissions(self, unique_id):
        perm = G(
            AppComponentPermission,
            bk_app_code=unique_id,
            component_id=1,
            expires=to_datetime_from_now(days=100),
        )

        AppComponentPermission.objects.renew_permissions(unique_id, [1], 70)
        perm.refresh_from_db()
        assert to_datetime_from_now(days=99) < perm.expires < to_datetime_from_now(days=101)

        AppComponentPermission.objects.renew_permissions(unique_id, [1], 170)
        perm.refresh_from_db()
        assert to_datetime_from_now(days=160) < perm.expires < to_datetime_from_now(days=180)
