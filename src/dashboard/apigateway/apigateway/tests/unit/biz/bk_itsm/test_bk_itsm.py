# -*- coding: utf-8 -*-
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


from apigateway.biz.bk_itsm import (
    ItsmApprovalOutcome,
    ItsmCallbackResultHandler,
    ItsmResolvedResult,
)


class TestItsmCallbackResultHandler:
    def test_resolve_callback_result_skips_marker_when_approved(self, mocker):
        mock_get_operator = mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.ItsmPermissionApplyHelper.get_canceling_operator"
        )

        assert ItsmCallbackResultHandler._resolve_callback_result(True, "itsm-ticket-007") == ItsmResolvedResult(
            ItsmApprovalOutcome.APPROVED
        )
        mock_get_operator.assert_not_called()

    def test_resolve_callback_result_maps_cancel_and_reject(self, mocker):
        mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.ItsmPermissionApplyHelper.get_canceling_operator",
            return_value="operator",
        )
        assert ItsmCallbackResultHandler._resolve_callback_result(False, "itsm-ticket-010") == ItsmResolvedResult(
            ItsmApprovalOutcome.CANCELED,
            operated_by="operator",
        )

        mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.ItsmPermissionApplyHelper.get_canceling_operator",
            return_value="",
        )
        assert ItsmCallbackResultHandler._resolve_callback_result(False, "itsm-ticket-011") == ItsmResolvedResult(
            ItsmApprovalOutcome.REJECTED
        )
