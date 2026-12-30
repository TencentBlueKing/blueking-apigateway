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
import subprocess
from pathlib import Path

import pytest

from apigateway.apps.support.constants import DocLanguageEnum
from apigateway.biz.resource_doc.importer import OpenAPIParser
from apigateway.utils.yaml import yaml_loads

pytestmark = pytest.mark.no_meta_schema


@pytest.mark.parametrize("language,v2", [(DocLanguageEnum.ZH, True), (DocLanguageEnum.EN, False)])
def test_batch_matches_single_operation_documents(mocker, language, v2):
    # Multiple methods on one path, non-alphabetical operation IDs and a final partial batch.
    paths = {}
    for index, name in enumerate(["z_list", "add", "remove", "edit", "find"]):
        schema = {"type": "object", "properties": {name: {"type": "string"}}}
        response = {"description": "OK"}
        if v2:
            response["schema"] = schema
            response["examples"] = {"text/plain": "first\rsecond"}
        else:
            response["content"] = {"application/json": {"schema": schema}}
        method = "get" if index % 2 == 0 else "post"
        paths.setdefault(f"/items/{index // 2}", {})[method] = {
            "operationId": name,
            "summary": f"接口 {name}",
            "responses": {"200": response},
        }

    parser = OpenAPIParser(gateway_id=1)
    expected = [
        parser._parse_paths({path: {method: operation}}, language, v2)[0]
        for path, methods in paths.items()
        for method, operation in methods.items()
    ]
    calls = []
    popen = subprocess.Popen

    def capture(args, *a, **kw):
        spec = yaml_loads(Path(args[args.index("--swagger") + 1]).read_text())
        calls.append(sum(len(methods) for methods in spec["paths"].values()))
        return popen(args, *a, **kw)

    mocker.patch("subprocess.Popen", side_effect=capture)
    actual = parser._parse_paths(paths, language, v2)
    assert actual == expected
    assert sorted(calls) == [1, 4]
