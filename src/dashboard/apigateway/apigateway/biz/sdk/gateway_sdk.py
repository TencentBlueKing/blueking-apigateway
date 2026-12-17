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
from typing import Dict, List

from django.db.models import Count
from django.db.transaction import atomic
from django.template.loader import render_to_string
from django.utils.timezone import now as timezone_now

from apigateway.apps.support.models import GatewaySDK
from apigateway.biz.gateway import GatewayHandler
from apigateway.common.django.translation import get_current_language_code
from apigateway.core.models import Gateway, Release, ReleasedResource
from apigateway.service.resource_version import get_resource_schema
from apigateway.utils import openapi

from .models import SDKDocContext, SDKFactory


class GatewaySDKHandler:
    @classmethod
    def get_stage_sdks(cls, gateway_id: int, language: str) -> List:
        releases = list(
            Release.objects.filter(gateway_id=gateway_id).values(
                "stage__id",
                "stage__name",
                "stage__is_public",
                "resource_version__id",
                "resource_version__version",
            )
        )

        resource_version_ids = [release["resource_version__id"] for release in releases]
        gateway_sdks = cls._get_resource_version_latest_public_sdk(gateway_id, resource_version_ids, language)

        stage_sdks = []
        for release in releases:
            if not release["stage__is_public"]:
                continue

            sdk = gateway_sdks.get(release["resource_version__id"])
            stage_sdks.append(
                {
                    "stage": {
                        "id": release["stage__id"],
                        "name": release["stage__name"],
                    },
                    "resource_version": {
                        "id": release["resource_version__id"],
                        "version": release["resource_version__version"],
                    },
                    "sdk": SDKFactory.create(sdk).as_dict() if sdk else None,
                }
            )

        return stage_sdks

    @staticmethod
    def _get_resource_version_latest_public_sdk(
        gateway_id: int, resource_version_ids: List[int], language: str
    ) -> Dict[int, GatewaySDK]:
        queryset = GatewaySDK.objects.filter(
            gateway_id=gateway_id,
            resource_version_id__in=resource_version_ids,
            is_public=True,
            language=language,
        ).order_by("id")

        sdks = {}
        for sdk in queryset:
            # 按 id 排序，则最后一个即为最新
            sdks[sdk.resource_version_id] = sdk

        return sdks

    @staticmethod
    def get_resource_version_sdk_count_map(resource_version_ids: List[int]):
        queryset = (
            GatewaySDK.objects.filter(resource_version_id__in=resource_version_ids)
            .values("resource_version_id")
            .annotate(count=Count("id"))
        )
        return {item["resource_version_id"]: item["count"] for item in queryset}

    @staticmethod
    def get_sdks(gateway_ids: List[int]) -> Dict[int, List[Dict]]:
        data: Dict[int, List[Dict]] = {}
        queryset = GatewaySDK.objects.filter(gateway_id__in=gateway_ids, is_recommended=True)
        for sdk in queryset:
            sdk_dict = SDKFactory().create(sdk).as_dict()
            gateway_id = sdk.gateway.id
            if gateway_id not in data:
                data[gateway_id] = [sdk_dict]
            else:
                data[gateway_id].append(sdk_dict)

        return data

    @staticmethod
    @atomic
    def mark_is_recommended(sdk: GatewaySDK):
        # 清理之前的标记
        GatewaySDK.objects.filter(
            is_recommended=True,
            gateway=sdk.gateway,
            language=sdk.language,
        ).update(is_public_latest=False, is_recommended=False)

        sdk.is_public_latest = True
        sdk.is_recommended = True
        sdk.save(update_fields=["is_public_latest", "is_recommended"])

    @staticmethod
    def render_usage_example(
        gateway: Gateway, stage_name: str, released_resource: ReleasedResource, programming_language: str
    ) -> str:
        """渲染已发布资源的 SDK 调用示例"""
        sdk = GatewaySDK.objects.filter(
            gateway_id=gateway.id,
            is_recommended=True,
            language=programming_language,
        ).last()

        resource_schema = get_resource_schema(released_resource.resource_version_id, released_resource.resource_id)
        example = openapi.get_openapi_example(resource_schema)

        return render_to_string(
            f"api_sdk/{get_current_language_code()}/{programming_language}_sdk_usage_example.md",
            context=SDKDocContext(
                gateway_name=gateway.name,
                stage_name=stage_name,
                resource_name=released_resource.resource_name,
                sdk_created_time=(sdk and sdk.created_time) or timezone_now(),
                body_example=example.get("body_example", {}),
                path_params=example.get("path_params", {}),
                query_params=example.get("query_params", {}),
                headers=example.get("headers", {}),
                bk_api_url_tmpl=GatewayHandler.get_bk_api_url_tmpl(gateway.id),
            ).as_dict(),
        )
