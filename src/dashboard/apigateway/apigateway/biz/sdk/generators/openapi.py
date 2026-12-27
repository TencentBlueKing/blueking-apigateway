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
import logging
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, Dict, List

from bkapi_client_generator import GenerateFailed, generate_client

from apigateway.apps.support.constants import OpenAPIFormatEnum
from apigateway.biz.sdk.exceptions import GenerateError
from apigateway.biz.sdk.models import Generator
from apigateway.service.resource_version import OpenAPIExportManager
from apigateway.utils.file import write_to_file

logger = logging.getLogger(__name__)


@dataclass
class OpenAPITemplateGenerator(Generator):
    template_name: ClassVar[str] = "demo"

    def _generate_client(self, swagger_path, output_dir):
        try:
            return generate_client(
                name=self.context.name,
                client_package=self.context.package,
                swagger=swagger_path,
                template_name=self.template_name,
                output=output_dir,
            )
        except GenerateFailed as err:
            raise GenerateError(f"failed to generate client package {self.context.name}: {err}") from err
        except Exception as err:  # pylint: disable=broad-except
            raise GenerateError(f"failed to generate client package {self.context.name}") from err

    def generate(self, output_dir: str, resources: List[Dict[str, Any]]):
        exporter = OpenAPIExportManager(
            api_version=self.context.version,
            title=self.context.resource_version.gateway.name,
            description=f"an SDK for {self.context.resource_version.gateway.name} on bk-apigateway",
            include_bk_apigateway_resource=False,
        )

        swagger = exporter.get_swagger_by_resources(resources, OpenAPIFormatEnum.YAML.value)

        with tempfile.TemporaryDirectory() as temp_dir:
            swagger_path = os.path.join(temp_dir, "swagger.yaml")
            write_to_file(swagger, swagger_path)

            package_dir = self._generate_client(
                swagger_path=swagger_path,
                output_dir=temp_dir,
            )

            for name in os.listdir(package_dir):
                shutil.move(os.path.join(package_dir, name), output_dir)


class PythonTemplateGenerator(OpenAPITemplateGenerator):
    template_name = "bkapi_python"

    def _generate_client(self, swagger_path, output_dir):
        package_dir = super()._generate_client(swagger_path, output_dir)
        # The 0.1.30 template applies kebabcase even to the routing identity
        # (e.g. e2e -> e-2e). The endpoint must use the exact gateway name.
        clients = list(Path(package_dir).glob("bkapi/*/client.py"))
        if len(clients) != 1:
            raise GenerateError("expected one generated Python client")
        client = clients[0]
        source, count = re.subn(
            r'^    _api_name = "[^"]*"$',
            lambda _: f"    _api_name = {json.dumps(self.context.resource_version.gateway.name)}",
            client.read_text(encoding="utf-8"),
            flags=re.MULTILINE,
        )
        if count != 1:
            raise GenerateError("expected one Python client gateway name")
        client.write_text(source, encoding="utf-8")
        return package_dir


class GolangTemplateGenerator(OpenAPITemplateGenerator):
    template_name = "bkapi_golang"


class JavaTemplateGenerator(OpenAPITemplateGenerator):
    template_name = "bkapi_java"
