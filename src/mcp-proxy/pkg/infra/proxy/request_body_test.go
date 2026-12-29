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

package proxy

import (
	"bufio"
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"time"

	"github.com/gin-gonic/gin"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"

	"mcp_proxy/pkg/constant"
)

var _ = Describe("MCP request body limits", func() {
	DescribeTable("applies the 40 MiB limit to both protocols and route variants",
		func(protocol, path string) {
			gin.SetMode(gin.TestMode)
			proxy := NewMCPProxy("", "", false)
			Expect(proxy.AddMCPServerFromConfigs([]*MCPServerConfig{{
				Name: "test-server", ProtocolType: protocol,
			}})).To(Succeed())
			router := gin.New()
			router.GET("/:name/sse", proxy.SseHandler())
			router.POST("/:name/sse", proxy.SseHandler())
			router.GET("/:name/application/sse", proxy.SseHandlerApplication())
			router.POST("/:name/application/sse", proxy.SseHandlerApplication())
			router.POST("/:name/mcp", proxy.StreamableHTTPHandler())
			router.POST("/:name/application/mcp", proxy.StreamableHTTPHandler())

			if protocol == constant.MCPServerProtocolTypeSSE {
				server := httptest.NewServer(router)
				DeferCleanup(server.Close)
				ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
				DeferCleanup(cancel)
				req, err := http.NewRequestWithContext(ctx, http.MethodGet, server.URL+path, nil)
				Expect(err).NotTo(HaveOccurred())
				stream, err := server.Client().Do(req)
				Expect(err).NotTo(HaveOccurred())
				DeferCleanup(stream.Body.Close)
				reader := bufio.NewReader(stream.Body)
				event, err := reader.ReadString('\n')
				Expect(err).NotTo(HaveOccurred())
				Expect(strings.TrimSpace(event)).To(Equal("event: endpoint"))
				data, err := reader.ReadString('\n')
				Expect(err).NotTo(HaveOccurred())
				path = strings.TrimSpace(strings.TrimPrefix(data, "data: "))
			}

			ping := `{"jsonrpc":"2.0","id":1,"method":"ping"}`
			acceptedStatus := http.StatusOK
			if protocol == constant.MCPServerProtocolTypeSSE {
				acceptedStatus = http.StatusAccepted
			}
			post := func(size, contentLength int64) (int, int64) {
				reader := &sizedBodyReader{remaining: size - int64(len(ping))}
				req := httptest.NewRequest(http.MethodPost, path,
					io.MultiReader(strings.NewReader(ping), reader))
				req.ContentLength = contentLength
				req.Header.Set("Content-Type", "application/json")
				req.Header.Set("Accept", "application/json, text/event-stream")
				w := httptest.NewRecorder()
				router.ServeHTTP(w, req)
				return w.Code, reader.remaining
			}

			const limit int64 = 40 << 20
			for _, length := range []int64{limit, -1} {
				status, remaining := post(limit, length)
				Expect(status).To(Equal(acceptedStatus))
				Expect(remaining).To(BeZero())
			}
			status, remaining := post(limit+1, limit+1)
			Expect(status).To(Equal(http.StatusRequestEntityTooLarge))
			Expect(remaining).To(Equal(limit + 1 - int64(len(ping))))
			for _, length := range []int64{-1, 1} {
				status, remaining = post(limit+4096, length)
				Expect(status).To(Equal(http.StatusRequestEntityTooLarge))
				Expect(remaining).To(Equal(int64(4095)))
			}
		},
		Entry("user SSE", constant.MCPServerProtocolTypeSSE, "/test-server/sse"),
		Entry("application SSE", constant.MCPServerProtocolTypeSSE, "/test-server/application/sse"),
		Entry("user Streamable HTTP", constant.MCPServerProtocolTypeStreamableHTTP, "/test-server/mcp"),
		Entry("application Streamable HTTP", constant.MCPServerProtocolTypeStreamableHTTP,
			"/test-server/application/mcp"),
	)
})
