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
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from apigateway.apps.support.constants import ProgrammingLanguageEnum
from apigateway.biz.sdk.distributors import PypiSourceDistributor
from apigateway.biz.sdk.generators import PythonTemplateGenerator
from apigateway.biz.sdk.packagers.pypi import SourcePackager


@pytest.fixture
def package_searcher(mocker):
    return mocker.MagicMock()


@pytest.fixture
def package_searcher_result(mocker, package_searcher, faker):
    result = mocker.MagicMock(url=faker.url())
    package_searcher.search.return_value = result
    return result


@pytest.fixture
def distributor(faker, mocker, sdk_context, settings, package_searcher):
    settings.PYPI_MIRRORS_CONFIG = {
        PypiSourceDistributor.repository: {
            "index_url": "",
            "repository_url": faker.url(),
            "username": faker.user_name(),
            "password": faker.password(),
        }
    }

    distributor = PypiSourceDistributor(
        context=sdk_context,
    )
    distributor.package_searcher = package_searcher

    return distributor


@pytest.fixture
def sdist(tmpdir, sdk_context):
    dist = tmpdir.join("dist")
    dist.mkdir()

    # Create a simple package structure
    package_dir = tmpdir.join(sdk_context.name)
    package_dir.mkdir()

    init_file = package_dir.join("__init__.py")
    init_file.write("# Sample package")

    # Create a setup.py file with necessary metadata
    setup_py = tmpdir.join("setup.py")
    setup_py.write(f"""\
from setuptools import setup, find_packages

setup(
    name='{sdk_context.name}',
    version='1.0.0',
    packages=find_packages(),
    description='A test Python package',
    author='Your Name',
    author_email='test@example.com',
    url='https://example.com',
)
""")

    # Build the source distribution
    current_dir = os.getcwd()
    os.chdir(tmpdir)
    try:
        subprocess.check_call([sys.executable, "setup.py", "sdist"])
    finally:
        os.chdir(current_dir)
    return str(dist.join(f"{sdk_context.name}-1.0.0.tar.gz"))


@pytest.fixture
def sdk_context(sdk_context):
    sdk_context.language = ProgrammingLanguageEnum.PYTHON
    return sdk_context


def test_pypirc(
    tmpdir, faker, output_dir, python_setup_script, python_setup_history, sdist, distributor: PypiSourceDistributor
):
    with patch("apigateway.biz.sdk.distributors.pypi.subprocess.run") as mock_run:
        mock_run.return_value = SimpleNamespace(stdout="", stderr="", check_returncode=lambda: None)
        distributor.distribute(output_dir, [sdist])

    pypirc_path = tmpdir.join(".pypirc")
    assert pypirc_path.exists()


def test_distribute(
    output_dir,
    sdk_context,
    sdist,
    distributor: PypiSourceDistributor,
    package_searcher_result,
):
    # Mock subprocess.run to prevent actual call to `twine upload`
    with patch("apigateway.biz.sdk.distributors.pypi.subprocess.run") as mock_run:
        mock_run.return_value = SimpleNamespace(stdout="", stderr="", check_returncode=lambda: None)
        result = distributor.distribute(output_dir, [sdist])

    assert sdk_context.config["python"]["is_uploaded_to_pypi"]
    assert sdk_context.config["python"]["repository"] == distributor.repository
    assert result.url == package_searcher_result.url
    assert not result.is_local


def test_distribute_uses_built_project_name(
    output_dir, sdk_context, distributor, package_searcher, public_api_resources, mocker
):
    gateway_name = "bp-e2e-docs"
    sdk_context.resource_version.gateway.name = gateway_name
    sdk_context.name = f"bkapi-{gateway_name}"
    sdk_context.package = gateway_name
    sdk_context.version = "1.0.0"
    index_url = "https://pypi.example/packages/bkapi_bp_e_2e_docs-1.0.0.tar.gz"

    def search(project_name, version):
        if (project_name, version) == ("bkapi-bp-e-2e-docs", "1.0.0"):
            return SimpleNamespace(url=index_url)
        return None

    package_searcher.search.side_effect = search
    PythonTemplateGenerator(context=sdk_context).generate(output_dir, public_api_resources)
    files = SourcePackager(context=sdk_context).pack(output_dir)
    twine = mocker.patch(
        "apigateway.biz.sdk.distributors.pypi.subprocess.run",
        return_value=SimpleNamespace(stdout="", stderr="", check_returncode=lambda: None),
    )
    result = distributor.distribute(output_dir, files)

    assert result.url == index_url
    assert Path(files[0]).is_file()
    assert twine.call_args.args[0] == ["twine", "upload", files[0], "-r", distributor.repository]
    assert sdk_context.name == "bkapi-bp-e2e-docs"
    assert sdk_context.config["python"]["pypi_project_name"] == "bkapi-bp-e-2e-docs"
