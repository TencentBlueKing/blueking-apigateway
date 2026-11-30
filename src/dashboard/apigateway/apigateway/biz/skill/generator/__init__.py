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
"""按声明生成 Skill：解析、校验声明并渲染 SKILL.md，不依赖 Django、数据库和 apigateway 的其他包。

网关上传、内置注入和 Skill Creator 的本地脚本共用这一份代码：注入 Skill Creator 时，
这个目录原样复制进包的 scripts/generator/。包内只用单点相对导入。
"""
