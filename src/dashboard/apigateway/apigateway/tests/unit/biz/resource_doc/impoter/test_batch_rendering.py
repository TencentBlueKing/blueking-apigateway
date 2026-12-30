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
from threading import Barrier, Lock

import pytest

from apigateway.apps.support.constants import DocLanguageEnum
from apigateway.biz.resource_doc.importer import OpenAPIParser, OpenAPIToMarkdownGenerator, generators
from apigateway.utils.yaml import yaml_loads


def _paths(count):
    return {f"/{i}": {"get": {"operationId": f"op_{i}"}} for i in range(count)}


def test_batches_run_two_at_a_time_in_request_order(mocker):
    barrier = Barrier(2, timeout=5)
    lock = Lock()
    active = peak = 0

    def render(generator):
        nonlocal active, peak
        paths = yaml_loads(generator.openapi_data)["paths"]
        with lock:
            active += 1
            peak = max(peak, active)
        barrier.wait()
        with lock:
            active -= 1
        return {(path, "get"): path for path in reversed(paths)}

    mocker.patch.object(OpenAPIToMarkdownGenerator, "generate_batch", render)
    docs = OpenAPIParser(1)._parse_paths(_paths(16), DocLanguageEnum.ZH, True)
    assert peak == 2
    assert [(doc.resource_name, doc.content) for doc in docs] == [(f"op_{i}", f"/{i}") for i in range(16)]


@pytest.mark.parametrize(
    "output",
    [
        None,
        "unframed",
        "#\nGET /0\nfirst#",
        "#\nGET /0\nfirst#\nGET /1\nsecond#\nGET /0\nduplicate#",
        "#\nGET /0\nfirst#\nGET /1\nsecond#shared models",
        "#Foo \nGET /0\nfirst#Foo \nGET /1\nsecond#",
        "#\nGET /0\nfirst#\nGET /1\n#",
    ],
)
def test_invalid_batch_retries_each_operation(mocker, output):
    def run(args, **kwargs):
        if output is None:
            raise subprocess.CalledProcessError(1, args)
        args[args.index("--output") + 1].write_text(output)

    mocker.patch.object(generators, "uuid4", return_value=mocker.Mock(hex="#"))
    mocker.patch.object(generators.subprocess, "run", side_effect=run)
    single = mocker.patch.object(OpenAPIToMarkdownGenerator, "generate_doc_content", side_effect=["a", "b"])
    docs = OpenAPIParser(1)._parse_paths(_paths(2), DocLanguageEnum.EN, True)
    assert [doc.content for doc in docs] == ["a", "b"]
    assert single.call_count == 2


def test_single_operation_failure_propagates(mocker):
    mocker.patch.object(OpenAPIToMarkdownGenerator, "generate_batch", return_value={})
    mocker.patch.object(OpenAPIToMarkdownGenerator, "generate_doc_content", side_effect=OSError("failed"))
    with pytest.raises(OSError, match="failed"):
        OpenAPIParser(1)._parse_paths(_paths(2), DocLanguageEnum.ZH, True)
