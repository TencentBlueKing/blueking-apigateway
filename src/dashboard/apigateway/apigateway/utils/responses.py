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

from typing import Any, Dict, List, Union

from django.http import FileResponse, HttpResponse, JsonResponse
from rest_framework import status


class FailJsonResponse(JsonResponse):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: Union[List[Dict[str, Any]], None] = None,
        data: Union[Dict, List, None] = None,
    ):
        body = {
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
                "data": data or {},
            }
        }

        super(FailJsonResponse, self).__init__(body, status=status)


def OKJsonResponse(status: int = status.HTTP_200_OK, data: Union[Dict, List, None] = None):  # noqa: N802
    if status == 204:
        return HttpResponse(status=204)

    body = {"data": data}
    return JsonResponse(body, status=status)


class V1FailJsonResponse(JsonResponse):
    """for legacy open api only!!!"""

    def __init__(self, message, **kwargs):
        data = {}
        if kwargs:
            data.update(kwargs)

        data.setdefault("code", 40000)
        data.setdefault("data", None)

        # high priority
        data.update(
            {
                "result": False,
                "message": message,
            }
        )

        super(V1FailJsonResponse, self).__init__(data, status=status.HTTP_400_BAD_REQUEST)


class V1OKJsonResponse(JsonResponse):
    """for legacy open api only!!!"""

    def __init__(self, message="OK", **kwargs):
        data = {}
        if kwargs:
            data.update(kwargs)

        data.setdefault("code", 0)
        data.setdefault("data", None)

        # high priority
        data.update(
            {
                "result": True,
                "message": message,
            }
        )

        super(V1OKJsonResponse, self).__init__(data)


class DownloadableResponse(FileResponse):
    def __init__(self, streaming_content=(), filename=None, *, charset: str | None = None):
        # Encode the whole body at once. Windows uses utf-8-sig, and encoding per character inserts a BOM before each one.
        if isinstance(streaming_content, (str, bytes)):
            streaming_content = [streaming_content]
        super().__init__(streaming_content, charset=charset)

        self["Content-Type"] = "application/octet-stream"
        self["Content-Disposition"] = f'attachment;filename="{filename}"'

        # support CORS
        self["Access-Control-Allow-Origin"] = "*"
        self["Access-Control-Allow-Headers"] = "Content-Type,Content-Disposition"
        self["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
        self["Access-Control-Expose-Headers"] = "Content-Type,Content-Disposition"
