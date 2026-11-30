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
"""generator 随 Skill Creator 下发，在没有 Django 和网关代码的环境里也要能导入、能跑"""

import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import apigateway.biz.skill.generator as portable_package

GENERATOR_DIR = Path(portable_package.__file__).parent

SCRIPT = textwrap.dedent(
    """
    import importlib
    import json
    import pkgutil
    import sys

    BLOCKED = ("django", "blue_krill", "rest_framework", "apigateway")


    class Blocker:
        def find_spec(self, name, path=None, target=None):
            if name.split(".")[0] in BLOCKED:
                raise ImportError(f"blocked: {name}")
            return None


    sys.meta_path.insert(0, Blocker())
    sys.path.insert(0, sys.argv[1])

    import generator
    from generator.declaration import SkillDeclarationError, parse_declaration
    from generator.i18n import gettext

    modules = sorted(info.name for info in pkgutil.iter_modules(generator.__path__))
    for name in modules:
        importlib.import_module(f"generator.{name}")
    try:
        parse_declaration({"name": "demo"})
    except SkillDeclarationError as err:
        messages = sorted({item.message for item in err.items})
    print(json.dumps({"modules": modules, "messages": messages, "gettext": gettext("缺少必填字段")}))
    """
)


def test_import_without_django(tmp_path):
    shutil.copytree(GENERATOR_DIR, tmp_path / "generator", ignore=shutil.ignore_patterns("__pycache__"))

    process = subprocess.run(
        [sys.executable, "-I", "-c", SCRIPT, str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert process.returncode == 0, process.stderr
    result = json.loads(process.stdout)
    expected_modules = sorted(path.stem for path in GENERATOR_DIR.glob("*.py") if path.stem != "__init__")
    assert result["modules"] == expected_modules
    assert "缺少必填字段" in result["messages"]
    assert result["gettext"] == "缺少必填字段"
