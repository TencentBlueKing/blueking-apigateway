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

from unittest import TestCase

from apigateway.apis.web.monitor import serializers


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
