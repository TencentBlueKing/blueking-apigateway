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

// Package constant ...
package constant

// BkGatewayJWTHeaderKey ...
const (
	BkGatewayJWTHeaderKey = "X-Bkapi-Jwt"
	BkGatewayRequestIDKey = "X-Bkapi-Request-ID"
	OfficialGatewayName   = "bk-apigateway"
	// RequestIDHeaderKey is a key to set the request id in header
	RequestIDHeaderKey = "X-Request-Id"

	BkApiAuthorizationHeaderKey = "X-Bkapi-Authorization"

	// BkApiTimeoutHeaderKey is a key to set the timeout in header
	BkApiTimeoutHeaderKey = "X-Bkapi-Timeout"

	// BkApiAllowedHeadersKey is a key to set the allowed headers in header
	BkApiAllowedHeadersKey = "X-Bkapi-Allowed-Headers"

	// BkApiItsmFlexKey is a key to set the itsm flex info in header
	BkApiItsmFlexKey = "X-Bkapi-ItsmFlex"

	// BkApiMCPServerIDKey is a key to set the mcp server id in header
	BkApiMCPServerIDKey = "X-Bkapi-Mcp-Server-Id"
	// BkApiMCPServerNameKey is a key to set the mcp server name in header
	BkApiMCPServerNameKey = "X-Bkapi-Mcp-Server-Name"
)

// CtxKey ...
type CtxKey string

// BkAppCode ...
const (
	BkAppCode           CtxKey = "bk_app_code"
	BkUsername          CtxKey = "bk_username"
	BkGatewayInnerJWT   CtxKey = "bk_api_inner_jwt"
	BkGatewayJWTClaims  CtxKey = "bk_gateway_jwt_claims"  // 存储原始 JWT claims，用于延迟签发 inner JWT
	BkGatewayPrivateKey CtxKey = "bk_gateway_private_key" // 存储私钥，用于延迟签发 inner JWT
	MCPServerID         CtxKey = "mcp_server_id"
	MCPServerName       CtxKey = "mcp_server_name"
	MCPProtocolType     CtxKey = "protocol_type"
	GatewayID           CtxKey = "gateway_id"
	GatewayName         CtxKey = "gateway_name"
	RequestID           CtxKey = "request_id"
	XRequestID          CtxKey = "x_request_id"
	TraceID             CtxKey = "trace_id"
	BkApiTimeout        CtxKey = "bk_api_timeout"
	BkApiAllowedHeaders CtxKey = "bk_api_allowed_headers"
	BkApiItsmFlexData   CtxKey = "bk_api_itsm_flex_data"
	ClientIP            CtxKey = "client_ip"
	ClientID            CtxKey = "client_id"
)

// BkVirtualAppCodeFormat ...
const BkVirtualAppCodeFormat = "v_mcp_%d_%s" // 格式 v_mcp_%d_%s 【mcp 代表虚拟app_code 的类型】

// MCPServerProtocolType 协议类型常量
const (
	MCPServerProtocolTypeSSE            = "sse"
	MCPServerProtocolTypeStreamableHTTP = "streamable_http"
)
