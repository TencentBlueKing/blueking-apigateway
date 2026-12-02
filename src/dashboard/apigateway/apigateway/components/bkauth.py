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

from typing import Dict, List, Tuple

from django.conf import settings

from apigateway.common.cache import cache_on_arguments
from apigateway.common.tenant.constants import TENANT_MODE_SINGLE_DEFAULT_TENANT_ID, TenantModeEnum
from apigateway.utils.local import local
from apigateway.utils.url import url_join

from .http import http_get
from .utils import do_legacy_blueking_http_request


class BkAuthAppNotFoundError(Exception):
    """The app does not exist in bkauth."""


def _call_bkauth_api(http_func, path, data, timeout=10):
    # 默认请求头
    headers = {
        "Content-Type": "application/json",
        "X-Request-Id": local.request_id,
        "X-Bk-App-Code": settings.BK_APP_CODE,
        "X-Bk-App-Secret": settings.BK_APP_SECRET,
    }

    url = url_join(settings.BK_AUTH_API_URL, path)

    return do_legacy_blueking_http_request("bkauth", http_func, url, data, headers, timeout)


def _get_app_info_http_get(app_code: str):
    def request(*args, **kwargs):
        ok, resp_data = http_get(*args, **kwargs)
        if not ok:
            response_data = resp_data.get("response_data") or {}
            try:
                raw_code = response_data.get("code")
                code = int(raw_code) if raw_code is not None else None
            except TypeError, ValueError:
                code = None

            # 1903404 is the common NotFound code in bkauth. For get_app_info(), the request path is fixed to
            # /api/v1/apps/{app_code}, so 404 + 1903404 means the app detail does not exist in this context.
            if resp_data.get("status_code") == 404 and code == 1903404:
                raise BkAuthAppNotFoundError(f"app does not exist in bkauth, app_code={app_code}")

        return ok, resp_data

    request.__name__ = http_get.__name__
    return request


def get_app_info(app_code: str) -> Dict:
    """get app info from bkauth

    Args:
        app_code (str): the app code

    Returns:
        Dict: the app info

    only called when ENABLE_MULTI_TENANT_MODE is True
    """
    url_path = f"/api/v1/apps/{app_code}"

    return _call_bkauth_api(_get_app_info_http_get(app_code), url_path, {})


def get_app_tenant_info(app_code: str) -> Tuple[str, str]:
    """get app tenant info

    Args:
        app_code (str): application code

    Returns:
        Tuple[str, str]: tenant mode and tenant id
    """
    if settings.ENABLE_MULTI_TENANT_MODE:
        app_info = get_app_info(app_code)
        tenant_mode = app_info["bk_tenant"]["mode"]
        tenant_id = app_info["bk_tenant"]["id"]
    else:
        tenant_mode = TenantModeEnum.SINGLE.value
        tenant_id = TENANT_MODE_SINGLE_DEFAULT_TENANT_ID

    return tenant_mode, tenant_id


@cache_on_arguments(expiration_time=60)
def get_app_tenant_info_cached(app_code: str) -> Tuple[str, str]:
    return get_app_tenant_info(app_code)


def list_apps_of_tenant(
    tenant_mode: str, tenant_id: str, page: int = 1, page_size: int = 100
) -> Tuple[int, List[Dict]]:
    url_path = "/api/v1/apps"
    data = {
        "tenant_mode": tenant_mode,
        "page": page,
        "page_size": page_size,
    }
    if tenant_id:
        data["tenant_id"] = tenant_id

    result = _call_bkauth_api(http_get, url_path, data)
    return result["count"], result["results"]


@cache_on_arguments(expiration_time=300)
def list_all_apps_of_tenant(tenant_mode: str, tenant_id: str) -> List[Dict]:
    """get apps of specific tenant

    Args:
        tenant_mode (str): the tenant mode
        tenant_id (str): the tenant id

    Returns:
        List[Dict]: app info list

    only called when ENABLE_MULTI_TENANT_MODE is True
    """
    page_size = 100

    # get first page
    count1, results1 = list_apps_of_tenant(tenant_mode, tenant_id, page=1, page_size=page_size)
    if count1 <= page_size:
        return results1

    all_results = []
    all_results.extend(results1)

    # get the rest pages
    rest_pages = (count1 + page_size - 1) // page_size
    for page in range(2, rest_pages + 1):
        _, results2 = list_apps_of_tenant(tenant_mode, tenant_id, page=page, page_size=page_size)
        all_results.extend(results2)

    return all_results


@cache_on_arguments(expiration_time=300)
def list_available_apps_for_tenant(tenant_mode: str, tenant_id: str) -> List[Dict]:
    """get apps of tenant global + specific tenant

    Args:
        tenant_mode (str): the tenant mode
        tenant_id (str): the tenant id

    Returns:
        List[Dict]: app info list

    only called when ENABLE_MULTI_TENANT_MODE is True
    """
    # list tenant_mode=global apps
    global_apps = list_all_apps_of_tenant("global", "")
    # list the tenant's apps
    tenant_apps = list_all_apps_of_tenant(tenant_mode, tenant_id)
    return global_apps + tenant_apps
