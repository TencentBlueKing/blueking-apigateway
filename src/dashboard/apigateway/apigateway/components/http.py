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


import logging
import time
import uuid
from urllib.parse import urlparse

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter

from apigateway.utils.sensitive_cleaner import SensitiveCleaner

logger = logging.getLogger("component")


def _enrich_header(headers=None):
    if not headers:
        request_id = str(uuid.uuid4()).replace("-", "")
        return {
            # only add this when the headers is not provided
            "Content-Type": "application/json",
            "X-Request-Id": request_id,
        }

    request_id = headers.get("X-Request-Id")
    if request_id:
        return headers

    request_id = str(uuid.uuid4()).replace("-", "")
    headers["X-Request-Id"] = request_id
    return headers


session = requests.Session()
adapter = HTTPAdapter(pool_connections=settings.REQUESTS_POOL_CONNECTIONS, pool_maxsize=settings.REQUESTS_POOL_MAXSIZE)
session.mount("https://", adapter)
session.mount("http://", adapter)


def _get_json_response(resp):
    try:
        return resp.json() if resp.content else {}
    except ValueError:
        return {}


def _http_request(
    method,
    url,
    headers=None,
    data=None,
    timeout=None,
    verify=False,
    cert=None,
    cookies=None,
    request_session=None,
    sensitive_keys=None,
    **kwargs,
):
    if request_session is None:
        request_session = session

    headers = _enrich_header(headers)
    request_id = headers.get("X-Request-Id")
    log_data = SensitiveCleaner(sensitive_keys).clean(data) if sensitive_keys and data is not None else data

    logger.debug(
        (
            "_http_request: method=%s, url=%s, headers=%s, data=%s, "
            "timeout=%s, verify=%s, cert=%s, cookies=%s, request_id=%s"
        ),
        method,
        url,
        headers,
        log_data,
        timeout,
        verify,
        cert,
        cookies,
        request_id,
    )

    st = time.time()
    try:
        if method == "GET":
            resp = request_session.get(
                url=url,
                headers=headers,
                params=data,
                timeout=timeout,
                verify=verify,
                cert=cert,
                cookies=cookies,
                **kwargs,
            )
        elif method == "HEAD":
            resp = request_session.head(url=url, headers=headers, verify=verify, cert=cert, cookies=cookies, **kwargs)
        elif method == "POST":
            resp = request_session.post(
                url=url,
                headers=headers,
                json=data,
                timeout=timeout,
                verify=verify,
                cert=cert,
                cookies=cookies,
                **kwargs,
            )
        elif method == "DELETE":
            resp = request_session.delete(
                url=url,
                headers=headers,
                json=data,
                timeout=timeout,
                verify=verify,
                cert=cert,
                cookies=cookies,
                **kwargs,
            )
        elif method == "PUT":
            resp = request_session.put(
                url=url,
                headers=headers,
                json=data,
                timeout=timeout,
                verify=verify,
                cert=cert,
                cookies=cookies,
                **kwargs,
            )
        elif method == "PATCH":
            resp = request_session.patch(
                url=url,
                headers=headers,
                json=data,
                timeout=timeout,
                verify=verify,
                cert=cert,
                cookies=cookies,
                **kwargs,
            )
        else:
            return False, {"error": "method not supported"}
    except requests.exceptions.RequestException as e:
        logger.exception("http request error! %s %s, data: %s, request_id: %s", method, url, log_data, request_id)
        return False, {"error": str(e)}
    else:
        # record for /metrics
        latency = int((time.time() - st) * 1000)

        # greater than 200ms
        if latency > 200:
            logger.warning(
                "http slow request! %s %s, request_id: %s, latency: %dms",
                method,
                url,
                request_id,
                latency,
            )

        if resp.status_code > 299:
            content = resp.content[:256] if resp.content else ""
            logger.error(
                "http request fail! %s %s, data: %s, request_id: %s, response.status_code: %s, response.body: %s",
                method,
                url,
                str(log_data),
                request_id,
                resp.status_code,
                content,
            )

            return False, {
                "error": (
                    f"status_code is {resp.status_code}, not 2xx! "
                    f"{method} {urlparse(url).path}, request_id={request_id}, resp.body={content}"
                ),
                "status_code": resp.status_code,
                "response_data": _get_json_response(resp),
            }

        logger.debug(
            "http request success! %s %s, data: %s, request_id: %s, response: %s",
            method,
            url,
            str(log_data),
            request_id,
            resp.text,
        )

        return True, resp.json() if resp.content else {}


def http_get(
    url, data, headers=None, verify=False, cert=None, timeout=None, cookies=None, request_session=None, **kwargs
):
    return _http_request(
        method="GET",
        url=url,
        headers=headers,
        data=data,
        verify=verify,
        cert=cert,
        timeout=timeout,
        cookies=cookies,
        request_session=request_session,
        **kwargs,
    )


def http_post(
    url, data, headers=None, verify=False, cert=None, timeout=None, cookies=None, request_session=None, **kwargs
):
    return _http_request(
        method="POST",
        url=url,
        headers=headers,
        data=data,
        timeout=timeout,
        verify=verify,
        cert=cert,
        cookies=cookies,
        request_session=request_session,
        **kwargs,
    )


def http_put(
    url, data, headers=None, verify=False, cert=None, timeout=None, cookies=None, request_session=None, **kwargs
):
    return _http_request(
        method="PUT",
        url=url,
        headers=headers,
        data=data,
        timeout=timeout,
        verify=verify,
        cert=cert,
        cookies=cookies,
        request_session=request_session,
        **kwargs,
    )


def http_patch(
    url, data, headers=None, verify=False, cert=None, timeout=None, cookies=None, request_session=None, **kwargs
):
    return _http_request(
        method="PATCH",
        url=url,
        headers=headers,
        data=data,
        timeout=timeout,
        verify=verify,
        cert=cert,
        cookies=cookies,
        request_session=request_session,
        **kwargs,
    )


def http_delete(
    url, data, headers=None, verify=False, cert=None, timeout=None, cookies=None, request_session=None, **kwargs
):
    return _http_request(
        method="DELETE",
        url=url,
        headers=headers,
        data=data,
        timeout=timeout,
        verify=verify,
        cert=cert,
        cookies=cookies,
        request_session=request_session,
        **kwargs,
    )
