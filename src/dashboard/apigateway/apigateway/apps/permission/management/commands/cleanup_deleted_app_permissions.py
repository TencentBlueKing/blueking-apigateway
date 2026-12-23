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

from itertools import batched
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apigateway.apps.permission.constants import OAUTH2_BUILTIN_APP_CODES, VIRTUAL_APP_CODE_PREFIX
from apigateway.apps.permission.models import AppGatewayPermission, AppResourcePermission
from apigateway.common.constants import APP_CODE_PATTERN


class Command(BaseCommand):
    help = (
        "Preview or delete all gateway and resource grants for apps confirmed by PaaS as deleted for over a year. "
        "Verify the codes have not been reused. This command does not query PaaS or check deletion dates."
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
        with transaction.atomic():
            for batch in batched(app_codes, 500, strict=False):
                gateways = AppGatewayPermission.objects.filter(bk_app_code__in=batch)
                gateway_count += gateways.delete()[0] if apply else gateways.count()
                resources = AppResourcePermission.objects.filter(bk_app_code__in=batch)
                resource_count += resources.delete()[0] if apply else resources.count()

        self.stdout.write(
            f"mode={'apply' if apply else 'dry-run'} requested_apps={len(app_codes)} "
            f"gateway_permissions={gateway_count} resource_permissions={resource_count}"
        )
