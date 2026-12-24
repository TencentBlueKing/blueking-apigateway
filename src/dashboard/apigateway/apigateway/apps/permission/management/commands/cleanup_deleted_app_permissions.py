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

import time
from itertools import batched, zip_longest
from pathlib import Path
from typing import TYPE_CHECKING

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apigateway.apps.permission.constants import OAUTH2_BUILTIN_APP_CODES, VIRTUAL_APP_CODE_PREFIX
from apigateway.apps.permission.models import AppGatewayPermission, AppResourcePermission
from apigateway.common.constants import APP_CODE_PATTERN

if TYPE_CHECKING:
    from collections.abc import Iterator

    from django.db.models import QuerySet

DELETE_BATCH_SIZE = 500


def _iter_id_batches(permissions: QuerySet) -> Iterator[list[int]]:
    ids = permissions.order_by("pk").values_list("pk", flat=True)
    page = ids
    while batch := list(page[:DELETE_BATCH_SIZE]):
        yield batch
        if len(batch) < DELETE_BATCH_SIZE:
            return
        page = ids.filter(pk__gt=batch[-1])


class Command(BaseCommand):
    help = (
        "Preview or delete all gateway and resource grants for apps confirmed by PaaS as deleted for over a year. "
        "Verify the codes have not been reused. This command does not query PaaS or check deletion dates. "
        "Each batch commits independently. After a failure, verify the list before rerunning."
    )

    def add_arguments(self, parser: CommandParser):
        source = parser.add_mutually_exclusive_group(required=True)
        source.add_argument("--app-codes", nargs="+", help="Space-separated app codes")
        source.add_argument("--file", help="UTF-8 file with one app code per line")
        parser.add_argument("--apply", action="store_true", help="Delete matching grants (default is dry-run)")

    def handle(self, *args, **options):
        codes = options["app_codes"]
        if path := options["file"]:
            try:
                lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
            except (OSError, UnicodeError) as err:
                raise CommandError(f"Cannot read app codes from {path}: {err}") from err
            codes = [line.strip() for line in lines if line.strip()]

        if not codes:
            raise CommandError("No app codes supplied")
        app_codes = sorted(set(codes))
        for code in app_codes:
            if (
                not APP_CODE_PATTERN.fullmatch(code)
                or code in OAUTH2_BUILTIN_APP_CODES
                or code.startswith(VIRTUAL_APP_CODE_PREFIX)
            ):
                raise CommandError(f"Invalid or reserved app code: {code!r}")

        apply = options["apply"]
        gateway_count = resource_count = 0
        for batch in batched(app_codes, 500, strict=False):
            gateways = AppGatewayPermission.objects.filter(bk_app_code__in=batch)
            resources = AppResourcePermission.objects.filter(bk_app_code__in=batch)
            if not apply:
                gateway_count += gateways.count()
                resource_count += resources.count()
                continue

            # One app may have many grants. Bound each transaction by rows in each table.
            for gateway_ids, resource_ids in zip_longest(_iter_id_batches(gateways), _iter_id_batches(resources)):
                if gateway_count or resource_count:
                    time.sleep(0.1)
                with transaction.atomic():
                    if gateway_ids:
                        gateway_count += gateways.filter(pk__in=gateway_ids).delete()[0]
                    if resource_ids:
                        resource_count += resources.filter(pk__in=resource_ids).delete()[0]

        self.stdout.write(
            f"mode={'apply' if apply else 'dry-run'} requested_apps={len(app_codes)} "
            f"gateway_permissions={gateway_count} resource_permissions={resource_count}"
        )
