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
import json
from types import SimpleNamespace
from typing import TypedDict

from django.test import TestCase
from django_dynamic_fixture import G

from apigateway.apis.web.monitor import serializers
from apigateway.apps.label.models import APILabel
from apigateway.apps.monitor.models import AlarmRecord, AlarmStrategy
from apigateway.core.models import Gateway
from apigateway.tests.utils.testing import dummy_time


class TestDetectConfigSLZ(TestCase):
    def test_to_internal_value(self):
        data = [
            # ok
            {
                "duration": 60,
                "method": "gte",
                "count": 0,
            },
            # error, method invalid
            {
                "duration": 60,
                "method": "test",
                "count": 0,
                "will_error": True,
            },
        ]
        for test in data:
            slz = serializers.DetectConfigSLZ(data=test)
            slz.is_valid()
            if test.pop("will_error", False):
                self.assertTrue(slz.errors)
            else:
                self.assertEqual(slz.validated_data, test)


class TestNoticeConfigSLZ(TestCase):
    def test_to_internal_value(self):
        data = [
            # ok
            {
                "notice_way": ["wechat"],
                "notice_role": ["maintainer"],
                "notice_extra_receiver": [],
            },
            # ok
            {
                "notice_way": ["wechat"],
                "notice_role": [],
                "notice_extra_receiver": ["admin"],
            },
            # error, notice_way invalid
            {
                "notice_way": ["test"],
                "notice_role": [],
                "notice_extra_receiver": ["admin"],
                "will_error": True,
            },
            # error, notice_role, notice_extra_receiver are empty
            {
                "notice_way": ["wechat"],
                "notice_role": [],
                "notice_extra_receiver": [],
                "will_error": True,
            },
        ]
        for test in data:
            slz = serializers.NoticeConfigSLZ(data=test)
            slz.is_valid()
            if test.pop("will_error", False):
                self.assertTrue(slz.errors)
            else:
                self.assertEqual(slz.validated_data, test)


class TestFilterConfigSLZ(TestCase):
    def test_to_internal_value(self):
        data = [
            {
                "type": "black_list",
                "match": "contains",
                "items": ["error_keyword"],
            },
            {
                "type": "white_list",
                "match": "regex_match",
                "items": ["error_\\d+"],
            },
            {
                "type": "white_list",
                "match": "contains",
                "items": [],
            },
            {
                "type": "invalid_type",
                "match": "contains",
                "items": [],
                "will_error": True,
            },
            {
                "type": "black_list",
                "match": "invalid_match",
                "items": [],
                "will_error": True,
            },
            {
                "type": "white_list",
                "match": "regex_match",
                "items": ["[invalid"],
                "will_error": True,
            },
        ]
        for test in data:
            slz = serializers.FilterConfigSLZ(data=test)
            slz.is_valid()
            if test.pop("will_error", False):
                self.assertTrue(slz.errors)
            else:
                self.assertEqual(slz.validated_data, test)


class _AlarmStrategyRepresentationCase(TypedDict):
    instance: AlarmStrategy
    gateway_label_ids: list[int]
    expected: dict[str, object]


class TestAlarmStrategyInputSLZ(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.gateway = G(Gateway)
        cls.request = SimpleNamespace(gateway=cls.gateway)

    def test_to_internal_value(self):
        label_1 = G(APILabel, gateway=self.gateway)
        label_2 = G(APILabel, gateway=self.gateway)

        data = [
            {
                "id": 1,
                "name": "test",
                "alarm_type": "resource_backend",
                "alarm_subtype": "status_code_5xx",
                "gateway_label_ids": [label_1.id, label_2.id],
                "config": {
                    "detect_config": {
                        "duration": 60,
                        "method": "gte",
                        "count": 10,
                    },
                    "converge_config": {
                        "duration": 60,
                    },
                    "notice_config": {
                        "notice_way": ["wechat", "im"],
                        "notice_role": ["maintainer"],
                        "notice_extra_receiver": ["admin"],
                    },
                },
                "expected": {
                    "gateway": self.gateway,
                    "name": "test",
                    "alarm_type": "resource_backend",
                    "alarm_subtype": "status_code_5xx",
                    "gateway_label_ids": [label_1.id, label_2.id],
                    "config": json.dumps(
                        {
                            "detect_config": {
                                "duration": 60,
                                "method": "gte",
                                "count": 10,
                            },
                            "converge_config": {
                                "duration": 60,
                            },
                            "notice_config": {
                                "notice_way": ["wechat", "im"],
                                "notice_role": ["maintainer"],
                                "notice_extra_receiver": ["admin"],
                            },
                            "filter_config": None,
                        }
                    ),
                },
            },
            {
                "id": 2,
                "name": "test_with_filter",
                "alarm_type": "resource_backend",
                "alarm_subtype": "status_code_5xx",
                "gateway_label_ids": [label_1.id, label_2.id],
                "config": {
                    "detect_config": {
                        "duration": 60,
                        "method": "gte",
                        "count": 10,
                    },
                    "converge_config": {
                        "duration": 60,
                    },
                    "notice_config": {
                        "notice_way": ["wechat", "im"],
                        "notice_role": ["maintainer"],
                        "notice_extra_receiver": ["admin"],
                    },
                    "filter_config": {
                        "type": "black_list",
                        "match": "contains",
                        "items": ["ignore_this"],
                    },
                },
                "expected": {
                    "gateway": self.gateway,
                    "name": "test_with_filter",
                    "alarm_type": "resource_backend",
                    "alarm_subtype": "status_code_5xx",
                    "gateway_label_ids": [label_1.id, label_2.id],
                    "config": json.dumps(
                        {
                            "detect_config": {
                                "duration": 60,
                                "method": "gte",
                                "count": 10,
                            },
                            "converge_config": {
                                "duration": 60,
                            },
                            "notice_config": {
                                "notice_way": ["wechat", "im"],
                                "notice_role": ["maintainer"],
                                "notice_extra_receiver": ["admin"],
                            },
                            "filter_config": {
                                "type": "black_list",
                                "match": "contains",
                                "items": ["ignore_this"],
                            },
                        }
                    ),
                },
            },
        ]
        for test in data:
            slz = serializers.AlarmStrategyInputSLZ(data=test, context={"request": self.request})
            slz.is_valid()
            self.assertEqual(slz.validated_data, test["expected"])

    def test_to_representation(self):
        label_1 = G(APILabel, gateway=self.gateway)
        label_2 = G(APILabel, gateway=self.gateway)

        data: list[_AlarmStrategyRepresentationCase] = [
            {
                "instance": G(
                    AlarmStrategy,
                    gateway=self.gateway,
                    name="test",
                    alarm_type="resource_backend",
                    alarm_subtype="status_code_5xx",
                    _config=json.dumps(
                        {
                            "detect_config": {
                                "duration": 60,
                                "method": "gte",
                                "count": 10,
                            },
                            "converge_config": {
                                "duration": 60,
                            },
                            "notice_config": {
                                "notice_way": ["wechat", "im"],
                                "notice_role": ["creator", "maintainer"],
                                "notice_extra_receiver": ["admin"],
                            },
                        }
                    ),
                    _effective_stages="prod,test",
                ),
                "gateway_label_ids": [label_1.id, label_2.id],
                "expected": {
                    "id": None,
                    "name": "test",
                    "alarm_type": "resource_backend",
                    "alarm_subtype": "status_code_5xx",
                    "gateway_label_ids": sorted([label_1.id, label_2.id]),
                    "config": {
                        "detect_config": {
                            "duration": 60,
                            "method": "gte",
                            "count": 10,
                        },
                        "converge_config": {
                            "duration": 60,
                        },
                        "notice_config": {
                            "notice_way": ["wechat", "im"],
                            "notice_role": ["creator", "maintainer"],
                            "notice_extra_receiver": ["admin"],
                        },
                        "filter_config": None,
                    },
                    "effective_stages": ["prod", "test"],
                },
            }
        ]
        for test in data:
            test["instance"].api_labels.set(test["gateway_label_ids"])
            test["expected"]["id"] = test["instance"].id

            slz = serializers.AlarmStrategyInputSLZ(instance=test["instance"])
            slz_data = slz.data

            slz_data["gateway_label_ids"] = sorted(slz_data["gateway_label_ids"])
            self.assertEqual(slz_data, test["expected"], dict(slz_data))


class TestAlarmRecordOutputSLZ(TestCase):
    def test_to_representation(self):
        gateway = G(Gateway)
        alarm_strategy = G(AlarmStrategy, gateway=gateway, name="test")
        alarm_record = G(AlarmRecord, created_time=dummy_time.time, comment="hello")
        alarm_record.alarm_strategies.set([alarm_strategy])

        slz = serializers.AlarmRecordQueryOutputSLZ(instance=alarm_record)

        self.assertEqual(
            slz.data,
            {
                "id": alarm_record.id,
                "alarm_id": alarm_record.alarm_id,
                "status": alarm_record.status,
                "message": alarm_record.message,
                "comment": alarm_record.comment,
                "created_time": dummy_time.str,
                "alarm_strategy_names": ["test"],
            },
        )
