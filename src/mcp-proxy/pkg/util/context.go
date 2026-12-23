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

// Package util ...
package util

import (
	"context"
	"net/http"
	"strings"
	"time"

	"github.com/gin-gonic/gin"

	"mcp_proxy/pkg/constant"
)

// SetBkUsername ...
func SetBkUsername(c *gin.Context, userName string) {
	c.Set(string(constant.BkUsername), userName)
	if c.Request != nil {
		c.Request = c.Request.WithContext(context.WithValue(c.Request.Context(), constant.BkUsername, userName))
	}
}

// SetBkAppCode ...
func SetBkAppCode(c *gin.Context, appCode string) {
	c.Set(string(constant.BkAppCode), appCode)
	if c.Request != nil {
		c.Request = c.Request.WithContext(context.WithValue(c.Request.Context(), constant.BkAppCode, appCode))
	}
}

// GetBkAppCode ...
func GetBkAppCode(c *gin.Context) string {
	appCode, ok := c.Get(string(constant.BkAppCode))
	if !ok {
		return ""
	}
	s, ok := appCode.(string)
	if !ok {
		return ""
	}
	return s
}

// GetAppCode is an alias for GetBkAppCode
func GetAppCode(c *gin.Context) string {
	return GetBkAppCode(c)
}

// GetBkUsername gets username from gin context.
func GetBkUsername(c *gin.Context) string {
	return c.GetString(string(constant.BkUsername))
}

// GetTraceID gets trace ID from gin context.
func GetTraceID(c *gin.Context) string {
	return c.GetString(string(constant.TraceID))
}

// GetAppCodeFromContext gets app code from context
func GetAppCodeFromContext(ctx context.Context) string {
	if appCode, ok := ctx.Value(constant.BkAppCode).(string); ok {
		return appCode
	}
	return ""
}

// GetUsernameFromContext gets username from context
func GetUsernameFromContext(ctx context.Context) string {
	if username, ok := ctx.Value(constant.BkUsername).(string); ok {
		return username
	}
	return ""
}

// SetInnerJWTToken ...
func SetInnerJWTToken(c *gin.Context, jwtToken string) {
	c.Set(string(constant.BkGatewayInnerJWT), jwtToken)
	if c.Request != nil {
		c.Request = c.Request.WithContext(
			context.WithValue(c.Request.Context(), constant.BkGatewayInnerJWT, jwtToken),
		)
	}
}

// SetMCPServerID ...
func SetMCPServerID(c *gin.Context, mcpServerID int) {
	c.Set(string(constant.MCPServerID), mcpServerID)
	if c.Request != nil {
		c.Request = c.Request.WithContext(
			context.WithValue(c.Request.Context(), constant.MCPServerID, mcpServerID),
		)
	}
}

// SetMCPServerName ...
func SetMCPServerName(c *gin.Context, mcpServerName string) {
	c.Set(string(constant.MCPServerName), mcpServerName)
	if c.Request != nil {
		c.Request = c.Request.WithContext(
			context.WithValue(c.Request.Context(), constant.MCPServerName, mcpServerName),
		)
	}
}

// GetMCPServerName ...
func GetMCPServerName(c *gin.Context) string {
	mcpServerName, ok := c.Get(string(constant.MCPServerName))
	if !ok {
		return ""
	}
	s, ok := mcpServerName.(string)
	if !ok {
		return ""
	}
	return s
}

// GetMCPServerID ...
func GetMCPServerID(c *gin.Context) int {
	mcpServerID, ok := c.Get(string(constant.MCPServerID))
	if !ok {
		return 0
	}
	id, ok := mcpServerID.(int)
	if !ok {
		return 0
	}
	return id
}

// GetMCPServerIDFromContext gets MCP server ID from context
func GetMCPServerIDFromContext(ctx context.Context) int {
	if mcpServerID, ok := ctx.Value(constant.MCPServerID).(int); ok {
		return mcpServerID
	}
	return 0
}

// GetMCPProtocolTypeFromContext gets the transport set by the proxy handler.
func GetMCPProtocolTypeFromContext(ctx context.Context) string {
	protocolType, _ := ctx.Value(constant.MCPProtocolType).(string)
	return protocolType
}

// SetGatewayID ...
func SetGatewayID(c *gin.Context, gatewayID int) {
	c.Set(string(constant.GatewayID), gatewayID)
	if c.Request != nil {
		c.Request = c.Request.WithContext(context.WithValue(c.Request.Context(), constant.GatewayID, gatewayID))
	}
}

// GetGatewayID ...
func GetGatewayID(c *gin.Context) int {
	mcpServerID, ok := c.Get(string(constant.GatewayID))
	if !ok {
		return 0
	}
	id, ok := mcpServerID.(int)
	if !ok {
		return 0
	}
	return id
}

// SetGatewayName sets the gateway name to both gin context and request context.
func SetGatewayName(c *gin.Context, gatewayName string) {
	c.Set(string(constant.GatewayName), gatewayName)
	if c.Request != nil {
		c.Request = c.Request.WithContext(
			context.WithValue(c.Request.Context(), constant.GatewayName, gatewayName),
		)
	}
}

// GetGatewayName retrieves the gateway name from gin context.
func GetGatewayName(c *gin.Context) string {
	gatewayName, ok := c.Get(string(constant.GatewayName))
	if !ok {
		return ""
	}
	s, ok := gatewayName.(string)
	if !ok {
		return ""
	}
	return s
}

// GetGatewayNameFromContext retrieves the gateway name from context.
func GetGatewayNameFromContext(ctx context.Context) string {
	if gatewayName, ok := ctx.Value(constant.GatewayName).(string); ok {
		return gatewayName
	}
	return ""
}

// GetMCPServerNameFromContext gets MCP server name from context
func GetMCPServerNameFromContext(ctx context.Context) string {
	if mcpServerName, ok := ctx.Value(constant.MCPServerName).(string); ok {
		return mcpServerName
	}
	return ""
}

// GetGatewayIDFromContext ...
func GetGatewayIDFromContext(ctx context.Context) int {
	gatewayID, ok := ctx.Value(constant.GatewayID).(int)
	if !ok {
		return 0
	}
	return gatewayID
}

// GetInnerJWTTokenFromContext ...
func GetInnerJWTTokenFromContext(ctx context.Context) string {
	jwtToken := ctx.Value(constant.BkGatewayInnerJWT)
	if innerJwt, ok := jwtToken.(string); ok {
		return innerJwt
	}
	return ""
}

// SetBkApiTimeout ...
func SetBkApiTimeout(c *gin.Context, timeout int) {
	c.Request = c.Request.WithContext(context.WithValue(c.Request.Context(), constant.BkApiTimeout, timeout))
}

// SetTraceID stores the trace ID into both gin context and request context.
func SetTraceID(c *gin.Context, traceID string) {
	c.Set(string(constant.TraceID), traceID)
	if c.Request != nil {
		c.Request = c.Request.WithContext(context.WithValue(c.Request.Context(), constant.TraceID, traceID))
	}
}

// SetClientIP stores the client IP into both gin context and request context.
func SetClientIP(c *gin.Context) {
	clientIP := c.ClientIP()
	c.Set(string(constant.ClientIP), clientIP)
	if c.Request != nil {
		c.Request = c.Request.WithContext(context.WithValue(c.Request.Context(), constant.ClientIP, clientIP))
	}
}

// GetClientIPFromContext gets client IP from context.
func GetClientIPFromContext(ctx context.Context) string {
	if clientIP, ok := ctx.Value(constant.ClientIP).(string); ok {
		return clientIP
	}
	return ""
}

// GetClientID gets the client ID from gin context.
func GetClientID(c *gin.Context) string {
	return c.GetString(string(constant.ClientID))
}

// SetClientID stores the client ID into both gin context and request context.
func SetClientID(c *gin.Context, clientID string) {
	c.Set(string(constant.ClientID), clientID)
	if c.Request != nil {
		c.Request = c.Request.WithContext(context.WithValue(c.Request.Context(), constant.ClientID, clientID))
	}
}

// GetClientIDFromContext gets client ID from context.
func GetClientIDFromContext(ctx context.Context) string {
	if clientID, ok := ctx.Value(constant.ClientID).(string); ok {
		return clientID
	}
	return ""
}

// GetBkApiTimeout returns the timeout duration for the BK API call
func GetBkApiTimeout(ctx context.Context) time.Duration {
	// Get the timeout value from the context
	timeout, ok := ctx.Value(constant.BkApiTimeout).(int)
	if !ok || timeout == 0 {
		// default timeout is 5 minute
		return 5 * time.Minute
	}
	return time.Duration(min(max(timeout, 1), 300)) * time.Second
}

// SetBkApiAllowedHeaders ... 设置允许的请求头
func SetBkApiAllowedHeaders(c *gin.Context, allowedHeaders string) {
	allowedHeadersMap := make(map[string]string)
	for header := range strings.SplitSeq(allowedHeaders, ",") {
		header = http.CanonicalHeaderKey(strings.TrimSpace(header))
		if header == "" || strings.HasPrefix(header, "X-Bkapi-") {
			continue
		}
		allowedHeadersMap[header] = c.Request.Header.Get(header)
	}
	// Forward ingress IP headers by default, preserving the original values and XFF chain.
	for _, header := range []string{"X-Real-Ip", "X-Forwarded-For", "X-Client-Ip"} {
		if value := c.GetHeader(header); value != "" {
			allowedHeadersMap[header] = value
		}
	}
	c.Request = c.Request.WithContext(context.WithValue(c.Request.Context(), constant.BkApiAllowedHeaders,
		allowedHeadersMap))
}

// GetBkApiAllowedHeaders ... 获取允许的请求头
func GetBkApiAllowedHeaders(ctx context.Context) map[string]string {
	// Get the timeout value from the context
	allowedHeaders, ok := ctx.Value(constant.BkApiAllowedHeaders).(map[string]string)
	if !ok {
		return map[string]string{}
	}
	return allowedHeaders
}

// ItsmFlexData holds fields extracted from X-Bkapi-ItsmFlex header.
type ItsmFlexData struct {
	AgentCode        string `json:"agent.info.code"`
	AgentName        string `json:"agent.info.name"`
	ServiceCatalogue string `json:"agent.info.service_catalogue"`
	CallerBizEnv     string `json:"agent.session.caller_bk_biz_env"`
	CallerBizID      string `json:"agent.session.caller_bk_biz_id"`
	CallerExecutor   string `json:"agent.session.caller_executor"`
	Executor         string `json:"agent.session.executor"`
}

// SetBkApiItsmFlexData stores the parsed ItsmFlex data into context.
func SetBkApiItsmFlexData(c *gin.Context, data *ItsmFlexData) {
	if c.Request != nil {
		c.Request = c.Request.WithContext(
			context.WithValue(c.Request.Context(), constant.BkApiItsmFlexData, data),
		)
	}
}

// GetBkApiItsmFlexData retrieves the parsed ItsmFlex data from context.
func GetBkApiItsmFlexData(ctx context.Context) *ItsmFlexData {
	if data, ok := ctx.Value(constant.BkApiItsmFlexData).(*ItsmFlexData); ok {
		return data
	}
	return nil
}

// JWTClaimsForLazySigning 用于延迟签发 JWT 的 claims 信息
type JWTClaimsForLazySigning struct {
	AppCode      string
	AppVerified  bool
	Username     string
	UserVerified bool
	Issuer       string
	Audience     []string
}

// SetJWTClaimsForLazySigning 保存 JWT claims 和私钥到 context，用于延迟签发
func SetJWTClaimsForLazySigning(c *gin.Context, claims *JWTClaimsForLazySigning, privateKey []byte) {
	c.Set(string(constant.BkGatewayJWTClaims), claims)
	c.Set(string(constant.BkGatewayPrivateKey), privateKey)
	if c.Request != nil {
		ctx := c.Request.Context()
		ctx = context.WithValue(ctx, constant.BkGatewayJWTClaims, claims)
		ctx = context.WithValue(ctx, constant.BkGatewayPrivateKey, privateKey)
		c.Request = c.Request.WithContext(ctx)
	}
}

// GetJWTClaimsFromContext 从 context 获取 JWT claims
func GetJWTClaimsFromContext(ctx context.Context) *JWTClaimsForLazySigning {
	if claims, ok := ctx.Value(constant.BkGatewayJWTClaims).(*JWTClaimsForLazySigning); ok {
		return claims
	}
	return nil
}

// GetPrivateKeyFromContext 从 context 获取私钥
func GetPrivateKeyFromContext(ctx context.Context) []byte {
	if key, ok := ctx.Value(constant.BkGatewayPrivateKey).([]byte); ok {
		return key
	}
	return nil
}
