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
import sys
from dataclasses import dataclass
from pathlib import Path
from subprocess import check_output
from typing import List

from apigateway.apps.support.constants import ProgrammingLanguageEnum
from apigateway.biz.sdk.exceptions import PackError
from apigateway.biz.sdk.models import Packager

logger = logging.getLogger(__name__)


@dataclass
class SourcePackager(Packager):
    def pack(self, output_dir: str) -> List[str]:
        self.context.config = {
            ProgrammingLanguageEnum.PYTHON.value: {
                "is_uploaded_to_pypi": False,
            }
        }

        stdout = check_output(
            [sys.executable, "setup.py", "sdist"],
            env={"HOME": output_dir},
            cwd=output_dir,
        )

        logger.info("stdout %s", stdout)

        archives = list((Path(output_dir) / "dist").glob("*.tar.gz"))
        if len(archives) != 1 or not archives[0].is_file():
            raise PackError("expected exactly one Python source archive")

        return [str(archives[0])]
