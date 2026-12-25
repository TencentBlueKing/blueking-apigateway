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

var _ = DescribeTable("logs the transport, protocol version, and empty session ID",
	func(
		protocolType, route, endpoint string,
		handler func(*proxy.MCPProxy) gin.HandlerFunc,
		enable20260728 bool,
		requested, handshakeMethod, negotiated, listVersion string,
	) {
		mcpProxy := proxy.NewMCPProxy("", "", enable20260728)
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
			&sdkmcp.ClientSessionOptions{ProtocolVersion: requested},
		)
		Expect(err).NotTo(HaveOccurred())
		DeferCleanup(session.Close)
		Expect(session.InitializeResult().ProtocolVersion).To(Equal(negotiated))

		connectionLogs := logs.FilterField(zap.String("request_id", endpoint)).
			FilterField(zap.String("mcp_method", handshakeMethod)).All()
		Expect(connectionLogs).To(HaveLen(1))
		Expect(connectionLogs[0].ContextMap()).To(HaveKeyWithValue("session_id", ""))
		Expect(connectionLogs[0].ContextMap()).To(HaveKeyWithValue("protocol_type", protocolType))
		Expect(connectionLogs[0].ContextMap()).To(HaveKeyWithValue("protocol_version", negotiated))
		Expect(connectionLogs[0].ContextMap()).To(HaveKeyWithValue("client_id", "log-test-client"))

		_, err = session.ListTools(testCtx, nil)
		Expect(err).NotTo(HaveOccurred())
		listLogs := logs.FilterField(zap.String("request_id", endpoint)).
			FilterField(zap.String("mcp_method", "tools/list")).All()
		Expect(listLogs).To(HaveLen(1))
		Expect(listLogs[0].ContextMap()).To(HaveKeyWithValue("protocol_version", listVersion))
	},
	Entry("user SSE", constant.MCPServerProtocolTypeSSE, "/:name/sse",
		"/protocol-log-server/sse", (*proxy.MCPProxy).SseHandler,
		false, "2025-11-25", "initialize", "2025-11-25", "2025-11-25"),
	Entry("application SSE", constant.MCPServerProtocolTypeSSE, "/:name/application/sse",
		"/protocol-log-server/application/sse", (*proxy.MCPProxy).SseHandlerApplication,
		true, "2025-11-25", "initialize", "2025-11-25", "2025-11-25"),
	Entry("SSE fallback", constant.MCPServerProtocolTypeSSE, "/:name/sse",
		"/protocol-log-server/sse", (*proxy.MCPProxy).SseHandler,
		false, "2024-01-01", "initialize", "2025-11-25", ""),
	Entry("user Streamable HTTP", constant.MCPServerProtocolTypeStreamableHTTP, "/:name/mcp",
		"/protocol-log-server/mcp", (*proxy.MCPProxy).StreamableHTTPHandler,
		false, "2025-11-25", "initialize", "2025-11-25", "2025-11-25"),
	Entry("application Streamable HTTP", constant.MCPServerProtocolTypeStreamableHTTP, "/:name/application/mcp",
		"/protocol-log-server/application/mcp", (*proxy.MCPProxy).StreamableHTTPHandler,
		false, "2025-11-25", "initialize", "2025-11-25", "2025-11-25"),
	Entry("user Streamable HTTP discovery", constant.MCPServerProtocolTypeStreamableHTTP, "/:name/mcp",
		"/protocol-log-server/mcp", (*proxy.MCPProxy).StreamableHTTPHandler,
		true, "2026-07-28", "server/discover", "2026-07-28", "2026-07-28"),
	Entry("application Streamable HTTP discovery", constant.MCPServerProtocolTypeStreamableHTTP, "/:name/application/mcp",
		"/protocol-log-server/application/mcp", (*proxy.MCPProxy).StreamableHTTPHandler,
		true, "2026-07-28", "server/discover", "2026-07-28", "2026-07-28"),
)
