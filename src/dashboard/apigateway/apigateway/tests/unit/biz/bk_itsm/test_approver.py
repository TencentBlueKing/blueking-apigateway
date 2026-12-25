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

from apigateway.biz.bk_itsm.approver import _get_itsm_approver_for_backfill


class TestFillItsmApprover:
    def test_get_itsm_approver_returns_structured_result(self, mocker):
        mocker.patch(
            "apigateway.biz.bk_itsm.approver.list_approval_tasks",
            return_value=mocker.Mock(get_actual_approver=mocker.Mock(return_value="admin")),
        )

        assert _get_itsm_approver_for_backfill("ticket-001") == "admin"

    def test_get_itsm_approver_returns_empty_when_ticket_has_no_approver(self, mocker):
        mocker.patch(
            "apigateway.biz.bk_itsm.approver.list_approval_tasks",
            return_value=mocker.Mock(get_actual_approver=mocker.Mock(return_value="")),
        )

        assert _get_itsm_approver_for_backfill("ticket-001") == ""

    def test_get_itsm_approver_raises_when_query_failed(self, mocker):
        mocker.patch("apigateway.biz.bk_itsm.approver.list_approval_tasks", side_effect=RuntimeError("remote error"))

        with pytest.raises(RuntimeError, match="remote error"):
            _get_itsm_approver_for_backfill("ticket-001")
