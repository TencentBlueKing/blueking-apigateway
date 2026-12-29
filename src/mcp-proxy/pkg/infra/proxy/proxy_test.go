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
	"bytes"
	"context"
	"crypto/rand"
	"crypto/rsa"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"strings"
	"sync"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/go-openapi/runtime"
	"github.com/modelcontextprotocol/go-sdk/jsonrpc"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
	"github.com/prometheus/client_golang/prometheus"
	dto "github.com/prometheus/client_model/go"
	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/propagation"
	sdktrace "go.opentelemetry.io/otel/sdk/trace"
	"go.opentelemetry.io/otel/sdk/trace/tracetest"
	"go.uber.org/zap"
	"go.uber.org/zap/zapcore"
	"go.uber.org/zap/zaptest/observer"

	"mcp_proxy/pkg/config"
	"mcp_proxy/pkg/constant"
	"mcp_proxy/pkg/infra/bkaidevtrace"
	"mcp_proxy/pkg/infra/logging"
	"mcp_proxy/pkg/infra/trace"
	"mcp_proxy/pkg/metric"
	"mcp_proxy/pkg/util"
)

var _ = Describe("MCPProxy", func() {
	Describe("NewMCPProxy", func() {
		It("should create a new MCPProxy instance", func() {
			proxy := NewMCPProxy("", "", false)

			Expect(proxy).NotTo(BeNil())
			Expect(proxy.mcpServers).NotTo(BeNil())
			Expect(proxy.rwLock).NotTo(BeNil())
			Expect(proxy.activeMCPServers).NotTo(BeNil())
			Expect(proxy.mcpServers).To(BeEmpty())
			Expect(proxy.activeMCPServers).To(BeEmpty())
		})
	})

	Describe("IsMCPServerExist", func() {
		var proxy *MCPProxy

		BeforeEach(func() {
			proxy = NewMCPProxy("", "", false)
		})

		It("should return false for non-existent server", func() {
			Expect(proxy.IsMCPServerExist("test-server")).To(BeFalse())
		})

		It("should return true for existent server", func() {
			proxy.rwLock.Lock()
			proxy.mcpServers["test-server"] = &MCPServer{}
			proxy.rwLock.Unlock()

			Expect(proxy.IsMCPServerExist("test-server")).To(BeTrue())
		})
	})

	Describe("GetMCPServer", func() {
		var proxy *MCPProxy

		BeforeEach(func() {
			proxy = NewMCPProxy("", "", false)
		})

		It("should return nil for non-existent server", func() {
			Expect(proxy.GetMCPServer("test-server")).To(BeNil())
		})

		It("should return server for existent server", func() {
			mockServer := &MCPServer{name: "test-server"}
			proxy.rwLock.Lock()
			proxy.mcpServers["test-server"] = mockServer
			proxy.rwLock.Unlock()

			result := proxy.GetMCPServer("test-server")
			Expect(result).NotTo(BeNil())
			Expect(result.name).To(Equal("test-server"))
		})
	})

	Describe("AddMCPServer", func() {
		It("should add server to proxy", func() {
			proxy := NewMCPProxy("", "", false)
			mockServer := &MCPServer{name: "test-server"}

			proxy.AddMCPServer("test-server", mockServer)

			Expect(proxy.IsMCPServerExist("test-server")).To(BeTrue())
			Expect(proxy.GetMCPServer("test-server")).To(Equal(mockServer))
		})

		It("should add multiple servers", func() {
			proxy := NewMCPProxy("", "", false)
			server1 := &MCPServer{name: "server1"}
			server2 := &MCPServer{name: "server2"}

			proxy.AddMCPServer("server1", server1)
			proxy.AddMCPServer("server2", server2)

			Expect(proxy.IsMCPServerExist("server1")).To(BeTrue())
			Expect(proxy.IsMCPServerExist("server2")).To(BeTrue())
		})
	})

	Describe("GetActiveMCPServerNames", func() {
		var proxy *MCPProxy

		BeforeEach(func() {
			proxy = NewMCPProxy("", "", false)
		})

		It("should return empty list initially", func() {
			names := proxy.GetActiveMCPServerNames()
			Expect(names).To(BeEmpty())
		})

		It("should return active server names", func() {
			proxy.rwLock.Lock()
			proxy.activeMCPServers["server1"] = struct{}{}
			proxy.activeMCPServers["server2"] = struct{}{}
			proxy.rwLock.Unlock()

			names := proxy.GetActiveMCPServerNames()
			Expect(names).To(HaveLen(2))
			Expect(names).To(ContainElements("server1", "server2"))
		})

		It("should return single active server", func() {
			proxy.rwLock.Lock()
			proxy.activeMCPServers["only-server"] = struct{}{}
			proxy.rwLock.Unlock()

			names := proxy.GetActiveMCPServerNames()
			Expect(names).To(HaveLen(1))
			Expect(names).To(ContainElement("only-server"))
		})
	})

	Describe("DeleteMCPServer", func() {
		It("should not panic when deleting non-existent server", func() {
			proxy := NewMCPProxy("", "", false)
			Expect(func() {
				proxy.DeleteMCPServer("non-existent")
			}).NotTo(Panic())
		})

		It("should mark server as existing before deletion", func() {
			proxy := NewMCPProxy("", "", false)
			proxy.rwLock.Lock()
			proxy.mcpServers["test-server"] = &MCPServer{name: "test-server"}
			proxy.activeMCPServers["test-server"] = struct{}{}
			proxy.rwLock.Unlock()

			Expect(proxy.IsMCPServerExist("test-server")).To(BeTrue())
		})
	})

	Describe("CleanupAll", func() {
		// newTestMCPServer creates a minimal MCPServer suitable for testing.
		newTestMCPServer := func(name string) *MCPServer {
			return &MCPServer{
				Server:  mcp.NewServer(&mcp.Implementation{Name: name}, nil),
				name:    name,
				rwLock:  &sync.RWMutex{},
				tools:   make(map[string]struct{}),
				prompts: make(map[string]*PromptConfig),
			}
		}

		It("should return empty list when no servers exist", func() {
			proxy := NewMCPProxy("", "", false)
			names := proxy.CleanupAll()
			Expect(names).To(BeEmpty())
			Expect(proxy.GetActiveMCPServerNames()).To(BeEmpty())
		})

		It("should remove all servers and return their names", func() {
			proxy := NewMCPProxy("", "", false)
			// Manually add servers and mark them as active
			proxy.rwLock.Lock()
			proxy.mcpServers["server1"] = newTestMCPServer("server1")
			proxy.mcpServers["server2"] = newTestMCPServer("server2")
			proxy.activeMCPServers["server1"] = struct{}{}
			proxy.activeMCPServers["server2"] = struct{}{}
			proxy.rwLock.Unlock()

			Expect(proxy.IsMCPServerExist("server1")).To(BeTrue())
			Expect(proxy.IsMCPServerExist("server2")).To(BeTrue())

			names := proxy.CleanupAll()
			Expect(names).To(HaveLen(2))
			Expect(names).To(ContainElements("server1", "server2"))

			// Verify all servers are cleaned up
			Expect(proxy.IsMCPServerExist("server1")).To(BeFalse())
			Expect(proxy.IsMCPServerExist("server2")).To(BeFalse())
			Expect(proxy.GetActiveMCPServerNames()).To(BeEmpty())
		})

		It("should be safe to call multiple times", func() {
			proxy := NewMCPProxy("", "", false)
			proxy.rwLock.Lock()
			proxy.mcpServers["server1"] = newTestMCPServer("server1")
			proxy.activeMCPServers["server1"] = struct{}{}
			proxy.rwLock.Unlock()

			names := proxy.CleanupAll()
			Expect(names).To(HaveLen(1))

			// Second call should return empty
			names = proxy.CleanupAll()
			Expect(names).To(BeEmpty())
		})
	})

	Describe("CleanupStale", func() {
		newTestMCPServer := func(name string) *MCPServer {
			return &MCPServer{
				Server:  mcp.NewServer(&mcp.Implementation{Name: name}, nil),
				name:    name,
				rwLock:  &sync.RWMutex{},
				tools:   make(map[string]struct{}),
				prompts: make(map[string]*PromptConfig),
			}
		}

		It("should return empty when no servers exist", func() {
			proxy := NewMCPProxy("", "", false)
			deleted := proxy.CleanupStale(map[string]struct{}{})
			Expect(deleted).To(BeEmpty())
		})

		It("should delete servers not in active set", func() {
			proxy := NewMCPProxy("", "", false)
			proxy.rwLock.Lock()
			proxy.mcpServers["server1"] = newTestMCPServer("server1")
			proxy.mcpServers["server2"] = newTestMCPServer("server2")
			proxy.mcpServers["server3"] = newTestMCPServer("server3")
			proxy.activeMCPServers["server1"] = struct{}{}
			proxy.activeMCPServers["server2"] = struct{}{}
			proxy.activeMCPServers["server3"] = struct{}{}
			proxy.rwLock.Unlock()

			activeSet := map[string]struct{}{
				"server1": {},
				"server3": {},
			}
			deleted := proxy.CleanupStale(activeSet)

			Expect(deleted).To(HaveLen(1))
			Expect(deleted).To(ContainElement("server2"))
			Expect(proxy.IsMCPServerExist("server1")).To(BeTrue())
			Expect(proxy.IsMCPServerExist("server2")).To(BeFalse())
			Expect(proxy.IsMCPServerExist("server3")).To(BeTrue())
		})

		It("should return empty when all servers are active", func() {
			proxy := NewMCPProxy("", "", false)
			proxy.rwLock.Lock()
			proxy.mcpServers["server1"] = newTestMCPServer("server1")
			proxy.activeMCPServers["server1"] = struct{}{}
			proxy.rwLock.Unlock()

			activeSet := map[string]struct{}{
				"server1": {},
			}
			deleted := proxy.CleanupStale(activeSet)
			Expect(deleted).To(BeEmpty())
			Expect(proxy.IsMCPServerExist("server1")).To(BeTrue())
		})

		It("should delete all servers when active set is empty", func() {
			proxy := NewMCPProxy("", "", false)
			proxy.rwLock.Lock()
			proxy.mcpServers["server1"] = newTestMCPServer("server1")
			proxy.mcpServers["server2"] = newTestMCPServer("server2")
			proxy.activeMCPServers["server1"] = struct{}{}
			proxy.activeMCPServers["server2"] = struct{}{}
			proxy.rwLock.Unlock()

			deleted := proxy.CleanupStale(map[string]struct{}{})
			Expect(deleted).To(HaveLen(2))
			Expect(deleted).To(ContainElements("server1", "server2"))
			Expect(proxy.GetActiveMCPServerNames()).To(BeEmpty())
		})
	})

	Describe("Run", func() {
		It("should not panic with no servers", func() {
			proxy := NewMCPProxy("", "", false)
			ctx := context.Background()

			Expect(func() {
				proxy.Run(ctx)
			}).NotTo(Panic())
			Expect(proxy.GetActiveMCPServerNames()).To(BeEmpty())
		})

		It("should skip already active servers", func() {
			proxy := NewMCPProxy("", "", false)
			ctx := context.Background()

			// Mark server as active without adding it
			proxy.rwLock.Lock()
			proxy.activeMCPServers["test-server"] = struct{}{}
			proxy.rwLock.Unlock()

			Expect(func() {
				proxy.Run(ctx)
			}).NotTo(Panic())
		})
	})

	Describe("SseHandler", func() {
		var proxy *MCPProxy

		BeforeEach(func() {
			gin.SetMode(gin.TestMode)
			proxy = NewMCPProxy("", "", false)
		})

		It("should return error for non-existent server", func() {
			handler := proxy.SseHandler()
			Expect(handler).NotTo(BeNil())

			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodGet, "/mcp/non-existent/sse", nil)
			c.Params = gin.Params{{Key: "name", Value: "non-existent"}}

			handler(c)

			Expect(w.Code).To(Equal(http.StatusBadRequest))
		})

		It("should serve the application SSE endpoint independently", func() {
			proxy := NewMCPProxy("/public", "/public", false)
			Expect(proxy.AddMCPServerFromConfigs([]*MCPServerConfig{{Name: "test-server"}})).To(Succeed())
			proxy.GetMCPServer("test-server").SSEHandler = nil

			ctx, cancel := context.WithCancel(context.Background())
			cancel() // The SSE handler writes the endpoint before waiting for the request to end.
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequestWithContext(
				ctx,
				http.MethodGet,
				"/test-server/application/sse",
				nil,
			)
			c.Params = gin.Params{{Key: "name", Value: "test-server"}}

			proxy.SseHandlerApplication()(c)

			Expect(w.Code).To(Equal(http.StatusOK))
			Expect(w.Body.String()).To(ContainSubstring("/public/test-server/application/sse?"))
		})

		It("uses the legacy protocol when the 2026 protocol switch is enabled", func(ctx SpecContext) {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			DeferCleanup(cancel)
			proxy := NewMCPProxy("", "", true)
			Expect(proxy.AddMCPServerFromConfigs([]*MCPServerConfig{{Name: "test-server"}})).To(Succeed())
			server := httptest.NewServer(proxy.GetMCPServer("test-server").HandleSSE())
			DeferCleanup(server.Close)

			client := mcp.NewClient(&mcp.Implementation{Name: "test-client", Version: "1"}, nil)
			session, err := client.Connect(callCtx, &mcp.SSEClientTransport{Endpoint: server.URL}, nil)
			Expect(err).NotTo(HaveOccurred())
			DeferCleanup(func() { _ = session.Close() })
			Expect(session.InitializeResult().ProtocolVersion).To(Equal("2025-11-25"))
			Expect(session.Ping(callCtx, nil)).To(Succeed())
		})

		DescribeTable("should deliver SSE messages on the connection route",
			func(connectionPath, otherPath string) {
				Expect(
					proxy.AddMCPServerFromConfigs([]*MCPServerConfig{{Name: "test-server"}}),
				).To(
					Succeed(),
				)
				router := gin.New()
				router.GET("/:name/sse", proxy.SseHandler())
				router.POST("/:name/sse", proxy.SseHandler())
				router.GET("/:name/application/sse", proxy.SseHandlerApplication())
				router.POST("/:name/application/sse", proxy.SseHandlerApplication())
				server := httptest.NewServer(router)
				DeferCleanup(server.Close)

				ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
				DeferCleanup(cancel)
				req, err := http.NewRequestWithContext(
					ctx,
					http.MethodGet,
					server.URL+connectionPath,
					nil,
				)
				Expect(err).NotTo(HaveOccurred())
				client := server.Client()
				stream, err := client.Do(req)
				Expect(err).NotTo(HaveOccurred())
				DeferCleanup(stream.Body.Close)
				Expect(stream.StatusCode).To(Equal(http.StatusOK))

				reader := bufio.NewReader(stream.Body)
				event, err := reader.ReadString('\n')
				Expect(err).NotTo(HaveOccurred())
				Expect(strings.TrimSpace(event)).To(Equal("event: endpoint"))
				data, err := reader.ReadString('\n')
				Expect(err).NotTo(HaveOccurred())
				Expect(data).To(HavePrefix("data: "))
				endpoint, err := url.Parse(strings.TrimSpace(strings.TrimPrefix(data, "data: ")))
				Expect(err).NotTo(HaveOccurred())
				Expect(endpoint.Path).To(Equal(connectionPath))

				postStatus := func(path, contentType string, body io.Reader) int {
					message := *endpoint
					message.Path = path
					post, err := http.NewRequestWithContext(
						ctx,
						http.MethodPost,
						server.URL+message.RequestURI(),
						body,
					)
					Expect(err).NotTo(HaveOccurred())
					if contentType != "" {
						post.Header.Set("Content-Type", contentType)
					}
					response, err := client.Do(post)
					Expect(err).NotTo(HaveOccurred())
					defer response.Body.Close()
					return response.StatusCode
				}

				// An empty body checks routing without dispatching a message.
				Expect(postStatus(otherPath, "application/json", nil)).To(Equal(http.StatusNotFound))
				const ping = `{"jsonrpc":"2.0","id":1,"method":"ping"}`
				for _, contentType := range []string{"", "text/plain"} {
					Expect(postStatus(connectionPath, contentType, strings.NewReader(ping))).
						To(Equal(http.StatusUnsupportedMediaType))
				}
				status := postStatus(
					connectionPath,
					"application/json; charset=utf-8",
					strings.NewReader(ping),
				)
				Expect(status).To(Equal(http.StatusAccepted))
			},
			Entry("user route", "/test-server/sse", "/test-server/application/sse"),
			Entry("application route", "/test-server/application/sse", "/test-server/sse"),
		)
	})

	Describe("StreamableHTTPHandler", func() {
		var proxy *MCPProxy

		BeforeEach(func() {
			gin.SetMode(gin.TestMode)
			proxy = NewMCPProxy("", "", false)
		})

		It("should return error for non-existent server", func() {
			handler := proxy.StreamableHTTPHandler()
			Expect(handler).NotTo(BeNil())

			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodPost, "/mcp/non-existent/mcp", nil)
			c.Params = gin.Params{{Key: "name", Value: "non-existent"}}

			handler(c)

			Expect(w.Code).To(Equal(http.StatusBadRequest))
		})

		DescribeTable("negotiates allowed protocol versions without allocating an HTTP session",
			func(ctx SpecContext, enable20260728 bool, requested, expected string) {
				callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
				DeferCleanup(cancel)
				proxy := NewMCPProxy("", "", enable20260728)
				Expect(proxy.AddMCPServerFromConfigs([]*MCPServerConfig{{
					Name: "test-server", ProtocolType: constant.MCPServerProtocolTypeStreamableHTTP,
				}})).To(Succeed())
				mcpServer := proxy.GetMCPServer("test-server")
				mcpServer.AddTool(&mcp.Tool{
					Name: "echo", InputSchema: map[string]any{"type": "object"},
				}, func(context.Context, *mcp.CallToolRequest) (*mcp.CallToolResult, error) {
					return &mcp.CallToolResult{Content: []mcp.Content{&mcp.TextContent{Text: "called"}}}, nil
				})
				server := httptest.NewServer(mcpServer.HandleMCP())
				DeferCleanup(server.Close)
				client := mcp.NewClient(&mcp.Implementation{Name: "test-client", Version: "1"}, nil)
				session, err := client.Connect(callCtx, &mcp.StreamableClientTransport{
					Endpoint: server.URL, DisableStandaloneSSE: true,
				}, &mcp.ClientSessionOptions{ProtocolVersion: requested})
				Expect(err).NotTo(HaveOccurred())
				DeferCleanup(func() { _ = session.Close() })
				Expect(session.InitializeResult().ProtocolVersion).To(Equal(expected))
				Expect(session.ID()).To(BeEmpty())
				pingErr := session.Ping(callCtx, nil)
				if expected == "2026-07-28" {
					rpcErr, ok := errors.AsType[*jsonrpc.Error](pingErr)
					Expect(ok).To(BeTrue())
					Expect(rpcErr.Code).To(Equal(int64(jsonrpc.CodeMethodNotFound)))
				} else {
					Expect(pingErr).NotTo(HaveOccurred())
				}
				tools, err := session.ListTools(callCtx, nil)
				Expect(err).NotTo(HaveOccurred())
				Expect(tools.Tools).To(HaveLen(1))
				Expect(tools.Tools[0].Name).To(Equal("echo"))
				Expect(tools.CacheScope).To(Equal("public"))
				Expect(tools.TTLMs).To(BeZero())
				result, err := session.CallTool(callCtx, &mcp.CallToolParams{Name: "echo", Arguments: map[string]any{}})
				Expect(err).NotTo(HaveOccurred())
				Expect(result.IsError).To(BeFalse())
				Expect(result.Content).To(Equal([]mcp.Content{&mcp.TextContent{Text: "called"}}))
			},
			Entry("oldest version", false, "2024-11-05", "2024-11-05"),
			Entry("March 2025", false, "2025-03-26", "2025-03-26"),
			Entry("June 2025", false, "2025-06-18", "2025-06-18"),
			Entry("November 2025", false, "2025-11-25", "2025-11-25"),
			Entry("unknown initialize version", false, "2024-03-26", "2025-11-25"),
			Entry("falls back after server/discover when disabled", false, "", "2025-11-25"),
			Entry("negotiates 2026-07-28 through server/discover when enabled", true, "", "2026-07-28"),
			Entry("preserves the oldest version when enabled", true, "2024-11-05", "2024-11-05"),
			Entry("preserves March 2025 when enabled", true, "2025-03-26", "2025-03-26"),
			Entry("preserves June 2025 when enabled", true, "2025-06-18", "2025-06-18"),
			Entry("preserves November 2025 when enabled", true, "2025-11-25", "2025-11-25"),
			Entry("falls back to the newest legacy version for an unknown initialize version when enabled",
				true, "2024-03-26", "2025-11-25"),
		)

		It("should return error when server does not support Streamable HTTP protocol", func() {
			handler := proxy.StreamableHTTPHandler()
			Expect(handler).NotTo(BeNil())

			// Add a SSE server (which doesn't support Streamable HTTP)
			sseServer := &MCPServer{
				name:                  "sse-server",
				protocolType:          "sse",
				StreamableHTTPHandler: nil, // No Streamable HTTP handler
				rwLock:                &sync.RWMutex{},
				tools:                 make(map[string]struct{}),
				prompts:               make(map[string]*PromptConfig),
			}
			proxy.AddMCPServer("sse-server", sseServer)

			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			c.Request = httptest.NewRequest(http.MethodPost, "/mcp/sse-server/mcp", nil)
			c.Params = gin.Params{{Key: "name", Value: "sse-server"}}

			handler(c)

			Expect(w.Code).To(Equal(http.StatusBadRequest))
		})
	})

	Describe("Concurrent Access", func() {
		It("should handle concurrent reads and writes", func() {
			proxy := NewMCPProxy("", "", false)

			var wg sync.WaitGroup
			for i := 0; i < 100; i++ {
				wg.Add(2)
				go func() {
					defer wg.Done()
					proxy.IsMCPServerExist("test")
					proxy.GetMCPServer("test")
					proxy.GetActiveMCPServerNames()
				}()
				go func(idx int) {
					defer wg.Done()
					server := &MCPServer{name: "server"}
					proxy.AddMCPServer("server", server)
				}(i)
			}
			wg.Wait()
		})
	})

	Describe("buildMCPTool", func() {
		It("should build tool without output schema", func() {
			tool := buildMCPTool(&ToolConfig{
				Name:        "getUsers",
				Description: "Get users",
			}, "test-server")

			Expect(tool).NotTo(BeNil())
			Expect(tool.InputSchema).NotTo(BeNil())
			Expect(tool.OutputSchema).To(BeNil())
		})
	})

	It("writes proxy headers last and keeps tool values for business headers", func() {
		received := make(chan http.Header, 1)
		upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			received <- r.Header.Clone()
			w.Header().Set("Content-Type", "application/json")
			_, _ = io.WriteString(w, "{}")
		}))
		defer upstream.Close()

		ctx := context.WithValue(testToolCallContext(), constant.BkApiAllowedHeaders, map[string]string{
			"X-Request-Id":   "forwarded",
			"X-Project-Id":   "forwarded",
			"X-Bk-Tenant-Id": "tenant",
		})
		arguments := json.RawMessage(`{"header_param":{
			"x-bkapi-authorization":"tool","X-Bkapi-Request-ID":"tool",
			"X-Bkapi-Mcp-Server-Id":"tool","X-Bkapi-Mcp-Server-Name":"tool","X-Project-Id":"tool"
		}}`)
		result := callTestToolHandlerWithContext(ctx, upstream.URL, false, arguments)
		Expect(result.IsError).To(BeFalse())
		var headers http.Header
		Expect(received).To(Receive(&headers))
		Expect(headers.Get(constant.BkApiAuthorizationHeaderKey)).To(ContainSubstring(`"inner_jwt":"`))
		Expect(headers.Get(constant.BkGatewayRequestIDKey)).To(Equal("test-request-id"))
		Expect(headers.Get(constant.RequestIDHeaderKey)).To(Equal("test-x-request-id"))
		Expect(headers.Get(constant.BkApiMCPServerIDKey)).To(Equal("123"))
		Expect(headers.Get(constant.BkApiMCPServerNameKey)).To(Equal("test-server"))
		Expect(headers.Get("X-Project-Id")).To(Equal("tool"))
		Expect(headers.Get("X-Bk-Tenant-Id")).To(Equal("tenant"))
	})

	Describe("genToolHandler response payload behavior", func() {
		DescribeTable("masks sensitive headers in emitted audit and protocol logs",
			func(status int) {
				const credential = "fake-credential-for-log-masking"
				offsets := map[string]int64{auditLogPath: 0, apiLogPath: 0}
				for path := range offsets {
					if info, err := os.Stat(path); err == nil {
						offsets[path] = info.Size()
					} else {
						Expect(os.IsNotExist(err)).To(BeTrue())
					}
				}

				responseBody := `{"message":"upstream detail","access_token":"body-plain-value"}`
				upstream := httptest.NewServer(
					http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
						defer GinkgoRecover()
						Expect(r.Header.Get("Authorization")).To(Equal("Bearer " + credential))
						body, err := io.ReadAll(r.Body)
						Expect(err).NotTo(HaveOccurred())
						Expect(
							body,
						).To(
							MatchJSON(`{"name":"example","password":"request-body-value"}`),
						)
						w.Header().Set("Content-Type", "application/json")
						w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-mask-test")
						w.WriteHeader(status)
						_, _ = io.WriteString(w, responseBody)
					}),
				)
				defer upstream.Close()

				arguments := json.RawMessage(`{"header_param":{"aUtHoRiZaTiOn":"Bearer ` + credential +
					`","X-Debug-Mode":"verbose"},"body_param":{"name":"example","password":"request-body-value"}}`)
				result := callTestToolHandler(upstream.URL, false, arguments)
				Expect(result.IsError).To(Equal(status >= 400))
				Expect(
					result.Content[0].(*mcp.TextContent).Text,
				).To(
					ContainSubstring("body-plain-value"),
				)

				for path, offset := range offsets {
					logBytes, err := os.ReadFile(path)
					Expect(err).NotTo(HaveOccurred())
					emitted := string(logBytes[offset:])
					Expect(emitted).NotTo(ContainSubstring(credential), path)
					Expect(emitted).To(ContainSubstring("Bea***ing"), path)
					Expect(emitted).To(ContainSubstring("aUtHoRiZaTiOn"), path)
					Expect(emitted).To(ContainSubstring("verbose"), path)
					Expect(emitted).To(ContainSubstring("body-plain-value"), path)
					Expect(emitted).To(ContainSubstring("request-body-value"), path)
					Expect(emitted).To(ContainSubstring("upstream-mask-test"), path)
				}
			},
			Entry("successful response", http.StatusOK),
			Entry("upstream API error", http.StatusUnauthorized),
		)

		It("preserves protocol request logs and size metrics when inner JWT signing fails", func() {
			metric.MCPRequestBodySize.Reset()

			var startOffset int64
			if logInfo, err := os.Stat(apiLogPath); err == nil {
				startOffset = logInfo.Size()
			} else {
				Expect(os.IsNotExist(err)).To(BeTrue())
			}

			arguments := json.RawMessage("{\n  \"body_param\": {\"value\": \"fallback\"}\n}")
			expectedParams := `{"body_param":{"value":"fallback"}}`
			handler := genToolHandler(&ToolConfig{Name: "list_items"}, "test-server", func() bool {
				return false
			})
			ctx := context.WithValue(testToolCallContext(), constant.BkGatewayPrivateKey, []byte(nil))
			ctx = context.WithValue(
				ctx,
				constant.MCPProtocolType,
				constant.MCPServerProtocolTypeStreamableHTTP,
			)
			result, err := handler(ctx, &mcp.CallToolRequest{
				Params: &mcp.CallToolParamsRaw{
					Name:      "list_items",
					Arguments: arguments,
				},
			})

			Expect(result).To(BeNil())
			Expect(err).To(MatchError(ContainSubstring("private key not found in context")))
			Expect(logging.GetAPILogger().Sync()).To(Succeed())

			logBytes, err := os.ReadFile(apiLogPath)
			Expect(err).NotTo(HaveOccurred())
			logBytes = logBytes[startOffset:]
			var protocolLog map[string]any
			for _, line := range bytes.Split(logBytes, []byte("\n")) {
				var entry map[string]any
				if json.Unmarshal(line, &entry) == nil && entry["mcp_method"] == "tools/call" {
					protocolLog = entry
				}
			}
			Expect(protocolLog).NotTo(BeNil())
			Expect(protocolLog).To(HaveKeyWithValue("session_id", ""))
			Expect(protocolLog["protocol_type"]).To(Equal(constant.MCPServerProtocolTypeStreamableHTTP))
			Expect(protocolLog).To(HaveKeyWithValue("params", expectedParams))
			Expect(protocolLog).To(HaveKeyWithValue("request_body_size", float64(len(expectedParams))))

			observer, err := metric.MCPRequestBodySize.GetMetricWithLabelValues(
				"test-gateway",
				"test-server",
				"tools/call",
			)
			Expect(err).NotTo(HaveOccurred())
			prometheusMetric, ok := observer.(prometheus.Metric)
			Expect(ok).To(BeTrue())
			metricData := &dto.Metric{}
			Expect(prometheusMetric.Write(metricData)).To(Succeed())
			Expect(metricData.GetHistogram().GetSampleCount()).To(Equal(uint64(1)))
			Expect(metricData.GetHistogram().GetSampleSum()).To(Equal(float64(len(expectedParams))))
		})

		It("logs tool arguments only in params with the full request size", func() {
			var startOffset int64
			if logInfo, err := os.Stat(auditLogPath); err == nil {
				startOffset = logInfo.Size()
			} else {
				Expect(os.IsNotExist(err)).To(BeTrue())
			}

			var upstreamBody []byte
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				var err error
				upstreamBody, err = io.ReadAll(r.Body)
				Expect(err).NotTo(HaveOccurred())
				w.Header().Set("Content-Type", "application/json")
				_, _ = w.Write([]byte(`{"ok":true}`))
			}))
			defer upstream.Close()

			arguments := json.RawMessage(
				fmt.Sprintf("{\n  \"body_param\": {\"value\":\"%s\"}\n}", strings.Repeat("x", 5000)),
			)
			callTestToolHandler(upstream.URL, false, arguments)
			canonicalArguments, err := json.Marshal(arguments)
			Expect(err).NotTo(HaveOccurred())

			logBytes, err := os.ReadFile(auditLogPath)
			Expect(err).NotTo(HaveOccurred())
			logBytes = logBytes[startOffset:]

			var completeLog map[string]any
			for _, line := range bytes.Split(logBytes, []byte("\n")) {
				var entry map[string]any
				if json.Unmarshal(line, &entry) == nil && entry["msg"] == "call tool complete" {
					completeLog = entry
				}
			}

			Expect(completeLog).NotTo(BeNil())
			limit := config.G.McpServer.LogTruncate.GetAuditLogMaxBodySize()
			Expect(completeLog["params"]).To(Equal(string(canonicalArguments[:limit]) + truncatedSuffix))
			Expect(completeLog).To(HaveKeyWithValue("request_body_size", float64(len(canonicalArguments))))
			Expect(completeLog).NotTo(HaveKey("request"))
			Expect(upstreamBody).To(MatchJSON(`{"value":"` + strings.Repeat("x", 5000) + `"}`))
		})

		It("returns envelope response with upstream JSON body", func() {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-req-1")
				_, _ = w.Write([]byte(`{"items":[{"id":1,"name":"alpha"}]}`))
			}))
			defer upstream.Close()

			result := callTestToolHandler(upstream.URL, false)

			Expect(result).NotTo(BeNil())
			Expect(result.Content).To(HaveLen(1))
			text := result.Content[0].(*mcp.TextContent).Text
			Expect(text).To(MatchJSON(`{
				"status_code": 200,
				"request_id": "upstream-req-1",
				"trace_id": "",
				"x_request_id": "test-x-request-id",
				"response_body": {"items":[{"id":1,"name":"alpha"}]}
			}`))
		})

		It("logs the request protocol version for a successful 2026 tool call", func(ctx SpecContext) {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				_, _ = io.WriteString(w, `{"ok":true}`)
			}))
			DeferCleanup(upstream.Close)

			const serverName = "protocol-version-log-server"
			const protocolType = constant.MCPServerProtocolTypeStreamableHTTP
			proxy := NewMCPProxy("", "", true)
			Expect(proxy.AddMCPServerFromConfigs([]*MCPServerConfig{{
				Name: serverName, ProtocolType: protocolType,
				Tools: []*ToolConfig{{
					Name: "list_items", Method: http.MethodGet, Schema: "http",
					Host: strings.TrimPrefix(upstream.URL, "http://"), Url: "/",
				}},
			}})).To(Succeed())
			InitSharedTransport(config.Transport{})
			requestCtx := context.WithValue(testToolCallContext(), constant.MCPProtocolType, protocolType)
			server := httptest.NewUnstartedServer(proxy.GetMCPServer(serverName).HandleMCP())
			server.Config.BaseContext = func(net.Listener) context.Context { return requestCtx }
			server.Start()
			DeferCleanup(server.Close)

			client := mcp.NewClient(&mcp.Implementation{Name: "protocol-log-test", Version: "1"}, nil)
			session, err := client.Connect(ctx, &mcp.StreamableClientTransport{
				Endpoint: server.URL, DisableStandaloneSSE: true,
			}, &mcp.ClientSessionOptions{ProtocolVersion: "2026-07-28"})
			Expect(err).NotTo(HaveOccurred())
			DeferCleanup(session.Close)
			result, err := session.CallTool(ctx, &mcp.CallToolParams{Name: "list_items"})
			Expect(err).NotTo(HaveOccurred())
			Expect(result.IsError).To(BeFalse())
			Expect(logging.GetAPILogger().Sync()).To(Succeed())

			logBytes, err := os.ReadFile(apiLogPath)
			Expect(err).NotTo(HaveOccurred())
			var protocolLog map[string]any
			for _, line := range bytes.Split(logBytes, []byte("\n")) {
				var entry map[string]any
				if json.Unmarshal(line, &entry) == nil &&
					entry["mcp_method"] == "tools/call" && entry["mcp_server_name"] == serverName {
					protocolLog = entry
				}
			}
			Expect(protocolLog).To(HaveKeyWithValue("status", "success"))
			Expect(protocolLog).To(HaveKeyWithValue("protocol_version", "2026-07-28"))
		})

		It("returns raw upstream JSON body when raw response is enabled", func() {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-req-1")
				_, _ = w.Write([]byte(`{"items":[{"id":1,"name":"alpha"}]}`))
			}))
			defer upstream.Close()

			result := callTestToolHandler(upstream.URL, true)

			Expect(result).NotTo(BeNil())
			Expect(result.Content).To(HaveLen(1))
			Expect(
				result.Content[0].(*mcp.TextContent).Text,
			).To(
				MatchJSON(`{"items":[{"id":1,"name":"alpha"}]}`),
			)
		})

		It("returns raw non-JSON upstream body as a JSON string when raw response is enabled", func() {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "text/plain")
				w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-req-1")
				_, _ = w.Write([]byte("plain \"quoted\"\nline"))
			}))
			defer upstream.Close()

			result := callTestToolHandler(upstream.URL, true)

			Expect(result).NotTo(BeNil())
			Expect(result.Content).To(HaveLen(1))
			Expect(result.Content[0].(*mcp.TextContent).Text).To(Equal(`"plain \"quoted\"\nline"`))
		})

		It("returns non-JSON upstream body as a JSON string in the envelope", func() {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "text/plain")
				w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-req-1")
				_, _ = w.Write([]byte(`plain text response`))
			}))
			defer upstream.Close()

			result := callTestToolHandler(upstream.URL, false)

			Expect(result).NotTo(BeNil())
			Expect(result.Content).To(HaveLen(1))
			Expect(result.Content[0].(*mcp.TextContent).Text).To(MatchJSON(`{
				"status_code": 200,
				"request_id": "upstream-req-1",
				"trace_id": "",
				"x_request_id": "test-x-request-id",
				"response_body": "plain text response"
			}`))
		})

		It("returns IsError when upstream declares JSON but returns an invalid non-empty body", func() {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-req-1")
				_, _ = w.Write([]byte(`{"bad"`))
			}))
			defer upstream.Close()

			result := callTestToolHandler(upstream.URL, false)

			Expect(result).NotTo(BeNil())
			Expect(result.IsError).To(BeTrue())
			Expect(result.Content).To(HaveLen(1))
			Expect(
				result.Content[0].(*mcp.TextContent).Text,
			).To(
				ContainSubstring("invalid JSON response body"),
			)
		})

		It("returns IsError when upstream declares JSON but returns an empty body", func() {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-req-1")
			}))
			defer upstream.Close()

			result := callTestToolHandler(upstream.URL, false)

			Expect(result).NotTo(BeNil())
			Expect(result.IsError).To(BeTrue())
			Expect(result.Content).To(HaveLen(1))
			Expect(
				result.Content[0].(*mcp.TextContent).Text,
			).To(
				ContainSubstring("invalid JSON response body"),
			)
		})

		It("preserves large JSON numbers without float conversion", func() {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-req-1")
				_, _ = w.Write([]byte(`{"id":9007199254740993,"items":[{"enabled":true}]}`))
			}))
			defer upstream.Close()

			result := callTestToolHandler(upstream.URL, false)

			Expect(result).NotTo(BeNil())
			Expect(result.Content).To(HaveLen(1))
			Expect(result.Content[0].(*mcp.TextContent).Text).To(ContainSubstring(`"id":9007199254740993`))
		})

		It("returns IsError and surfaces non-2xx envelope to client", func() {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-req-1")
				w.WriteHeader(http.StatusInternalServerError)
				_, _ = w.Write([]byte(`{"error":{"code":500,"message":"upstream boom"}}`))
			}))
			defer upstream.Close()

			result := callTestToolHandler(upstream.URL, false)

			Expect(result).NotTo(BeNil())
			Expect(result.IsError).To(BeTrue())
			Expect(result.Content).To(HaveLen(1))
			Expect(result.Content[0].(*mcp.TextContent).Text).To(ContainSubstring("upstream boom"))
		})

		It("surfaces non-2xx non-JSON HTML body in envelope to client", func() {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "text/html")
				w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-req-1")
				w.WriteHeader(http.StatusInternalServerError)
				_, _ = w.Write([]byte(`<html><body>500 Internal Server Error</body></html>`))
			}))
			defer upstream.Close()

			result := callTestToolHandler(upstream.URL, false)

			Expect(result).NotTo(BeNil())
			Expect(result.IsError).To(BeTrue())
			Expect(result.Content).To(HaveLen(1))
			text := result.Content[0].(*mcp.TextContent).Text
			// Envelope embeds the HTML body as a JSON-encoded string. json.Marshal escapes <>
			// to \u003c / \u003e by default, so assert via JSON decode round-trip rather than
			// the raw text shape.
			Expect(text).To(ContainSubstring(`"status_code":500`))
			var envelope struct {
				ResponseBody string `json:"response_body"`
			}
			payload := text
			// Strip the "call tool err (status 500): " prefix when present so we can decode the envelope.
			if idx := strings.Index(text, "{"); idx > 0 {
				payload = text[idx:]
			}
			Expect(json.Unmarshal([]byte(payload), &envelope)).To(Succeed())
			Expect(envelope.ResponseBody).To(Equal(`<html><body>500 Internal Server Error</body></html>`))
		})

		It("surfaces raw non-JSON error body when raw response is enabled", func() {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "text/plain")
				w.Header().Set(constant.BkGatewayRequestIDKey, "upstream-req-1")
				w.WriteHeader(http.StatusInternalServerError)
				_, _ = w.Write([]byte("upstream boom"))
			}))
			defer upstream.Close()

			result := callTestToolHandler(upstream.URL, true)

			Expect(result).NotTo(BeNil())
			Expect(result.IsError).To(BeTrue())
			Expect(result.Content).To(HaveLen(1))
			Expect(result.Content[0].(*mcp.TextContent).Text).To(ContainSubstring(`"upstream boom"`))
		})
	})

	Describe("handleUnexpectedSubmitResult", func() {
		It("marks audit as failed and returns an MCP error result", func() {
			auditStatus := "success"
			auditLatency := time.Duration(0)
			auditResponse := ""
			auditResponseSize := int64(0)
			auditUpstreamReqID := ""

			result := handleUnexpectedSubmitResult(
				context.Background(),
				struct{}{},
				&ToolConfig{Name: "list_items"},
				zap.NewNop(),
				nil,
				nil,
				time.Now(),
				&auditStatus,
				&auditLatency,
				&auditResponse,
				&auditResponseSize,
				&auditUpstreamReqID,
				nil,
				"",
				"",
				config.LogTruncate{},
			)

			Expect(auditStatus).To(Equal("failed"))
			Expect(auditLatency).To(BeNumerically(">", 0))
			Expect(auditResponse).To(ContainSubstring("unexpected submit result type"))
			Expect(auditResponseSize).To(Equal(int64(0)))
			Expect(auditUpstreamReqID).To(BeEmpty())
			Expect(result).NotTo(BeNil())
			Expect(result.IsError).To(BeTrue())
			Expect(result.Content).To(HaveLen(1))
			Expect(
				result.Content[0].(*mcp.TextContent).Text,
			).To(
				ContainSubstring("unexpected submit result type"),
			)
		})

		It("rerenders audit response with error budget after final type assertion failure", func() {
			auditStatus := "success"
			auditLatency := time.Duration(0)
			auditResponse := ""
			auditResponseSize := int64(0)
			auditUpstreamReqID := ""
			payload := newToolResponsePayload(
				http.StatusOK,
				"upstream-req-1",
				"application/json",
				[]byte(`{"items":[`+strings.Repeat(`1,`, 90)+`0]}`),
			)

			result := handleUnexpectedSubmitResult(
				context.Background(),
				struct{}{},
				&ToolConfig{Name: "list_items"},
				zap.NewNop(),
				nil,
				nil,
				time.Now(),
				&auditStatus,
				&auditLatency,
				&auditResponse,
				&auditResponseSize,
				&auditUpstreamReqID,
				payload,
				"trace-1",
				"x-req-1",
				config.LogTruncate{
					AuditLogMaxResponseSize:      50,
					AuditLogMaxErrorResponseSize: 4096,
				},
			)

			Expect(result).NotTo(BeNil())
			Expect(auditStatus).To(Equal("failed"))
			Expect(auditResponse).To(ContainSubstring(`"response_body":{"items":[1,1,`))
			Expect(auditResponse).NotTo(ContainSubstring(truncatedSuffix))
			Expect(auditResponseSize).To(Equal(int64(len(payload.rawBody))))
			Expect(auditUpstreamReqID).To(Equal("upstream-req-1"))
		})
	})

	Describe("audit state helpers", func() {
		It("marks early failures as failed with latency and response details", func() {
			status := "success"
			latency := time.Duration(0)
			response := ""
			err := errors.New("decode arguments failed")

			markAuditCallFailed(time.Now().Add(-time.Second), err, &status, &latency, &response)

			Expect(status).To(Equal("failed"))
			Expect(latency).To(BeNumerically(">", 0))
			Expect(response).To(Equal("decode arguments failed"))
		})

		It("marks panic as failed and keeps the panic available for outer recovery", func() {
			status := "success"

			Expect(func() {
				defer func() {
					if panicValue := markAuditPanic(recover(), &status); panicValue != nil {
						panic(panicValue)
					}
				}()
				panic("boom")
			}).To(PanicWith("boom"))
			Expect(status).To(Equal("failed"))
		})
	})

	Describe("serializeToolCallResponse", func() {
		It("renders envelope preview with APILogResponseSize for 2xx", func() {
			payload := newToolResponsePayload(200, "req-1", "application/json", []byte(`{"items":[1]}`))

			response, responseSize, upstreamRequestID := serializeToolCallResponse(
				"trace-1",
				"x-req-1",
				&mcp.CallToolResult{},
				payload,
				false,
				config.LogTruncate{
					APILogResponseSize:      1024,
					APILogErrorResponseSize: 4096,
				},
			)

			Expect(response).To(MatchJSON(`{
				"status_code": 200,
				"request_id": "req-1",
				"trace_id": "trace-1",
				"x_request_id": "x-req-1",
				"response_body": {"items":[1]}
			}`))
			Expect(responseSize).To(Equal(int64(len(payload.rawBody))))
			Expect(upstreamRequestID).To(Equal("req-1"))
		})

		It("uses APILogErrorResponseSize for non-2xx", func() {
			// Body is 200 bytes of JSON; success limit 50 would truncate, error limit 4096 would not.
			big := []byte(`{"items":[` + strings.Repeat(`1,`, 90) + `0]}`)
			payload := newToolResponsePayload(500, "req-1", "application/json", big)

			response, _, _ := serializeToolCallResponse(
				"",
				"",
				&mcp.CallToolResult{},
				payload,
				true,
				config.LogTruncate{
					APILogResponseSize:      50,
					APILogErrorResponseSize: 4096,
				},
			)

			// Error budget large enough to embed raw JSON unchanged
			Expect(response).To(ContainSubstring(`"response_body":{"items":[1,1,`))
			Expect(response).NotTo(ContainSubstring(truncatedSuffix))
		})

		It(
			"uses APILogErrorResponseSize when final tool result is an error despite a 2xx upstream status",
			func() {
				// Body is larger than the success limit but smaller than the error limit.
				big := []byte(`{"items":[` + strings.Repeat(`1,`, 90) + `0]}`)
				payload := newToolResponsePayload(200, "req-1", "application/json", big)

				response, _, _ := serializeToolCallResponse(
					"",
					"",
					&mcp.CallToolResult{IsError: true},
					payload,
					true,
					config.LogTruncate{
						APILogResponseSize:      50,
						APILogErrorResponseSize: 4096,
					},
				)

				Expect(response).To(ContainSubstring(`"response_body":{"items":[1,1,`))
				Expect(response).NotTo(ContainSubstring(truncatedSuffix))
			},
		)

		It("preserves non-JSON error body verbatim in envelope preview", func() {
			payload := newToolResponsePayload(
				500, "req-1", "text/html",
				[]byte(`<html><body>upstream 500</body></html>`),
			)

			response, _, upstreamReq := serializeToolCallResponse(
				"", "",
				&mcp.CallToolResult{},
				payload,
				true,
				config.LogTruncate{APILogResponseSize: 1024, APILogErrorResponseSize: 4096},
			)

			Expect(response).To(MatchJSON(`{
				"status_code": 500,
				"request_id": "req-1",
				"trace_id": "",
				"x_request_id": "",
				"response_body": "<html><body>upstream 500</body></html>"
			}`))
			Expect(upstreamReq).To(Equal("req-1"))
		})

		It("falls back to result marshal when payload is nil (panic path)", func() {
			result := &mcp.CallToolResult{
				Content: []mcp.Content{&mcp.TextContent{Text: "panic recovery output"}},
			}

			response, size, upstreamReq := serializeToolCallResponse(
				"", "",
				result,
				nil,
				true,
				config.LogTruncate{APILogResponseSize: 1024, APILogErrorResponseSize: 4096},
			)

			Expect(response).NotTo(BeEmpty())
			Expect(size).To(BeNumerically(">", 0))
			Expect(upstreamReq).To(BeEmpty())
		})
	})

	Describe("buildLoggingTransport", func() {
		It("should populate gateway name from context", func() {
			ctx := context.WithValue(context.Background(), constant.GatewayName, "test-gateway")
			toolConfig := &ToolConfig{
				Name:   "test-tool",
				Host:   "https://example.com",
				Url:    "/ping",
				Method: http.MethodGet,
			}

			transport := buildLoggingTransport(
				ctx,
				http.DefaultTransport,
				toolConfig,
				"test-app",
				"tester",
				"req-1",
				"x-req-1",
				"test-mcp-server",
			)

			Expect(transport).NotTo(BeNil())
			Expect(transport.gatewayName).To(Equal("test-gateway"))
			Expect(transport.mcpServerName).To(Equal("test-mcp-server"))
			Expect(transport.requestID).To(Equal("req-1"))
			Expect(transport.xRequestID).To(Equal("x-req-1"))
			Expect(transport.toolName).To(Equal(toolConfig.String()))
		})
	})

	Describe("RegisterPromptsToMCPServer", func() {
		var proxy *MCPProxy

		BeforeEach(func() {
			proxy = NewMCPProxy("", "", false)
		})

		It("should not panic when server does not exist", func() {
			prompts := []*PromptConfig{
				{Name: "prompt1", Description: "desc1", Content: "content1"},
			}
			Expect(func() {
				proxy.RegisterPromptsToMCPServer("non-existent", prompts)
			}).NotTo(Panic())
		})
	})

	Describe("UpdateMCPServerPrompts", func() {
		var proxy *MCPProxy

		BeforeEach(func() {
			proxy = NewMCPProxy("", "", false)
		})

		It("should not panic when server does not exist", func() {
			prompts := []*PromptConfig{
				{Name: "prompt1", Description: "desc1", Content: "content1"},
			}
			Expect(func() {
				proxy.UpdateMCPServerPrompts("non-existent", prompts)
			}).NotTo(Panic())
		})
	})

	Describe("configured prompt notifications", func() {
		It("only notifies 2025-11-25 in-memory clients when a configured prompt changes", func(ctx SpecContext) {
			proxy := NewMCPProxy("", "", false)
			server := NewMCPServer(mcp.NewServer(&mcp.Implementation{Name: "test-server"}, nil),
				nil, nil, "test-server", 1, false)
			proxy.AddMCPServer("test-server", server)

			callCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
			DeferCleanup(cancel)
			serverTransport, clientTransport := mcp.NewInMemoryTransports()
			serverSession, err := server.Server.Connect(callCtx, serverTransport, nil)
			Expect(err).NotTo(HaveOccurred())
			DeferCleanup(func() { _ = serverSession.Close() })
			notifications := make(chan struct{}, 8)
			client := mcp.NewClient(&mcp.Implementation{Name: "test-client"}, &mcp.ClientOptions{
				PromptListChangedHandler: func(_ context.Context, _ *mcp.PromptListChangedRequest) {
					notifications <- struct{}{}
				},
			})
			// Test legacy push notifications. The 2026-07-28 protocol requires an active subscription.
			session, err := client.Connect(callCtx, clientTransport, &mcp.ClientSessionOptions{ProtocolVersion: "2025-11-25"})
			Expect(err).NotTo(HaveOccurred())
			DeferCleanup(func() { _ = session.Close() })

			initial := PromptConfig{Name: "greeting", Description: "Greeting", Content: "Hello"}
			proxy.RegisterPromptsToMCPServer("test-server", []*PromptConfig{&initial})
			Eventually(notifications).Should(Receive())

			unchanged := initial
			proxy.UpdateMCPServerPrompts("test-server", []*PromptConfig{&unchanged})
			Consistently(notifications, 100*time.Millisecond).ShouldNot(Receive())

			superseded := PromptConfig{Name: "greeting", Content: "Superseded"}
			proxy.UpdateMCPServerPrompts("test-server", []*PromptConfig{&superseded, &unchanged})
			Consistently(notifications, 100*time.Millisecond).ShouldNot(Receive())

			unchanged.Content = "Welcome"
			proxy.UpdateMCPServerPrompts("test-server", []*PromptConfig{&unchanged})
			Eventually(notifications).Should(Receive())
			result, err := session.GetPrompt(callCtx, &mcp.GetPromptParams{Name: "greeting"})
			Expect(err).NotTo(HaveOccurred())
			Expect(result.Description).To(Equal("Greeting"))
			Expect(result.Messages).To(HaveLen(1))
			Expect(result.Messages[0].Content).To(Equal(&mcp.TextContent{Text: "Welcome"}))

			unchanged.Description = "Updated greeting"
			proxy.UpdateMCPServerPrompts("test-server", []*PromptConfig{&unchanged})
			Eventually(notifications).Should(Receive())
			list, err := session.ListPrompts(callCtx, nil)
			Expect(err).NotTo(HaveOccurred())
			Expect(list.Prompts).To(HaveLen(1))
			Expect(list.Prompts[0].Description).To(Equal("Updated greeting"))

			direct, handler := genPromptAndHandler(&PromptConfig{Name: "greeting", Description: "Direct replacement"})
			server.AddPrompt(direct, handler)
			Eventually(notifications).Should(Receive())
			list, err = session.ListPrompts(callCtx, nil)
			Expect(err).NotTo(HaveOccurred())
			Expect(list.Prompts).To(HaveLen(1))
			Expect(list.Prompts[0].Description).To(Equal("Direct replacement"))

			proxy.UpdateMCPServerPrompts("test-server", []*PromptConfig{&unchanged})
			Eventually(notifications).Should(Receive())
			list, err = session.ListPrompts(callCtx, nil)
			Expect(err).NotTo(HaveOccurred())
			Expect(list.Prompts).To(HaveLen(1))
			Expect(list.Prompts[0].Description).To(Equal("Updated greeting"))

			proxy.UpdateMCPServerPrompts("test-server", nil)
			Eventually(notifications).Should(Receive())
			list, err = session.ListPrompts(callCtx, nil)
			Expect(err).NotTo(HaveOccurred())
			Expect(list.Prompts).To(BeEmpty())
		})

		It("notifies 2026-07-28 subscribers only when a configured prompt changes", func(ctx SpecContext) {
			const serverName = "test-server"
			const protocolVersion = "2026-07-28"
			proxy := NewMCPProxy("", "", true)
			Expect(proxy.AddMCPServerFromConfigs([]*MCPServerConfig{{
				Name:         serverName,
				ProtocolType: constant.MCPServerProtocolTypeStreamableHTTP,
			}})).To(Succeed())
			initial := PromptConfig{Name: "greeting", Description: "Greeting", Content: "Hello"}
			proxy.RegisterPromptsToMCPServer(serverName, []*PromptConfig{&initial})
			router := gin.New()
			router.GET("/:name/mcp", proxy.StreamableHTTPHandler())
			router.POST("/:name/mcp", proxy.StreamableHTTPHandler())
			httpServer := httptest.NewServer(router)
			DeferCleanup(httpServer.Close)

			acknowledgments := make(chan *mcp.SubscriptionsAcknowledgedParams, 1)
			notifications := make(chan any, 8)
			client := mcp.NewClient(&mcp.Implementation{Name: "test-client"}, &mcp.ClientOptions{
				PromptListChangedHandler: func(_ context.Context, req *mcp.PromptListChangedRequest) {
					notifications <- req.Params.Meta[mcp.MetaKeySubscriptionID]
				},
			})
			client.AddReceivingMiddleware(func(next mcp.MethodHandler) mcp.MethodHandler {
				return func(ctx context.Context, method string, req mcp.Request) (mcp.Result, error) {
					if method == "notifications/subscriptions/acknowledged" {
						acknowledgments <- req.(*mcp.ClientRequest[*mcp.SubscriptionsAcknowledgedParams]).Params
					}
					return next(ctx, method, req)
				}
			})
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			DeferCleanup(cancel)
			session, err := client.Connect(callCtx, &mcp.StreamableClientTransport{
				Endpoint: httpServer.URL + "/" + serverName + "/mcp",
			}, &mcp.ClientSessionOptions{ProtocolVersion: protocolVersion})
			Expect(err).NotTo(HaveOccurred())
			DeferCleanup(func() { _ = session.Close() })
			Expect(session.InitializeResult().ProtocolVersion).To(Equal(protocolVersion))

			Expect(session.ID()).To(BeEmpty())
			// Connect returns before the asynchronous subscriptions/listen request is acknowledged.
			var ack *mcp.SubscriptionsAcknowledgedParams
			Eventually(acknowledgments).Should(Receive(&ack))
			Expect(ack.Notifications.PromptsListChanged).To(BeTrue())
			subscriptionID := ack.Meta[mcp.MetaKeySubscriptionID]
			Expect(subscriptionID).NotTo(BeNil())

			second := PromptConfig{Name: "farewell", Content: "Goodbye"}
			proxy.UpdateMCPServerPrompts(serverName, []*PromptConfig{&initial, &second})
			Eventually(notifications).Should(Receive(Equal(subscriptionID)))
			list, err := session.ListPrompts(callCtx, nil)
			Expect(err).NotTo(HaveOccurred())
			Expect(list.Prompts).To(ConsistOf(
				HaveField("Name", initial.Name), HaveField("Name", second.Name),
			))

			updated := second
			updated.Content = "See you"
			proxy.UpdateMCPServerPrompts(serverName, []*PromptConfig{&initial, &updated})
			Eventually(notifications).Should(Receive(Equal(subscriptionID)))
			result, err := session.GetPrompt(callCtx, &mcp.GetPromptParams{Name: second.Name})
			Expect(err).NotTo(HaveOccurred())
			Expect(result.Messages).To(HaveLen(1))
			Expect(result.Messages[0].Content).To(Equal(&mcp.TextContent{Text: updated.Content}))

			sameConfig := updated
			proxy.UpdateMCPServerPrompts(serverName, []*PromptConfig{&initial, &sameConfig})
			Consistently(notifications, 100*time.Millisecond).ShouldNot(Receive())

			proxy.UpdateMCPServerPrompts(serverName, []*PromptConfig{&initial})
			Eventually(notifications).Should(Receive(Equal(subscriptionID)))
			list, err = session.ListPrompts(callCtx, nil)
			Expect(err).NotTo(HaveOccurred())
			Expect(list.Prompts).To(ConsistOf(HaveField("Name", initial.Name)))
		})
	})

	Describe("genPromptAndHandler", func() {
		It("should generate prompt with correct name and description", func() {
			config := &PromptConfig{
				Name:        "test-prompt",
				Description: "Test prompt description",
				Content:     "This is the prompt content",
			}

			prompt, handler := genPromptAndHandler(config)

			Expect(prompt).NotTo(BeNil())
			Expect(prompt.Name).To(Equal("test-prompt"))
			Expect(prompt.Description).To(Equal("Test prompt description"))
			Expect(handler).NotTo(BeNil())
		})

		It("should generate handler that returns correct result", func() {
			config := &PromptConfig{
				Name:        "greeting-prompt",
				Description: "A greeting prompt",
				Content:     "Hello, how can I help you?",
			}

			_, handler := genPromptAndHandler(config)

			ctx := context.Background()
			result, err := handler(ctx, nil)

			Expect(err).NotTo(HaveOccurred())
			Expect(result).NotTo(BeNil())
			Expect(result.Description).To(Equal("A greeting prompt"))
			Expect(result.Messages).To(HaveLen(1))
			Expect(string(result.Messages[0].Role)).To(Equal("user"))
		})

		It("should handle empty config", func() {
			config := &PromptConfig{}

			prompt, handler := genPromptAndHandler(config)

			Expect(prompt).NotTo(BeNil())
			Expect(prompt.Name).To(BeEmpty())
			Expect(prompt.Description).To(BeEmpty())
			Expect(handler).NotTo(BeNil())

			ctx := context.Background()
			result, err := handler(ctx, nil)
			Expect(err).NotTo(HaveOccurred())
			Expect(result.Messages).To(HaveLen(1))
		})
	})

	Describe("InitSharedTransport", func() {
		BeforeEach(func() {
			// Reset sync.Once so each test starts fresh
			sharedTransportOnce = sync.Once{}
			sharedTransport = nil
		})

		It("should initialize shared transport with config values", func() {
			cfg := config.Transport{
				InsecureSkipVerify:    true,
				MaxIdleConns:          100,
				MaxIdleConnsPerHost:   10,
				IdleConnTimeoutSecond: 60,
			}
			InitSharedTransport(cfg)

			Expect(sharedTransport).NotTo(BeNil())
			Expect(sharedTransport.MaxIdleConns).To(Equal(100))
			Expect(sharedTransport.MaxIdleConnsPerHost).To(Equal(10))
			Expect(sharedTransport.IdleConnTimeout).To(Equal(60 * time.Second))
			Expect(sharedTransport.TLSClientConfig).NotTo(BeNil())
			Expect(sharedTransport.TLSClientConfig.InsecureSkipVerify).To(BeTrue())
		})

		It("should only initialize once and ignore subsequent calls", func() {
			InitSharedTransport(config.Transport{MaxIdleConns: 50})
			Expect(sharedTransport.MaxIdleConns).To(Equal(50))

			// Second call should be a no-op
			InitSharedTransport(config.Transport{MaxIdleConns: 200})
			Expect(sharedTransport.MaxIdleConns).To(Equal(50))
		})
	})

	Describe("setupBkAIDevToolCallSpan", func() {
		It("should create tools/call span with expected attributes", func() {
			bkaidevtrace.ResetForTest()
			exporter := tracetest.NewInMemoryExporter()
			tp := sdktrace.NewTracerProvider(sdktrace.WithSyncer(exporter))
			defer func() {
				_ = tp.Shutdown(context.Background())
				bkaidevtrace.ResetForTest()
			}()
			bkaidevtrace.SetTestProvider(tp, propagation.NewCompositeTextMapPropagator(
				propagation.TraceContext{},
				propagation.Baggage{},
			))

			ctx := context.Background()
			ctx = context.WithValue(ctx, constant.BkAppCode, "test-app")
			ctx = context.WithValue(ctx, constant.BkUsername, "tester")
			ctx = context.WithValue(ctx, constant.ClientIP, "127.0.0.1")
			ctx = context.WithValue(ctx, constant.ClientID, "client-a")
			ctx = context.WithValue(ctx, constant.GatewayName, "gw-a")
			ctx = context.WithValue(ctx, constant.RequestID, "req-1")
			ctx = context.WithValue(ctx, constant.XRequestID, "x-req-1")
			ctx = context.WithValue(ctx, constant.BkApiItsmFlexData, &util.ItsmFlexData{
				CallerExecutor:   "judge-caller",
				AgentCode:        "ai-test-appcode",
				ServiceCatalogue: "test1/test2/test3",
				CallerBizEnv:     "public",
				CallerBizID:      "6000086",
			})

			_, span := setupBkAIDevToolCallSpan(ctx, nil, "test-server", "test-tool")
			Expect(span).NotTo(BeNil())
			span.End()

			spans := exporter.GetSpans()
			Expect(spans).To(HaveLen(1))
			Expect(spans[0].Name).To(Equal("mcp_gw.test-server.tools/call"))

			attrMap := make(map[string]any)
			for _, attr := range spans[0].Attributes {
				attrMap[string(attr.Key)] = attr.Value.AsInterface()
			}
			Expect(attrMap["mcp_server_name"]).To(Equal("test-server"))
			Expect(attrMap["tool_name"]).To(Equal("test-tool"))
			Expect(attrMap["app_code"]).To(Equal("test-app"))
			Expect(attrMap["service_catalogue"]).To(Equal("test1/test2/test3"))
			Expect(attrMap["caller_bk_biz_env"]).To(Equal("public"))
			Expect(attrMap["caller_bk_biz_id"]).To(Equal("6000086"))
		})
	})

	Describe("loggingTransport", func() {
		var (
			originalConfig     *config.Config
			originalPropagator propagation.TextMapPropagator
		)

		BeforeEach(func() {
			originalConfig = config.G
			originalPropagator = otel.GetTextMapPropagator()
		})

		AfterEach(func() {
			config.G = originalConfig
			otel.SetTextMapPropagator(originalPropagator)
		})

		It("should inject traceparent header when tracing is enabled", func() {
			// Set up an in-memory span exporter and trace provider
			exporter := tracetest.NewInMemoryExporter()
			tp := sdktrace.NewTracerProvider(
				sdktrace.WithSyncer(exporter),
			)
			defer func() { _ = tp.Shutdown(context.Background()) }()

			otel.SetTracerProvider(tp)
			otel.SetTextMapPropagator(propagation.NewCompositeTextMapPropagator(
				propagation.TraceContext{},
				propagation.Baggage{},
			))

			// Set the global tracer used by trace.StartTrace
			cleanup := trace.SetGlobalTracerForTest(
				tp.Tracer("test-service"),
				config.Tracing{Enable: true},
			)
			defer cleanup()

			// Enable MCP tracing via config
			config.G = &config.Config{
				Tracing: config.Tracing{
					Enable:      true,
					ServiceName: "test-service",
					Instrument:  config.Instrument{McpAPI: true},
				},
			}

			// Create a test backend that captures the incoming request headers
			var capturedHeaders http.Header
			backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				capturedHeaders = r.Header.Clone()
				w.WriteHeader(http.StatusOK)
			}))
			defer backend.Close()

			logger := zap.NewNop().Sugar()
			transport := &loggingTransport{
				base:     backend.Client().Transport,
				logger:   logger,
				toolName: "test-tool",
			}

			req, err := http.NewRequest(http.MethodGet, backend.URL, nil)
			Expect(err).NotTo(HaveOccurred())

			resp, err := transport.RoundTrip(req)
			Expect(err).NotTo(HaveOccurred())
			Expect(resp.StatusCode).To(Equal(http.StatusOK))
			_ = resp.Body.Close()

			// Verify traceparent header was injected
			traceparent := capturedHeaders.Get("Traceparent")
			Expect(traceparent).NotTo(BeEmpty(), "traceparent header should be injected")
			// W3C traceparent format: version-trace_id-span_id-flags (e.g. "00-xxx-yyy-01")
			Expect(traceparent).To(MatchRegexp(`^00-[a-f0-9]{32}-[a-f0-9]{16}-[a-f0-9]{2}$`))
		})

		It("should NOT inject traceparent header when tracing is disabled", func() {
			// Tracing disabled: config.G is nil or McpAPI is false
			config.G = nil

			var capturedHeaders http.Header
			backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				capturedHeaders = r.Header.Clone()
				w.WriteHeader(http.StatusOK)
			}))
			defer backend.Close()

			logger := zap.NewNop().Sugar()
			transport := &loggingTransport{
				base:     backend.Client().Transport,
				logger:   logger,
				toolName: "test-tool",
			}

			req, err := http.NewRequest(http.MethodGet, backend.URL, nil)
			Expect(err).NotTo(HaveOccurred())

			resp, err := transport.RoundTrip(req)
			Expect(err).NotTo(HaveOccurred())
			Expect(resp.StatusCode).To(Equal(http.StatusOK))
			_ = resp.Body.Close()

			// Verify traceparent header was NOT injected
			traceparent := capturedHeaders.Get("Traceparent")
			Expect(
				traceparent,
			).To(
				BeEmpty(),
				"traceparent header should NOT be injected when tracing is disabled",
			)
		})

		It("should NOT inject traceparent when McpAPI is false but tracing is enabled", func() {
			exporter := tracetest.NewInMemoryExporter()
			tp := sdktrace.NewTracerProvider(
				sdktrace.WithSyncer(exporter),
			)
			defer func() { _ = tp.Shutdown(context.Background()) }()

			otel.SetTracerProvider(tp)
			otel.SetTextMapPropagator(propagation.NewCompositeTextMapPropagator(
				propagation.TraceContext{},
			))

			// Tracing enabled but McpAPI disabled
			config.G = &config.Config{
				Tracing: config.Tracing{
					Enable:      true,
					ServiceName: "test-service",
					Instrument:  config.Instrument{McpAPI: false},
				},
			}

			var capturedHeaders http.Header
			backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				capturedHeaders = r.Header.Clone()
				w.WriteHeader(http.StatusOK)
			}))
			defer backend.Close()

			logger := zap.NewNop().Sugar()
			transport := &loggingTransport{
				base:     backend.Client().Transport,
				logger:   logger,
				toolName: "test-tool",
			}

			req, err := http.NewRequest(http.MethodGet, backend.URL, nil)
			Expect(err).NotTo(HaveOccurred())

			resp, err := transport.RoundTrip(req)
			Expect(err).NotTo(HaveOccurred())
			Expect(resp.StatusCode).To(Equal(http.StatusOK))
			_ = resp.Body.Close()

			traceparent := capturedHeaders.Get("Traceparent")
			Expect(traceparent).To(BeEmpty(), "traceparent should NOT be injected when McpAPI is disabled")
		})

		It("should set span attributes correctly when tracing is enabled", func() {
			exporter := tracetest.NewInMemoryExporter()
			tp := sdktrace.NewTracerProvider(
				sdktrace.WithSyncer(exporter),
			)
			defer func() { _ = tp.Shutdown(context.Background()) }()

			otel.SetTracerProvider(tp)
			otel.SetTextMapPropagator(propagation.TraceContext{})

			cleanup := trace.SetGlobalTracerForTest(
				tp.Tracer("test-service"),
				config.Tracing{Enable: true},
			)
			defer cleanup()

			config.G = &config.Config{
				Tracing: config.Tracing{
					Enable:      true,
					ServiceName: "test-service",
					Instrument:  config.Instrument{McpAPI: true},
				},
			}

			backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				w.WriteHeader(http.StatusOK)
			}))
			defer backend.Close()

			logger := zap.NewNop().Sugar()
			transport := &loggingTransport{
				base:     backend.Client().Transport,
				logger:   logger,
				toolName: "my-tool",
			}

			req, err := http.NewRequest(http.MethodPost, backend.URL+"/test/path", nil)
			Expect(err).NotTo(HaveOccurred())

			resp, err := transport.RoundTrip(req)
			Expect(err).NotTo(HaveOccurred())
			_ = resp.Body.Close()

			// Verify span was created with expected attributes
			spans := exporter.GetSpans()
			Expect(spans).To(HaveLen(1))
			span := spans[0]
			Expect(span.Name).To(Equal("mcp.upstream_http"))

			attrMap := make(map[string]any)
			for _, attr := range span.Attributes {
				attrMap[string(attr.Key)] = attr.Value.AsInterface()
			}
			Expect(attrMap).To(HaveKey("http.method"))
			Expect(attrMap).To(HaveKey("mcp.tool_name"))
			Expect(attrMap["mcp.tool_name"]).To(Equal("my-tool"))
		})

		It("should record error span attributes on HTTP failure", func() {
			exporter := tracetest.NewInMemoryExporter()
			tp := sdktrace.NewTracerProvider(
				sdktrace.WithSyncer(exporter),
			)
			defer func() { _ = tp.Shutdown(context.Background()) }()

			otel.SetTracerProvider(tp)
			otel.SetTextMapPropagator(propagation.TraceContext{})

			cleanup := trace.SetGlobalTracerForTest(
				tp.Tracer("test-service"),
				config.Tracing{Enable: true},
			)
			defer cleanup()

			config.G = &config.Config{
				Tracing: config.Tracing{
					Enable:      true,
					ServiceName: "test-service",
					Instrument:  config.Instrument{McpAPI: true},
				},
			}

			backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				w.WriteHeader(http.StatusInternalServerError)
			}))
			defer backend.Close()

			logger := zap.NewNop().Sugar()
			transport := &loggingTransport{
				base:     backend.Client().Transport,
				logger:   logger,
				toolName: "fail-tool",
			}

			req, err := http.NewRequest(http.MethodGet, backend.URL, nil)
			Expect(err).NotTo(HaveOccurred())

			resp, err := transport.RoundTrip(req)
			Expect(err).NotTo(HaveOccurred())
			_ = resp.Body.Close()

			spans := exporter.GetSpans()
			Expect(spans).To(HaveLen(1))

			attrMap := make(map[string]any)
			for _, attr := range spans[0].Attributes {
				attrMap[string(attr.Key)] = attr.Value.AsInterface()
			}
			// http.status_code should be set
			Expect(attrMap).To(HaveKey("http.status_code"))
			Expect(attrMap["http.status_code"]).To(Equal(int64(500)))
		})

		It("should include gateway name in outgoing logs", func() {
			var buf bytes.Buffer
			encoder := zapcore.NewJSONEncoder(zap.NewProductionEncoderConfig())
			core := zapcore.NewCore(encoder, zapcore.AddSync(&buf), zap.InfoLevel)
			logger := zap.New(core).Sugar()

			backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				w.WriteHeader(http.StatusOK)
			}))
			defer backend.Close()

			transport := &loggingTransport{
				base:        backend.Client().Transport,
				logger:      logger,
				gatewayName: "test-gateway",
				toolName:    "test-tool",
			}

			req, err := http.NewRequest(http.MethodGet, backend.URL, nil)
			Expect(err).NotTo(HaveOccurred())

			resp, err := transport.RoundTrip(req)
			Expect(err).NotTo(HaveOccurred())
			_ = resp.Body.Close()

			lines := strings.Split(strings.TrimSpace(buf.String()), "\n")
			Expect(lines).To(HaveLen(2))

			var requestLog map[string]any
			Expect(json.Unmarshal([]byte(lines[0]), &requestLog)).To(Succeed())
			Expect(requestLog).To(HaveKeyWithValue("msg", "outgoing request"))
			Expect(requestLog).To(HaveKeyWithValue("gateway_name", "test-gateway"))

			var responseLog map[string]any
			Expect(json.Unmarshal([]byte(lines[1]), &responseLog)).To(Succeed())
			Expect(responseLog).To(HaveKeyWithValue("msg", "outgoing response"))
			Expect(responseLog).To(HaveKeyWithValue("gateway_name", "test-gateway"))
		})
	})

	Describe("stringifyRequestParamValue", func() {
		It("should keep large integer values in decimal format", func() {
			Expect(stringifyRequestParamValue(float64(2005000002))).To(Equal("2005000002"))
			Expect(stringifyRequestParamValue(json.Number("2005000002"))).To(Equal("2005000002"))
		})

		It("should keep decimal values without scientific notation", func() {
			Expect(stringifyRequestParamValue(1.25)).To(Equal("1.25"))
			Expect(stringifyRequestParamValue(float32(1.25))).To(Equal("1.25"))
		})

		It("should preserve non-numeric values", func() {
			Expect(stringifyRequestParamValue("abc123")).To(Equal("abc123"))
			Expect(stringifyRequestParamValue(true)).To(Equal("true"))
		})
	})

	Describe("setHandlerRequestParams", func() {
		It("masks the credential header value when setting it fails", func() {
			const header = "x-BkApi-Authorization"
			const value = "fake-credential-in-header-error"
			request := rejectingHeaderRequest{err: fmt.Errorf("invalid header value %s", value)}
			core, observed := observer.New(zap.ErrorLevel)
			err := setHandlerRequestParams(
				request,
				&HandlerRequest{HeaderParam: StringParamMap{header: value}},
				nil,
				zap.New(core),
				"",
			)

			Expect(err).To(BeIdenticalTo(request.err))
			Expect(observed.All()).To(HaveLen(1))
			entry := observed.All()[0]
			Expect(entry.Message).To(Equal("set header param err"))
			Expect(entry.ContextMap()).To(HaveKeyWithValue(header, "fak***ror"))
			Expect(fmt.Sprint(entry.ContextMap())).NotTo(ContainSubstring(value))
		})

		It("should set array query values as repeated query params", func() {
			req := newRecordingClientRequest()
			handlerRequest := &HandlerRequest{
				QueryParam: QueryParam{
					"related": {"fields", "storages"},
				},
			}

			err := setHandlerRequestParams(req, handlerRequest, map[string]string{}, zap.NewNop(), "")
			Expect(err).NotTo(HaveOccurred())
			Expect(req.GetQueryParams()["related"]).To(Equal([]string{"fields", "storages"}))
			Expect(req.GetQueryParams().Encode()).To(Equal("related=fields&related=storages"))
			Expect(req.GetQueryParams().Encode()).NotTo(ContainSubstring("%5Bfields+storages%5D"))
		})

		It("should keep scalar query values unchanged", func() {
			req := newRecordingClientRequest()
			handlerRequest := &HandlerRequest{
				QueryParam: QueryParam{
					"extra": {"true"},
					"ratio": {"1.25"},
				},
			}

			err := setHandlerRequestParams(req, handlerRequest, map[string]string{}, zap.NewNop(), "")
			Expect(err).NotTo(HaveOccurred())
			Expect(req.GetQueryParams()["extra"]).To(Equal([]string{"true"}))
			Expect(req.GetQueryParams()["ratio"]).To(Equal([]string{"1.25"}))
		})

		It("should keep header and path params scalar", func() {
			req := newRecordingClientRequest()
			headerInfo := map[string]string{}
			handlerRequest := &HandlerRequest{
				HeaderParam: StringParamMap{"X-Trace-ID": "2005000002"},
				PathParam:   StringParamMap{"bk_biz_id": "2005000002"},
			}

			err := setHandlerRequestParams(req, handlerRequest, headerInfo, zap.NewNop(), "/{bk_biz_id}")
			Expect(err).NotTo(HaveOccurred())
			Expect(req.GetHeaderParams().Values("X-Trace-ID")).To(Equal([]string{"2005000002"}))
			Expect(req.pathParams["bk_biz_id"]).To(Equal("2005000002"))
			Expect(headerInfo["X-Trace-Id"]).To(Equal("2005000002"))
		})
	})

	Describe("decodeHandlerRequest with UseNumber", func() {
		It("should preserve numbers for all request parameter groups", func() {
			arguments := map[string]any{
				"header_param": map[string]any{"X-Trace-ID": 2005000002},
				"query_param": map[string]any{
					"bk_biz_id": 2005000002,
					"ratio":     1.25,
					"ids":       []any{2005000002, json.Number("9007199254740992")},
				},
				"path_param": map[string]any{"bk_biz_id": 2005000002},
				"body_param": map[string]any{
					"bk_biz_id": 2005000002,
					"nested":    map[string]any{"id": 2005000003},
				},
			}

			argsBytes, err := json.Marshal(arguments)
			Expect(err).NotTo(HaveOccurred())

			var handlerRequest HandlerRequest
			decoder := json.NewDecoder(bytes.NewReader(argsBytes))
			decoder.UseNumber()
			err = decoder.Decode(&handlerRequest)
			Expect(err).NotTo(HaveOccurred())

			Expect(handlerRequest.HeaderParam["X-Trace-ID"]).To(Equal("2005000002"))
			Expect(handlerRequest.QueryParam["bk_biz_id"]).To(Equal([]string{"2005000002"}))
			Expect(handlerRequest.QueryParam["ratio"]).To(Equal([]string{"1.25"}))
			Expect(handlerRequest.QueryParam["ids"]).To(Equal([]string{"2005000002", "9007199254740992"}))
			Expect(handlerRequest.PathParam["bk_biz_id"]).To(Equal("2005000002"))

			// BodyParam is now json.RawMessage, preserving original JSON bytes
			Expect(string(handlerRequest.BodyParam)).To(ContainSubstring("2005000002"))
			Expect(string(handlerRequest.BodyParam)).To(ContainSubstring("2005000003"))
		})

		It("should preserve large integers in body param without precision loss", func() {
			// This is the exact scenario that causes precision loss with float64:
			// 7643696123382648115 exceeds float64 precision (2^53)
			arguments := json.RawMessage(`{
				"body_param": {"video_kol_item_list": [7643696123382648115], "unique_id": 1750035600002}
			}`)

			var handlerRequest HandlerRequest
			decoder := json.NewDecoder(bytes.NewReader(arguments))
			decoder.UseNumber()
			err := decoder.Decode(&handlerRequest)
			Expect(err).NotTo(HaveOccurred())

			// json.RawMessage preserves the exact original bytes
			Expect(string(handlerRequest.BodyParam)).To(ContainSubstring("7643696123382648115"))
			Expect(string(handlerRequest.BodyParam)).To(ContainSubstring("1750035600002"))
		})

		It("should treat explicit null body_param as empty (no body forwarded)", func() {
			arguments := json.RawMessage(`{
				"body_param": null
			}`)

			var handlerRequest HandlerRequest
			decoder := json.NewDecoder(bytes.NewReader(arguments))
			decoder.UseNumber()
			err := decoder.Decode(&handlerRequest)
			Expect(err).NotTo(HaveOccurred())

			// json.RawMessage decodes JSON null as the literal bytes "null"
			// but setHandlerRequestParams should skip it (preserve old behavior)
			Expect(string(handlerRequest.BodyParam)).To(Equal("null"))
			Expect(
				len(handlerRequest.BodyParam) > 0 && string(handlerRequest.BodyParam) != "null",
			).To(
				BeFalse(),
			)
		})
	})
})

func callTestToolHandler(
	upstream string,
	rawResponseEnabled bool,
	arguments ...json.RawMessage,
) *mcp.CallToolResult {
	return callTestToolHandlerWithContext(testToolCallContext(), upstream, rawResponseEnabled, arguments...)
}

func callTestToolHandlerWithContext(
	ctx context.Context,
	upstream string,
	rawResponseEnabled bool,
	arguments ...json.RawMessage,
) *mcp.CallToolResult {
	upstreamURL, err := url.Parse(upstream)
	Expect(err).NotTo(HaveOccurred())

	sharedTransportOnce = sync.Once{}
	sharedTransport = nil
	InitSharedTransport(config.Transport{
		MaxIdleConns:          10,
		MaxIdleConnsPerHost:   10,
		IdleConnTimeoutSecond: 30,
	})

	toolConfig := &ToolConfig{
		Name:   "list_items",
		Method: http.MethodGet,
		Host:   upstreamURL.Host,
		Schema: upstreamURL.Scheme,
		Url:    "/",
	}
	handler := genToolHandler(toolConfig, "test-server", func() bool {
		return rawResponseEnabled
	})
	toolArguments := json.RawMessage(`{}`)
	if len(arguments) > 0 {
		toolArguments = arguments[0]
	}
	result, err := handler(ctx, &mcp.CallToolRequest{
		Params: &mcp.CallToolParamsRaw{
			Name:      "list_items",
			Arguments: toolArguments,
		},
	})
	Expect(err).NotTo(HaveOccurred())
	return result
}

func testToolCallContext() context.Context {
	config.G = &config.Config{
		McpServer: config.McpServer{
			InnerJwtExpireTime: 5 * time.Minute,
		},
	}

	privateKey, err := rsa.GenerateKey(rand.Reader, 2048)
	Expect(err).NotTo(HaveOccurred())
	privateKeyPEM := pem.EncodeToMemory(&pem.Block{
		Type:  "RSA PRIVATE KEY",
		Bytes: x509.MarshalPKCS1PrivateKey(privateKey),
	})

	ctx := context.Background()
	ctx = context.WithValue(ctx, constant.BkGatewayJWTClaims, &util.JWTClaimsForLazySigning{
		AppCode:      "test-app",
		AppVerified:  true,
		Username:     "test-user",
		UserVerified: true,
		Issuer:       "test-issuer",
		Audience:     []string{"test-audience"},
	})
	ctx = context.WithValue(ctx, constant.BkGatewayPrivateKey, privateKeyPEM)
	ctx = context.WithValue(ctx, constant.MCPServerID, 123)
	ctx = context.WithValue(ctx, constant.MCPServerName, "test-server")
	ctx = context.WithValue(ctx, constant.GatewayID, 456)
	ctx = context.WithValue(ctx, constant.GatewayName, "test-gateway")
	ctx = context.WithValue(ctx, constant.BkAppCode, "test-app")
	ctx = context.WithValue(ctx, constant.BkUsername, "test-user")
	ctx = context.WithValue(ctx, constant.RequestID, "test-request-id")
	ctx = context.WithValue(ctx, constant.XRequestID, "test-x-request-id")
	ctx = context.WithValue(ctx, constant.ClientIP, "127.0.0.1")
	ctx = context.WithValue(ctx, constant.ClientID, "test-client")
	return ctx
}

type rejectingHeaderRequest struct {
	runtime.ClientRequest
	err error
}

func (r rejectingHeaderRequest) SetHeaderParam(_ string, _ ...string) error {
	return r.err
}

type recordingClientRequest struct {
	headers    http.Header
	query      url.Values
	pathParams map[string]string
	bodyParam  any
	timeout    time.Duration
}

func newRecordingClientRequest() *recordingClientRequest {
	return &recordingClientRequest{
		headers:    http.Header{},
		query:      url.Values{},
		pathParams: map[string]string{},
	}
}

var _ runtime.ClientRequest = (*recordingClientRequest)(nil)

func (r *recordingClientRequest) SetHeaderParam(name string, values ...string) error {
	r.headers.Del(name)
	for _, value := range values {
		r.headers.Add(name, value)
	}
	return nil
}

func (r *recordingClientRequest) GetHeaderParams() http.Header {
	return r.headers.Clone()
}

func (r *recordingClientRequest) SetQueryParam(name string, values ...string) error {
	r.query[name] = values
	return nil
}

func (r *recordingClientRequest) SetFormParam(string, ...string) error {
	return nil
}

func (r *recordingClientRequest) SetPathParam(name, value string) error {
	r.pathParams[name] = value
	return nil
}

func (r *recordingClientRequest) GetQueryParams() url.Values {
	return r.query
}

func (r *recordingClientRequest) SetFileParam(string, ...runtime.NamedReadCloser) error {
	return nil
}

func (r *recordingClientRequest) SetBodyParam(body any) error {
	r.bodyParam = body
	return nil
}

func (r *recordingClientRequest) SetTimeout(timeout time.Duration) error {
	r.timeout = timeout
	return nil
}

func (r *recordingClientRequest) GetMethod() string {
	return ""
}

func (r *recordingClientRequest) GetPath() string {
	return ""
}

func (r *recordingClientRequest) GetBody() []byte {
	return nil
}

func (r *recordingClientRequest) GetBodyParam() any {
	return r.bodyParam
}

func (r *recordingClientRequest) GetFileParam() map[string][]runtime.NamedReadCloser {
	return nil
}
