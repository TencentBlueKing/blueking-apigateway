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
import datetime

from dateutil.tz import tzutc

from apigateway.apis.web.release import serializers
from apigateway.apps.programmable_gateway.models import ProgrammableGatewayDeployHistory
from apigateway.core.constants import (
    ReleaseHistoryStatusEnum,
)


class TestReleaseHistoryQueryInputSLZ:
    def test_to_internal_value(self):
        data = [
            {
                "keyword": "test",
                "stage_id": 12345,
                "created_by": "admin",
                "time_start": 1577263732,
                "time_end": 1577263732,
                "expected": {
                    "keyword": "test",
                    "stage_id": 12345,
                    "created_by": "admin",
                    "time_start": datetime.datetime(2019, 12, 25, 8, 48, 52, tzinfo=tzutc()),
                    "time_end": datetime.datetime(2019, 12, 25, 8, 48, 52, tzinfo=tzutc()),
                },
            },
            {
                "keyword": "test",
                "stage_id": 12345,
                "created_by": "admin",
                "time_start": None,
                "time_end": None,
                "expected": {
                    "keyword": "test",
                    "stage_id": 12345,
                    "created_by": "admin",
                    "time_start": None,
                    "time_end": None,
                },
            },
        ]

        for test in data:
            slz = serializers.ReleaseHistoryQueryInputSLZ(data=test)
            slz.is_valid()
            assert not slz.errors
            assert slz.validated_data == test["expected"]


def test_deploy_history_without_creation_time_is_not_timed_out():
    deploy = ProgrammableGatewayDeployHistory(created_time=None)
    serializer = serializers.DeployHistoryOutputSLZ(context={"release_history_events_map": {}})

    assert serializer.get_status(deploy) == ReleaseHistoryStatusEnum.DOING.value
