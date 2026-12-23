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

package mcp

import (
	"context"
	"net/http/httptest"
	"time"

	"github.com/gin-gonic/gin"
	sdkmcp "github.com/modelcontextprotocol/go-sdk/mcp"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
	"go.uber.org/zap"
	"go.uber.org/zap/zaptest/observer"

	"mcp_proxy/pkg/constant"
	"mcp_proxy/pkg/infra/proxy"
	"mcp_proxy/pkg/util"
)

var _ = DescribeTable("logs the route transport and empty session ID",
	func(protocolType, route, endpoint string, handler func(*proxy.MCPProxy) gin.HandlerFunc) {
		mcpProxy := proxy.NewMCPProxy("", "")
		Expect(mcpProxy.AddMCPServerFromConfigs([]*proxy.MCPServerConfig{{
			Name: "protocol-log-server", ProtocolType: protocolType,
		}})).To(Succeed())
		server := mcpProxy.GetMCPServer("protocol-log-server")
		core, logs := observer.New(zap.InfoLevel)
		server.GetServer().AddReceivingMiddleware(loggingMiddleware("protocol-log-server", zap.New(core)))

		router := gin.New()
		router.Use(func(c *gin.Context) { util.SetRequestID(c, endpoint) })
		router.GET(route, handler(mcpProxy))
		router.POST(route, handler(mcpProxy))
		httpServer := httptest.NewServer(router)
		DeferCleanup(httpServer.Close)
		testCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		DeferCleanup(cancel)

		url := httpServer.URL + endpoint
		var transport sdkmcp.Transport = &sdkmcp.SSEClientTransport{Endpoint: url}
		if protocolType == constant.MCPServerProtocolTypeStreamableHTTP {
			transport = &sdkmcp.StreamableClientTransport{Endpoint: url, DisableStandaloneSSE: true}
		}
		client := sdkmcp.NewClient(&sdkmcp.Implementation{Name: "log-test-client", Version: "1"}, nil)
		session, err := client.Connect(
			testCtx,
			transport,
			&sdkmcp.ClientSessionOptions{ProtocolVersion: "2025-11-25"},
		)
		Expect(err).NotTo(HaveOccurred())
		DeferCleanup(session.Close)

		initializeLogs := logs.FilterField(zap.String("request_id", endpoint)).
			FilterField(zap.String("mcp_method", "initialize")).All()
		Expect(initializeLogs).To(HaveLen(1))
		Expect(initializeLogs[0].ContextMap()).To(HaveKeyWithValue("session_id", ""))
		Expect(initializeLogs[0].ContextMap()).To(HaveKeyWithValue("protocol_type", protocolType))
	},
	Entry("user SSE", constant.MCPServerProtocolTypeSSE, "/:name/sse",
		"/protocol-log-server/sse", (*proxy.MCPProxy).SseHandler),
	Entry("application SSE", constant.MCPServerProtocolTypeSSE, "/:name/application/sse",
		"/protocol-log-server/application/sse", (*proxy.MCPProxy).SseHandlerApplication),
	Entry("user Streamable HTTP", constant.MCPServerProtocolTypeStreamableHTTP, "/:name/mcp",
		"/protocol-log-server/mcp", (*proxy.MCPProxy).StreamableHTTPHandler),
	Entry("application Streamable HTTP", constant.MCPServerProtocolTypeStreamableHTTP, "/:name/application/mcp",
		"/protocol-log-server/application/mcp", (*proxy.MCPProxy).StreamableHTTPHandler),
)
