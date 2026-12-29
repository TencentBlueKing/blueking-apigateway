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
import ast
from pathlib import Path

import pytest
from bkapi_client_generator import GenerateFailed

from apigateway.biz.sdk.exceptions import GenerateError
from apigateway.biz.sdk.generators import PythonTemplateGenerator


@pytest.fixture
def python_generator(sdk_context):
    return PythonTemplateGenerator(context=sdk_context)


def test_python_generator(public_api_resources, output_dir, tmpdir, python_generator: PythonTemplateGenerator):
    python_generator.generate(output_dir, public_api_resources)
    assert tmpdir.join("setup.py").exists()


def test_python_generator_uses_safe_setup_py_description(
    public_api_resources,
    output_dir,
    tmpdir,
    python_generator: PythonTemplateGenerator,
):
    gateway = python_generator.context.resource_version.gateway
    gateway.name = "demo-gateway"
    gateway.description = "gateway description '''\nINJECTED = 'should stay data'\n#"

    python_generator.generate(output_dir, public_api_resources)

    setup_source = tmpdir.join("setup.py").read()
    tree = ast.parse(setup_source)
    setup_call = next(
        node for node in ast.walk(tree) if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "setup"
    )
    description_arg = next(keyword for keyword in setup_call.keywords if keyword.arg == "description")
    assert isinstance(description_arg.value, ast.Constant)
    assert description_arg.value.value == "an SDK for demo-gateway on bk-apigateway"


def test_python_generator_preserves_dependency_error(public_api_resources, output_dir, python_generator, mocker):
    failure = GenerateFailed("template does not exist")
    mocker.patch("apigateway.biz.sdk.generators.openapi.generate_client", side_effect=failure)

    with pytest.raises(GenerateError, match="template does not exist") as exc_info:
        python_generator.generate(output_dir, public_api_resources)

    assert exc_info.value.__cause__ is failure


def test_python_client_targets_original_gateway(public_api_resources, output_dir, python_generator):
    gateway_name = "bp-e2e-docs-my4mo20z50f3i"
    python_generator.context.resource_version.gateway.name = gateway_name
    python_generator.context.package = gateway_name
    python_generator.context.name = f"bkapi-{gateway_name}"

    python_generator.generate(output_dir, public_api_resources)

    (client,) = Path(output_dir).glob("bkapi/*/client.py")
    tree = ast.parse(client.read_text())
    api_names = [
        ast.literal_eval(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and any(getattr(target, "id", "") == "_api_name" for target in node.targets)
    ]
    assert api_names == [gateway_name]
