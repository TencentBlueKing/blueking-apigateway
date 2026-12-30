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
import hashlib
from concurrent.futures import ThreadPoolExecutor
from itertools import batched
from tempfile import TemporaryDirectory
from typing import IO, Any, AnyStr, Dict, List, Optional, Union

from django.utils.translation import gettext as _
from openapi_spec_validator.versions import OPENAPIV2

from apigateway.apps.support.constants import DocLanguageEnum, OpenAPIFormatEnum
from apigateway.apps.support.models import ResourceDoc
from apigateway.biz.openapi import OpenAPIExtensionEnum, OpenAPIImportManager, convert_operation_v3_to_v2
from apigateway.biz.resource_doc import ArchiveFileFactory, NoResourceDocError
from apigateway.common.error_codes import error_codes
from apigateway.common.exceptions import SchemaValidationError
from apigateway.core.models import Gateway, Resource
from apigateway.service.resource_version import OpenAPIExportManager
from apigateway.utils.archivefile import ArchiveValidationError

from .generators import Jinja2ToMarkdownGenerator, OpenAPIToMarkdownGenerator
from .models import ArchiveDoc, OpenAPIDoc


class BaseParser:
    def __init__(self, gateway_id: int):
        self.gateway_id = gateway_id

    def _enrich_docs(self, docs: Union[List[ArchiveDoc], List[OpenAPIDoc]]):
        """
        丰富文档数据
        - 补全解析文档对应的资源、资源文档对象
        - 判断文档内容是否变更
        """
        resources = {resource.name: resource for resource in Resource.objects.filter(gateway_id=self.gateway_id)}
        # en/zh share the same resource_id, use add language to distinguish
        resource_docs = {
            f"{resource_doc.language}:{resource_doc.resource_id}": resource_doc
            for resource_doc in ResourceDoc.objects.filter(gateway_id=self.gateway_id)
        }
        for doc in docs:
            doc.resource = resources.get(doc.resource_name)
            if doc.resource:
                doc.resource_doc = resource_docs.get(f"{doc.language.value}:{doc.resource.id}")

            if doc.resource_doc:
                doc.content_changed = self._generate_md5(doc.content) != self._generate_md5(doc.resource_doc.content)

    def _generate_md5(self, content: str) -> str:
        return hashlib.md5(content.encode("utf-8")).hexdigest()


class ArchiveParser(BaseParser):
    """
    归档文件解析
    - 解析归档文件，提取文档语言、文档内容、资源名称
    - 根据文档语言、资源名称，获取出资源、资源文档对象
    """

    def parse(self, archive_file: IO[AnyStr]) -> List[ArchiveDoc]:
        """
        :param archive_file: 归档文件
        """
        with TemporaryDirectory() as output_dir:
            try:
                files = ArchiveFileFactory.from_fileobj(archive_file).extractall(output_dir, archive_file)
            except ArchiveValidationError as err:
                raise error_codes.INVALID_ARGUMENT.format(_("归档文件超出导入限制，请减少文件数量或大小。")) from err
            files = self._filter_files(files)
            docs = self._parse(files)
            self._enrich_docs(docs)
            return docs

    def _filter_files(self, files: Dict[str, str]) -> Dict[str, str]:
        """
        过滤文件
        - 只保留 1 ~ 3 级目录的文件，如 en/get_users.md, docs/en/get_users.md,
          docs/en/user/get_users.md
        - 忽略 .. 开头的目录下的文件，如 Kubernetes ConfigMap 挂载生成的 zh/..data/、zh/..2026_12_08_08_08_00.123/，
          其中的文件与语言目录下的可见文件是同一份文档
        """
        available_languages = DocLanguageEnum.get_values()
        filtered_files = {}
        for filename, filepath in files.items():
            parts = filename.split("/")
            # parts[:-1] 为目录段，ConfigMap 挂载生成的目录均以 .. 开头
            if any(part.startswith("..") for part in parts[:-1]):
                continue

            if len(parts) in [2, 3] or (len(parts) == 4 and parts[1] in available_languages):
                filtered_files[filename] = filepath

        return filtered_files

    def _parse(self, files: Dict[str, str]) -> List[ArchiveDoc]:
        """
        :param files: filename to full filepath
        """
        docs = []
        for filename, filepath in files.items():
            language = self._extract_language(filename)
            if not language:
                continue

            resource_name = self._extract_resource_name(filename)
            if not resource_name:
                continue

            docs.append(
                ArchiveDoc(
                    resource_name=resource_name,
                    language=DocLanguageEnum(language),
                    content=Jinja2ToMarkdownGenerator(filename, filepath, language=language).generate_doc_content(),
                    filename=filename,
                )
            )

        if not docs:
            raise NoResourceDocError(_("无有效的资源文档。"))

        return docs

    def _extract_language(self, filename: str) -> Optional[str]:
        """
        根据文件名提取语言

        :param filename: 形如：en/get_user.md, docs/en/get_users.md, docs/en/user/get_users.md
        """
        parts = filename.rsplit("/", 3)
        if len(parts) < 2:
            return None

        available_languages = DocLanguageEnum.get_values()
        # 优先兼容原有的「语言/资源文档」目录结构
        language = parts[-2]
        if language in available_languages:
            return language

        # 支持在语言目录下增加一层分类目录
        if len(parts) >= 3:
            language = parts[-3]
            if language in available_languages:
                return language

        return None

    def _extract_resource_name(self, filename: str) -> Optional[str]:
        """
        根据文件名提取资源名称
        - 忽略下划线开头的文件以及._开头的(mac压缩的文件解压会包含._重名文件)
        - 忽略非 .md, .md.j2 结尾的文件

        :param filename: 形如：en/get_user.md, docs/en/get_users.md
        """
        name = filename.rsplit("/", 1)[-1]

        if name.startswith(("_", "._")):
            return None

        if name.endswith(".md"):
            return name[:-3]

        if name.endswith(".md.j2"):
            # `.md.j2` 结尾的为 jinja2 模板文件，用于支持文档的模板渲染
            return name[:-6]

        return None


class OpenAPIParser(BaseParser):
    """Swagger 描述文件解析"""

    def parse(self, swagger: str, language: DocLanguageEnum) -> List[OpenAPIDoc]:
        docs = self._parse(swagger, language)
        self._enrich_docs(docs)
        return docs

    def parse_resource_data(self, resources: List[Dict[str, Any]], language: DocLanguageEnum) -> List[OpenAPIDoc]:
        """根据已校验的资源导入 DTO 生成文档，避免再次走 OpenAPI 资源导入校验。"""
        docs = []
        gateway = Gateway.objects.get(id=self.gateway_id)
        exporter = OpenAPIExportManager(include_bk_apigateway_resource=False)
        for resource in resources:
            content = exporter.export_openapi([resource], file_type=OpenAPIFormatEnum.YAML.value)
            openapi_manager = OpenAPIImportManager.load_from_content(gateway, content)
            docs.extend(
                self._parse_paths(
                    paths=openapi_manager.data["paths"],
                    language=language,
                    is_openapi_v2="swagger" in openapi_manager.data,
                )
            )

        self._enrich_docs(docs)
        return docs

    def _parse_paths(
        self,
        paths: Dict[str, Any],
        language: DocLanguageEnum,
        is_openapi_v2: bool,
    ) -> List[OpenAPIDoc]:
        operations = [
            (path, method, operation if is_openapi_v2 else convert_operation_v3_to_v2(operation))
            for path, path_item in paths.items()
            for method, operation in path_item.items()
            if method != OpenAPIExtensionEnum.METHOD_ANY.value
        ]
        if not operations:
            return []

        batches = list(batched(operations, 4, strict=False))
        if len(batches) == 1:
            return self._render_batch(batches[0], language)

        # Keep database reads and writes on the request thread. map preserves the input order.
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = pool.map(lambda batch: self._render_batch(batch, language), batches, buffersize=2)
            return [doc for batch in results for doc in batch]

    @staticmethod
    def _render_batch(operations: tuple[tuple[str, str, dict], ...], language: DocLanguageEnum) -> list[OpenAPIDoc]:
        contents = {}
        if len(operations) > 1:
            paths: dict[str, dict] = {}
            for path, method, operation in operations:
                paths.setdefault(path, {})[method] = operation
            swagger = OpenAPIExportManager().get_swagger_by_paths(paths, OpenAPIFormatEnum.YAML)
            contents = OpenAPIToMarkdownGenerator(swagger, language).generate_batch()
            if contents.keys() != {(path, method) for path, method, _ in operations}:
                contents = {}

        docs = []
        for path, method, operation in operations:
            name = operation["operationId"]
            openapi = OpenAPIExportManager(title=name).get_swagger_by_paths(
                {path: {method: operation}}, OpenAPIFormatEnum.YAML
            )
            content = (
                contents.get((path, method)) or OpenAPIToMarkdownGenerator(openapi, language).generate_doc_content()
            )
            docs.append(OpenAPIDoc(resource_name=name, language=language, content=content, openapi=openapi))
        return docs

    def _parse(self, openapi: str, language: DocLanguageEnum) -> List[OpenAPIDoc]:
        gateway = Gateway.objects.get(id=self.gateway_id)
        openapi_manager = OpenAPIImportManager.load_from_content(gateway, openapi)

        validate_err_list = openapi_manager.validate()
        if len(validate_err_list) > 0 or not openapi_manager.parser:
            raise SchemaValidationError("")

        return self._parse_paths(
            paths=openapi_manager.parser.get_paths(),
            language=language,
            is_openapi_v2=openapi_manager.version == OPENAPIV2,
        )
