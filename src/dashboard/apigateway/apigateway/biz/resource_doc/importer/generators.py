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
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING
from uuid import uuid4

import bkapi_client_generator
from bkapi_client_generator import generate_markdown
from jinja2 import FileSystemLoader
from jinja2.exceptions import TemplateNotFound, TemplatesNotFound, TemplateSyntaxError
from jinja2.sandbox import SandboxedEnvironment

from apigateway.biz.resource_doc import (
    ResourceDocJinja2TemplateError,
    ResourceDocJinja2TemplateNotFound,
    ResourceDocJinja2TemplateSyntaxError,
)
from apigateway.utils.file import read_file, write_to_file

if TYPE_CHECKING:
    from apigateway.apps.support.constants import DocLanguageEnum

logger = logging.getLogger(__name__)


class Jinja2ToMarkdownGenerator:
    """根据 Jinja2 模版文件，生成 markdown 格式文档"""

    def __init__(self, filename: str, filepath: str, language: str = ""):
        self.filename = filename
        self.filepath = filepath
        self.language = language

    def generate_doc_content(self) -> str:
        if self._is_jinja2_template():
            return self._render_jinja2_template()

        # 检查是否能够打开文件
        try:
            content = read_file(self.filepath)
        except Exception as err:  # pylint: disable=broad-except
            logger.exception("File reading failure for generate_doc_content %s", self.filepath)
            raise ValueError(f"Failed to read file {self.filepath}: {err}")

        # 检查文件编码是否正确
        try:
            decoded_content = content.decode()
        except UnicodeDecodeError as err:
            logger.exception("File encoding error for generate_doc_content %s", self.filepath)
            raise ValueError(f"Error decoding file {self.filepath}: {err}")

        return decoded_content

    def _is_jinja2_template(self) -> bool:
        return self.filepath.endswith(".md.j2")

    def _render_jinja2_template(self) -> str:
        env = SandboxedEnvironment(loader=FileSystemLoader(self._get_template_search_paths()))
        try:
            template = env.get_template(os.path.basename(self.filepath))
            return template.render()
        except TemplateSyntaxError as err:
            logger.exception("TemplateSyntaxError for _render_jinja2_template %s", self.filepath)
            raise ResourceDocJinja2TemplateSyntaxError(self._base_path, self.filename, err)
        except (TemplateNotFound, TemplatesNotFound) as err:
            logger.exception("TemplateNotFound for _render_jinja2_template %s", self.filepath)
            raise ResourceDocJinja2TemplateNotFound(self.filename, err)
        except Exception as err:  # pylint: disable=broad-except
            logger.exception("Unexpected error for _render_jinja2_template %s", self.filepath)
            raise ResourceDocJinja2TemplateError(self.filename, err)

    def _get_template_search_paths(self) -> list[str]:
        template_dir = os.path.dirname(self.filepath)
        search_paths = [template_dir]

        parts = self.filename.rsplit("/", 3)
        if self.language and len(parts) >= 3 and parts[-3] == self.language:
            search_paths.append(os.path.dirname(template_dir))

        return search_paths

    @property
    def _base_path(self) -> str:
        """文档目录地址，如：/tmp/xxx，此目录下为文档语言目录"""
        return self.filepath[: -len(self.filename)]


class OpenAPIToMarkdownGenerator:
    """根据 openapi 生成 markdown 格式文档"""

    def __init__(self, openapi_data: str, language: DocLanguageEnum):
        self.openapi_data = openapi_data
        self.language = language

    def generate_doc_content(self) -> str:
        if not self.openapi_data:
            return ""

        with TemporaryDirectory() as output_dir:
            openapi_filepath = os.path.join(output_dir, "swagger.yaml")
            write_to_file(self.openapi_data, openapi_filepath)
            doc_filepath = generate_markdown(
                swagger=openapi_filepath,
                language=self.language.value,
                output=os.path.join(output_dir, "docs.md"),
            )
            return read_file(doc_filepath).decode().strip()

    def generate_batch(self) -> dict[tuple[str, str], str]:
        """Render several operations with the installed template, or signal a single-operation retry."""
        package = Path(bkapi_client_generator.__file__).parent
        marker = uuid4().hex
        try:
            template = (package / "templates" / "markdown" / self.language.value / "docs.md.gotmpl").read_text()
            # The generator sorts operations. Frame each section with its original method/path
            # and reject any trailing shared models which cannot be assigned to one document.
            start = "{{- range .Operations }}"
            end = "{{- end }}{{/* end .Operations */}}"
            if template.count(start) != 1 or template.count(end) != 1:
                return {}
            header = "{{range .ExtraSchemas}}{{.Name}} {{end}}\n{{.Method}} {{.Path}}\n"
            template = template.replace(start, start + marker + header)
            template = template.replace(end, end + marker)
            with TemporaryDirectory() as directory:
                root = Path(directory)
                swagger = root / "swagger.yaml"
                layout = root / "docs.md.gotmpl"
                output = root / "docs.md"
                swagger.write_text(self.openapi_data)
                layout.write_text(template)
                subprocess.run(
                    [
                        package / "bkapi-client-generator",
                        "markdown",
                        "--template",
                        layout,
                        "--output",
                        output,
                        "--swagger",
                        swagger,
                    ],
                    check=True,
                )
                sections = output.read_bytes().decode().split(marker)
        except OSError, UnicodeError, subprocess.CalledProcessError:
            return {}

        if sections[0].strip() or sections[-1].strip():
            return {}
        contents = {}
        schema_names: set[str] = set()
        for section in sections[1:-1]:
            schemas, _, document = section.partition("\n")
            # A shared generated type name can refer to different inline schemas.
            if not schema_names.isdisjoint(schemas.split()):
                return {}
            schema_names.update(schemas.split())
            header, _, body = document.partition("\n")
            method, _, path = header.partition(" ")
            key = (path, method.lower())
            if key in contents or not body.strip():
                return {}
            contents[key] = body.strip()
        return contents
