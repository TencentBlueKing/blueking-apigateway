/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
 * Licensed under the MIT License (the "License"); you may not use this file except
 * in compliance with the License. You may obtain a copy of the License at
 *
 *     http://opensource.org/licenses/MIT
 *
 * Unless required by applicable law or agreed to in writing, software distributed under
 * the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
 * either express or implied. See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * We undertake not to change the open source license (MIT license) applicable
 * to the current version of the project delivered to anyone in the future.
 */

package util

import (
	"slices"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"mcp_proxy/pkg/constant"
)

var knownMCPProtocolVersions = mcp.SupportedProtocolVersions()

// MCPProtocolVersion returns the SDK's protocol version for an incoming request,
// or an empty string when the SDK cannot confirm the version.
func MCPProtocolVersion(params *mcp.InitializeParams, protocolType string) string {
	if params == nil {
		return ""
	}
	version := params.ProtocolVersion
	if protocolType == constant.MCPServerProtocolTypeSSE {
		// On legacy SSE the SDK retains the version requested at initialize.
		// After a fallback that value does not identify the negotiated version.
		transport := &mcp.SSEServerTransport{}
		if !transport.SupportsProtocolVersion(version) || !slices.Contains(knownMCPProtocolVersions, version) {
			return ""
		}
	}
	return version
}
