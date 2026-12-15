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

package util_test

import (
	"context"
	"net/http"
	"net/http/httptest"
	"time"

	"github.com/gin-gonic/gin"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"

	"mcp_proxy/pkg/constant"
	"mcp_proxy/pkg/util"
)

var _ = Describe("Context", func() {
	BeforeEach(func() {
		gin.SetMode(gin.TestMode)
	})

	Describe("BkUsername", func() {
		It("should set and get username", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetBkUsername(c, "test-user")

			username, exists := c.Get(string(constant.BkUsername))
			Expect(exists).To(BeTrue())
			Expect(username).To(Equal("test-user"))

			usernameFromCtx := c.Request.Context().Value(constant.BkUsername)
			Expect(usernameFromCtx).To(Equal("test-user"))
		})
	})

	Describe("BkAppCode", func() {
		It("should set and get app code", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetBkAppCode(c, "test-app")

			appCode := util.GetBkAppCode(c)
			Expect(appCode).To(Equal("test-app"))

			appCodeFromCtx := c.Request.Context().Value(constant.BkAppCode)
			Expect(appCodeFromCtx).To(Equal("test-app"))
		})

		It("should return empty when not set", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			appCode := util.GetBkAppCode(c)
			Expect(appCode).To(BeEmpty())
		})
	})

	Describe("InnerJWTToken", func() {
		It("should set and get inner JWT token", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetInnerJWTToken(c, "test-jwt-token")

			token, exists := c.Get(string(constant.BkGatewayInnerJWT))
			Expect(exists).To(BeTrue())
			Expect(token).To(Equal("test-jwt-token"))

			tokenFromCtx := util.GetInnerJWTTokenFromContext(c.Request.Context())
			Expect(tokenFromCtx).To(Equal("test-jwt-token"))
		})

		It("should return empty when not set", func() {
			ctx := context.Background()
			token := util.GetInnerJWTTokenFromContext(ctx)
			Expect(token).To(BeEmpty())
		})
	})

	Describe("MCPServerID", func() {
		It("should set and get MCP server ID", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetMCPServerID(c, 123)

			serverID := util.GetMCPServerID(c)
			Expect(serverID).To(Equal(123))

			serverIDFromCtx := c.Request.Context().Value(constant.MCPServerID)
			Expect(serverIDFromCtx).To(Equal(123))
		})

		It("should return 0 when not set", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			serverID := util.GetMCPServerID(c)
			Expect(serverID).To(Equal(0))
		})
	})

	Describe("MCPServerName", func() {
		It("should set and get MCP server name", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetMCPServerName(c, "test-server")

			serverName := util.GetMCPServerName(c)
			Expect(serverName).To(Equal("test-server"))

			serverNameFromCtx := c.Request.Context().Value(constant.MCPServerName)
			Expect(serverNameFromCtx).To(Equal("test-server"))
		})

		It("should return empty when not set", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			serverName := util.GetMCPServerName(c)
			Expect(serverName).To(BeEmpty())
		})
	})

	Describe("GatewayID", func() {
		It("should set and get gateway ID", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetGatewayID(c, 456)

			gatewayID := util.GetGatewayID(c)
			Expect(gatewayID).To(Equal(456))

			gatewayIDFromCtx := c.Request.Context().Value(constant.GatewayID)
			Expect(gatewayIDFromCtx).To(Equal(456))
		})

		It("should return 0 when not set", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			gatewayID := util.GetGatewayID(c)
			Expect(gatewayID).To(Equal(0))
		})
	})

	Describe("BkApiTimeout", func() {
		DescribeTable("bounds explicit timeout values before duration conversion",
			func(value int, expected time.Duration) {
				ctx := context.WithValue(context.Background(), constant.BkApiTimeout, value)
				Expect(util.GetBkApiTimeout(ctx)).To(Equal(expected))
			},
			Entry("negative", -1, time.Second),
			Entry("minimum", 1, time.Second),
			Entry("maximum", 300, 5*time.Minute),
			Entry("above maximum", 301, 5*time.Minute),
			Entry("large integer", int(^uint(0)>>1), 5*time.Minute),
		)

		It("should set and get timeout", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetBkApiTimeout(c, 30)

			timeout := util.GetBkApiTimeout(c.Request.Context())
			Expect(timeout).To(Equal(30 * time.Second))
		})

		It("should return default timeout when not set", func() {
			ctx := context.Background()
			timeout := util.GetBkApiTimeout(ctx)
			Expect(timeout).To(Equal(5 * time.Minute))
		})

		It("should return default timeout when zero", func() {
			ctx := context.WithValue(context.Background(), constant.BkApiTimeout, 0)
			timeout := util.GetBkApiTimeout(ctx)
			Expect(timeout).To(Equal(5 * time.Minute))
		})
	})

	Describe("TraceID", func() {
		It("should set and get trace ID from gin context and request context", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetTraceID(c, "11223344556677889900aabbccddeeff")

			traceID, exists := c.Get(string(constant.TraceID))
			Expect(exists).To(BeTrue())
			Expect(traceID).To(Equal("11223344556677889900aabbccddeeff"))

			traceIDFromCtx := c.Request.Context().Value(constant.TraceID)
			Expect(traceIDFromCtx).To(Equal("11223344556677889900aabbccddeeff"))
		})
	})

	Describe("ClientIP", func() {
		It("should set and get client IP from gin context and request context", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetClientIP(c)

			ip, exists := c.Get(string(constant.ClientIP))
			Expect(exists).To(BeTrue())
			Expect(ip).NotTo(BeEmpty())

			ipFromCtx := util.GetClientIPFromContext(c.Request.Context())
			Expect(ipFromCtx).To(Equal(ip))
		})

		It("should return empty when not set", func() {
			ctx := context.Background()
			ip := util.GetClientIPFromContext(ctx)
			Expect(ip).To(BeEmpty())
		})
	})

	Describe("ClientID", func() {
		It("should set and get client ID from gin context and request context", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetClientID(c, "my-mcp-client")

			clientID, exists := c.Get(string(constant.ClientID))
			Expect(exists).To(BeTrue())
			Expect(clientID).To(Equal("my-mcp-client"))

			clientIDFromCtx := util.GetClientIDFromContext(c.Request.Context())
			Expect(clientIDFromCtx).To(Equal("my-mcp-client"))
		})

		It("should return empty when not set", func() {
			ctx := context.Background()
			clientID := util.GetClientIDFromContext(ctx)
			Expect(clientID).To(BeEmpty())
		})

		It("should overwrite previous value", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetClientID(c, "old-client")
			util.SetClientID(c, "new-client")

			clientIDFromCtx := util.GetClientIDFromContext(c.Request.Context())
			Expect(clientIDFromCtx).To(Equal("new-client"))
		})
	})

	Describe("GatewayName", func() {
		It("should set and get gateway name", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetGatewayName(c, "test-gateway")

			name := util.GetGatewayName(c)
			Expect(name).To(Equal("test-gateway"))

			nameFromCtx := util.GetGatewayNameFromContext(c.Request.Context())
			Expect(nameFromCtx).To(Equal("test-gateway"))
		})

		It("should return empty when not set", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			name := util.GetGatewayName(c)
			Expect(name).To(BeEmpty())

			nameFromCtx := util.GetGatewayNameFromContext(context.Background())
			Expect(nameFromCtx).To(BeEmpty())
		})
	})

	Describe("BkApiAllowedHeaders", func() {
		It("forwards built-in IP headers without an explicit allowlist and deduplicates names", func() {
			c, _ := gin.CreateTestContext(httptest.NewRecorder())
			c.Request = httptest.NewRequest(http.MethodGet, "/", nil)
			c.Request.Header.Set("X-Real-IP", "192.0.2.1")
			c.Request.Header.Set("X-Forwarded-For", "192.0.2.1, 192.0.2.2")
			c.Request.Header.Set("X-Client-IP", "192.0.2.1")
			c.Request.Header.Set("X-Custom", "custom")
			for _, allowlist := range []string{"", "x-real-ip,X-REAL-IP,X-Custom"} {
				util.SetBkApiAllowedHeaders(c, allowlist)
				headers := util.GetBkApiAllowedHeaders(c.Request.Context())
				Expect(headers).To(HaveKeyWithValue("X-Real-Ip", "192.0.2.1"))
				Expect(headers).To(HaveKeyWithValue("X-Forwarded-For", "192.0.2.1, 192.0.2.2"))
				Expect(headers).To(HaveKeyWithValue("X-Client-Ip", "192.0.2.1"))
				Expect(headers).NotTo(HaveKey("x-real-ip"))
				Expect(headers).NotTo(HaveKey("X-REAL-IP"))
				if allowlist != "" {
					Expect(headers).To(HaveKeyWithValue("X-Custom", "custom"))
				}
			}
		})

		It("omits absent built-in IP headers", func() {
			c, _ := gin.CreateTestContext(httptest.NewRecorder())
			c.Request = httptest.NewRequest(http.MethodGet, "/", nil)
			util.SetBkApiAllowedHeaders(c, "")
			headers := util.GetBkApiAllowedHeaders(c.Request.Context())
			Expect(headers).To(HaveLen(2))
		})

		It("preserves explicitly allowed empty IP headers", func() {
			c, _ := gin.CreateTestContext(httptest.NewRecorder())
			c.Request = httptest.NewRequest(http.MethodGet, "/", nil)
			util.SetBkApiAllowedHeaders(c, "x-real-ip,X-Forwarded-For,X-Client-IP")
			headers := util.GetBkApiAllowedHeaders(c.Request.Context())
			Expect(headers).To(HaveKeyWithValue("X-Real-Ip", ""))
			Expect(headers).To(HaveKeyWithValue("X-Forwarded-For", ""))
			Expect(headers).To(HaveKeyWithValue("X-Client-Ip", ""))
		})

		It("should set and get allowed headers", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			c.Request.Header.Set("X-Custom-Header", "custom-value")
			c.Request.Header.Set("X-Another-Header", "another-value")

			util.SetMCPServerID(c, 1)
			util.SetMCPServerName(c, "test-server")

			util.SetBkApiAllowedHeaders(c, "X-Custom-Header,X-Another-Header")

			headers := util.GetBkApiAllowedHeaders(c.Request.Context())
			Expect(headers).NotTo(BeNil())
			Expect(headers["X-Custom-Header"]).To(Equal("custom-value"))
			Expect(headers["X-Another-Header"]).To(Equal("another-value"))
			Expect(headers[constant.BkApiMCPServerIDKey]).To(Equal("1"))
			Expect(headers[constant.BkApiMCPServerNameKey]).To(Equal("test-server"))
		})

		It("should handle empty string", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetMCPServerID(c, 1)
			util.SetMCPServerName(c, "test-server")

			util.SetBkApiAllowedHeaders(c, "")

			headers := util.GetBkApiAllowedHeaders(c.Request.Context())
			Expect(headers).NotTo(BeNil())
			Expect(headers[constant.BkApiMCPServerIDKey]).To(Equal("1"))
			Expect(headers[constant.BkApiMCPServerNameKey]).To(Equal("test-server"))
		})

		It("should return empty map when not set", func() {
			ctx := context.Background()
			headers := util.GetBkApiAllowedHeaders(ctx)
			Expect(headers).NotTo(BeNil())
			Expect(headers).To(BeEmpty())
		})

		It("should handle headers with spaces", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			c.Request.Header.Set("X-Header-1", "value1")
			c.Request.Header.Set("X-Header-2", "value2")

			util.SetMCPServerID(c, 1)
			util.SetMCPServerName(c, "test-server")

			util.SetBkApiAllowedHeaders(c, " X-Header-1 , X-Header-2 ")

			headers := util.GetBkApiAllowedHeaders(c.Request.Context())
			Expect(headers).NotTo(BeNil())
			Expect(headers["X-Header-1"]).To(Equal("value1"))
			Expect(headers["X-Header-2"]).To(Equal("value2"))
		})
	})

	Describe("BkApiItsmFlexData", func() {
		It("should set and get ItsmFlex data", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			data := &util.ItsmFlexData{
				AgentCode:      "ai-test-appcode",
				AgentName:      "AgentName",
				CallerExecutor: "judge-caller",
				Executor:       "judge-executor",
			}
			util.SetBkApiItsmFlexData(c, data)

			retrieved := util.GetBkApiItsmFlexData(c.Request.Context())
			Expect(retrieved).NotTo(BeNil())
			Expect(retrieved.AgentCode).To(Equal("ai-test-appcode"))
			Expect(retrieved.AgentName).To(Equal("AgentName"))
			Expect(retrieved.CallerExecutor).To(Equal("judge-caller"))
			Expect(retrieved.Executor).To(Equal("judge-executor"))
		})

		It("should return nil when not set", func() {
			ctx := context.Background()
			data := util.GetBkApiItsmFlexData(ctx)
			Expect(data).To(BeNil())
		})

		It("should return nil when set to nil", func() {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/test", nil)

			util.SetBkApiItsmFlexData(c, nil)

			retrieved := util.GetBkApiItsmFlexData(c.Request.Context())
			Expect(retrieved).To(BeNil())
		})
	})
})
