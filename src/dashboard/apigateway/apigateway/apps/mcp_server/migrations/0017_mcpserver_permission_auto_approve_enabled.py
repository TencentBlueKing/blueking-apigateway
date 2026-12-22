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

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("mcp_server", "0016_add_canceled_apply_status"),
    ]

    operations = [
        migrations.AddField(
            model_name="mcpserver",
            name="permission_auto_approve_enabled",
            field=models.BooleanField(
                db_default=False,
                default=False,
                help_text="是否开启权限申请免审批自动通过，开启后应用申请该 MCPServer 权限时将自动审批通过",
            ),
        ),
        migrations.AddField(
            model_name="mcpserverapppermissionapply",
            name="is_auto_approve",
            field=models.BooleanField(
                db_default=False,
                default=False,
                help_text="是否按免审批自动通过路径提交",
            ),
        ),
    ]
