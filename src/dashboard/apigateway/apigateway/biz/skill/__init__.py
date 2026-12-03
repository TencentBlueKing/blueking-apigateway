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

from .constants import (
    SKILL_BUNDLES_DIR,
    SKILL_DECLARATION_CHECK_MAX_SIZE,
    SKILL_DECLARATIONS_DIR,
    SKILL_PACKAGE_MAX_SIZE,
    SkillSyncStatusEnum,
)
from .declaration import check_skill_description, check_skill_display_name, check_skill_tags
from .manager import delete_skill, set_current_version, set_skill_status, update_skill_basic_info
from .package import build_skill_package_files, build_skill_package_zip, get_skill_package_filename
from .skill import SkillHandler
from .syncer import DECLARATION_FILE_PATTERN, sync_platform_bundles, sync_platform_declarations
from .uploader import (
    SkillPackageInvalidError,
    SkillUploadForm,
    check_declaration_yaml,
    check_skill_package,
    publish_gateway_skill,
)
from .writer import SkillArchivedError, SkillVersionExistsError, SkillVersionNotNewerError, get_skill_audit_data

__all__ = [
    # constant
    "DECLARATION_FILE_PATTERN",
    "SKILL_BUNDLES_DIR",
    "SKILL_DECLARATION_CHECK_MAX_SIZE",
    "SKILL_DECLARATIONS_DIR",
    "SKILL_PACKAGE_MAX_SIZE",
    # Enum
    "SkillSyncStatusEnum",
    # class
    "SkillArchivedError",
    "SkillHandler",
    "SkillPackageInvalidError",
    "SkillUploadForm",
    "SkillVersionExistsError",
    "SkillVersionNotNewerError",
    # functions
    "build_skill_package_files",
    "build_skill_package_zip",
    "check_declaration_yaml",
    "check_skill_description",
    "check_skill_display_name",
    "check_skill_package",
    "check_skill_tags",
    "delete_skill",
    "get_skill_audit_data",
    "get_skill_package_filename",
    "publish_gateway_skill",
    "set_current_version",
    "set_skill_status",
    "sync_platform_bundles",
    "sync_platform_declarations",
    "update_skill_basic_info",
    # others
]
