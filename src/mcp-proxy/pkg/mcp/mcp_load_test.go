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

package mcp_test

import (
	"context"
	"encoding/json"
	"errors"
	"net/http/httptest"
	"reflect"
	"strings"
	"time"

	"github.com/TencentBlueKing/gopkg/cache"
	"github.com/TencentBlueKing/gopkg/cache/memory"
	"github.com/getkin/kin-openapi/openapi3"
	"github.com/modelcontextprotocol/go-sdk/jsonrpc"
	sdkmcp "github.com/modelcontextprotocol/go-sdk/mcp"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
	"gorm.io/gorm"

	"mcp_proxy/pkg/cacheimpls"
	"mcp_proxy/pkg/config"
	"mcp_proxy/pkg/constant"
	"mcp_proxy/pkg/entity/model"
	"mcp_proxy/pkg/infra/proxy"
	mcppkg "mcp_proxy/pkg/mcp"
)

var _ = Describe("MCP Load Functions", func() {
	var (
		mcpProxy    *proxy.MCPProxy
		ctx         context.Context
		openapiSpec *openapi3.T
	)

	BeforeEach(func() {
		mcpProxy = proxy.NewMCPProxy("", "")
		ctx = context.Background()
		openapiSpec = &openapi3.T{
			OpenAPI: "3.0.0",
			Info:    &openapi3.Info{Title: "Test API", Version: "1.0.0"},
			Servers: []*openapi3.Server{{URL: "https://api.example.com"}},
			Paths:   &openapi3.Paths{},
		}
		pathItem := &openapi3.PathItem{
			Get: &openapi3.Operation{
				OperationID: "getUsers",
				Summary:     "Get users",
				Responses:   &openapi3.Responses{},
			},
			Post: &openapi3.Operation{
				OperationID: "createUser",
				Summary:     "Create user",
				Responses:   &openapi3.Responses{},
			},
		}
		openapiSpec.Paths.Set("/users", pathItem)
	})

	Describe("openapi spec loading", func() {
		It("should load OpenAPI 3.1 schema with numeric exclusive minimum", func() {
			spec, err := mcppkg.LoadOpenAPISpecForTest(`{
					"openapi": "3.1.0",
					"info": {"title": "Test API", "version": "1.0.0"},
					"servers": [{"url": "https://api.example.com"}],
					"paths": {
						"/qrcode/json": {
							"post": {
								"operationId": "qrcode_post_qrcode_json_post",
								"requestBody": {
									"required": true,
									"content": {
										"application/json": {
											"schema": {
												"type": "object",
												"properties": {
													"box_size": {
														"type": "integer",
														"exclusiveMinimum": 0
													}
												}
											}
										}
									}
								},
								"responses": {
									"200": {
										"description": "OK"
									}
								}
							}
						}
					}
				}`)

			Expect(err).NotTo(HaveOccurred())
			Expect(mcppkg.GetOpenAPISpecVersionForTest(spec)).To(Equal("3.1.0"))
		})

		It("should report unknown version for nil spec", func() {
			Expect(mcppkg.GetOpenAPISpecVersionForTest(nil)).To(Equal("unknown"))
		})
	})

	Describe("checkNeedLoad", func() {
		It("should return true when server does not exist in proxy", func() {
			server := &model.MCPServer{Name: "new-server"}
			release := &model.Release{ResourceVersionID: 1}

			needLoad := mcppkg.CheckNeedLoadForTest(mcpProxy, server, release)
			Expect(needLoad).To(BeTrue())
		})

		It("should return true when resource version changed", func() {
			// Add an existing server with version 1
			err := mcpProxy.AddMCPServerFromOpenAPISpec(
				"test-server", "",
				1,
				openapiSpec,
				[]string{"getUsers"},
				nil,
				constant.MCPServerProtocolTypeSSE,
				false,
			)
			Expect(err).NotTo(HaveOccurred())

			server := &model.MCPServer{
				Name:         "test-server",
				ProtocolType: constant.MCPServerProtocolTypeSSE,
			}
			release := &model.Release{ResourceVersionID: 2} // Different version

			needLoad := mcppkg.CheckNeedLoadForTest(mcpProxy, server, release)
			Expect(needLoad).To(BeTrue())
		})

		It("should return false when version unchanged and all tools present", func() {
			err := mcpProxy.AddMCPServerFromOpenAPISpec(
				"test-server", "",
				1,
				openapiSpec,
				[]string{"getUsers"},
				nil,
				constant.MCPServerProtocolTypeSSE,
				false,
			)
			Expect(err).NotTo(HaveOccurred())

			server := &model.MCPServer{
				Name:          "test-server",
				ResourceNames: model.ArrayString{"getUsers"},
				ProtocolType:  constant.MCPServerProtocolTypeSSE,
			}
			release := &model.Release{ResourceVersionID: 1} // Same version

			needLoad := mcppkg.CheckNeedLoadForTest(mcpProxy, server, release)
			Expect(needLoad).To(BeFalse())
		})

		It("should return true when new tool is added (resource_names changed)", func() {
			err := mcpProxy.AddMCPServerFromOpenAPISpec(
				"test-server", "",
				1,
				openapiSpec,
				[]string{"getUsers"},
				nil,
				constant.MCPServerProtocolTypeSSE,
				false,
			)
			Expect(err).NotTo(HaveOccurred())

			server := &model.MCPServer{
				Name:          "test-server",
				ResourceNames: model.ArrayString{"getUsers", "createUser"}, // New tool added
				ProtocolType:  constant.MCPServerProtocolTypeSSE,
			}
			release := &model.Release{ResourceVersionID: 1} // Same version

			needLoad := mcppkg.CheckNeedLoadForTest(mcpProxy, server, release)
			Expect(needLoad).To(BeTrue())
		})

		It("should return true when protocol type changed", func() {
			err := mcpProxy.AddMCPServerFromOpenAPISpec(
				"test-server", "",
				1,
				openapiSpec,
				[]string{"getUsers"},
				nil,
				constant.MCPServerProtocolTypeSSE,
				false,
			)
			Expect(err).NotTo(HaveOccurred())

			server := &model.MCPServer{
				Name:         "test-server",
				ProtocolType: constant.MCPServerProtocolTypeStreamableHTTP, // Changed protocol
			}
			release := &model.Release{ResourceVersionID: 1}

			needLoad := mcppkg.CheckNeedLoadForTest(mcpProxy, server, release)
			Expect(needLoad).To(BeTrue())
		})

		It("should return true when raw_response_enabled changed", func() {
			err := mcpProxy.AddMCPServerFromOpenAPISpec(
				"test-server", "", 1, openapiSpec, []string{"getUsers"}, nil,
				constant.MCPServerProtocolTypeSSE, false,
			)
			Expect(err).NotTo(HaveOccurred())

			server := &model.MCPServer{
				Name:               "test-server",
				ProtocolType:       constant.MCPServerProtocolTypeSSE,
				RawResponseEnabled: true, // Changed raw_response_enabled
			}
			release := &model.Release{ResourceVersionID: 1}

			needLoad := mcppkg.CheckNeedLoadForTest(mcpProxy, server, release)
			Expect(needLoad).To(BeTrue())
		})
	})

	Describe("reload panic reporting", func() {
		It("should include stack and sentry context", func() {
			stack, tags, extra, err := mcppkg.BuildReloadPanicReportForTest(
				"prefetch",
				"bad-server",
				"boom",
			)

			Expect(err).To(MatchError(ContainSubstring("prefetch panic: boom")))
			Expect(stack).To(ContainSubstring("goroutine"))
			Expect(tags).To(HaveKeyWithValue("mcp_server_name", "bad-server"))
			Expect(tags).To(HaveKeyWithValue("phase", "prefetch"))
			Expect(extra).To(HaveKeyWithValue("panic", "boom"))
			Expect(extra).To(HaveKeyWithValue("stacktrace", stack))
		})
	})

	connectClient := func(server *proxy.MCPServer) (context.Context, *sdkmcp.ClientSession) {
		GinkgoHelper()
		callCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
		DeferCleanup(cancel)
		serverTransport, clientTransport := sdkmcp.NewInMemoryTransports()
		serverSession, err := server.GetServer().Connect(callCtx, serverTransport, nil)
		Expect(err).NotTo(HaveOccurred())
		DeferCleanup(func() { _ = serverSession.Close() })
		client := sdkmcp.NewClient(&sdkmcp.Implementation{Name: "test", Version: "1"}, nil)
		session, err := client.Connect(callCtx, clientTransport, nil)
		Expect(err).NotTo(HaveOccurred())
		DeferCleanup(func() { _ = session.Close() })
		return callCtx, session
	}

	DescribeTable("starts with no tools for an empty selection", func(protocol string) {
		previousPromptCache := cacheimpls.GetMCPServerPromptCache()
		cacheimpls.SetMCPServerPromptCache(memory.NewCache(
			"mockPromptCache", func(context.Context, cache.Key) (any, error) {
				return &model.MCPServerExtend{
					Type:    model.MCPServerExtendTypePrompts,
					Content: `[{"code":"intro","content":"Welcome"}]`,
				}, nil
			}, time.Minute, nil,
		))
		DeferCleanup(func() { cacheimpls.SetMCPServerPromptCache(previousPromptCache) })

		definition := &model.MCPServer{ID: 1, Name: "test-server", ProtocolType: protocol}
		release := &model.Release{ResourceVersionID: 1}
		conf := mcppkg.NewConfigWithOpenAPISpec(1, openapiSpec)
		first := mcppkg.NewServerLoadResult(definition, release, conf, nil, false, true, true)
		mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, []*mcppkg.ServerLoadResult{first})
		server := mcpProxy.GetMCPServer(definition.Name)
		Expect(server).NotTo(BeNil())
		Expect(server.GetPromptNames()).To(ConsistOf("intro"))

		callCtx, session := connectClient(server)
		listed, err := session.ListTools(callCtx, nil)
		Expect(err).NotTo(HaveOccurred())
		Expect(listed.Tools).To(BeEmpty())

		definition.ResourceNames = model.ArrayString{"getUsers@list_users"}
		Expect(mcppkg.CheckNeedLoadOpenAPISpecForTest(mcpProxy, definition, release)).To(BeTrue())
		refresh := mcppkg.NewServerLoadResult(definition, release, conf, nil, false, false, true)
		mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, []*mcppkg.ServerLoadResult{refresh})
		listed, err = session.ListTools(callCtx, nil)
		Expect(err).NotTo(HaveOccurred())
		Expect(listed.Tools).To(HaveLen(1))
		Expect(listed.Tools[0].Name).To(Equal("list_users"))
	},
		Entry("SSE", constant.MCPServerProtocolTypeSSE),
		Entry("Streamable HTTP", constant.MCPServerProtocolTypeStreamableHTTP),
	)

	DescribeTable(
		"reconciles tool selections on the same version",
		func(protocol string, selected model.ArrayString) {
			previousPromptCache := cacheimpls.GetMCPServerPromptCache()
			cacheimpls.SetMCPServerPromptCache(memory.NewCache(
				"mockPromptCache", func(context.Context, cache.Key) (any, error) {
					return nil, gorm.ErrRecordNotFound
				}, time.Minute, nil,
			))
			DeferCleanup(func() { cacheimpls.SetMCPServerPromptCache(previousPromptCache) })
			Expect(mcpProxy.AddMCPServerFromOpenAPISpec(
				"test-server", "", 1, openapiSpec, []string{"getUsers", "createUser"},
				map[string]string{"getUsers": "list_users", "createUser": "add_user"}, protocol, false,
			)).To(Succeed())
			server := mcpProxy.GetMCPServer("test-server")
			calls := map[string]int{}
			for _, name := range []string{"list_users", "add_user"} {
				server.AddTool(&sdkmcp.Tool{Name: name, InputSchema: map[string]any{"type": "object"}},
					func(context.Context, *sdkmcp.CallToolRequest) (*sdkmcp.CallToolResult, error) {
						calls[name]++
						return &sdkmcp.CallToolResult{
							Content: []sdkmcp.Content{&sdkmcp.TextContent{Text: "ok"}},
						}, nil
					})
			}
			callCtx, session := connectClient(server)
			before, err := session.ListTools(callCtx, nil)
			Expect(err).NotTo(HaveOccurred())
			Expect(before.Tools).To(HaveLen(2))
			for _, name := range []string{"list_users", "add_user"} {
				result, callErr := session.CallTool(callCtx, &sdkmcp.CallToolParams{Name: name})
				Expect(callErr).NotTo(HaveOccurred())
				Expect(result.IsError).To(BeFalse())
			}
			definition := &model.MCPServer{
				ID: 1, Name: "test-server", ResourceNames: selected, ProtocolType: protocol,
			}
			release := &model.Release{ResourceVersionID: 1}
			changed := mcppkg.CheckNeedLoadForTest(mcpProxy, definition, release)
			Expect(changed).To(BeTrue())
			Expect(mcppkg.CheckNeedLoadOpenAPISpecForTest(mcpProxy, definition, release)).To(BeFalse())
			// A deletion-only change must succeed without fetching another OpenAPI spec.
			refresh := mcppkg.NewServerLoadResult(definition, release, nil, nil, !changed, false, changed)
			stats, _ := mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, []*mcppkg.ServerLoadResult{refresh})
			_, updated, skipped, failures := mcppkg.GetLoadStatsValues(stats)
			Expect(updated).To(Equal(1))
			Expect(skipped).To(BeZero())
			Expect(failures).To(BeZero())
			Expect(mcpProxy.GetMCPServer(definition.Name)).To(BeIdenticalTo(server))
			listed, err := session.ListTools(callCtx, nil)
			Expect(err).NotTo(HaveOccurred())
			Expect(listed.Tools).To(HaveLen(len(selected)))
			Expect(server.GetTools()).To(ConsistOf(definition.GetToolNames()))
			if len(selected) > 0 {
				Expect(listed.Tools[0].Name).To(Equal("list_users"))
				result, callErr := session.CallTool(callCtx, &sdkmcp.CallToolParams{Name: "list_users"})
				Expect(callErr).NotTo(HaveOccurred())
				Expect(result.IsError).To(BeFalse())
				Expect(calls["list_users"]).To(Equal(2))
			}
			removed := []string{"add_user"}
			if len(selected) == 0 {
				removed = append(removed, "list_users")
			}
			for _, name := range removed {
				_, callErr := session.CallTool(callCtx, &sdkmcp.CallToolParams{Name: name})
				Expect(callErr).To(HaveOccurred())
				Expect(calls[name]).To(Equal(1))
			}
			Expect(mcppkg.CheckNeedLoadForTest(mcpProxy, definition, release)).To(BeFalse())
		},
		Entry("SSE subset", constant.MCPServerProtocolTypeSSE, model.ArrayString{"getUsers@list_users"}),
		Entry("SSE empty", constant.MCPServerProtocolTypeSSE, model.ArrayString{}),
		Entry("Streamable HTTP subset", constant.MCPServerProtocolTypeStreamableHTTP,
			model.ArrayString{"getUsers@list_users"}),
		Entry("Streamable HTTP empty", constant.MCPServerProtocolTypeStreamableHTTP, model.ArrayString{}),
	)

	Describe("cleanupAllMCPServers", func() {
		It("should remove all MCP servers from proxy", func() {
			// Add two servers
			err := mcpProxy.AddMCPServerFromOpenAPISpec(
				"server-1", "",
				1,
				openapiSpec,
				[]string{"getUsers"},
				nil,
				constant.MCPServerProtocolTypeSSE,
				false,
			)
			Expect(err).NotTo(HaveOccurred())
			err = mcpProxy.AddMCPServerFromOpenAPISpec(
				"server-2", "",
				1,
				openapiSpec,
				[]string{"getUsers"},
				nil,
				constant.MCPServerProtocolTypeSSE,
				false,
			)
			Expect(err).NotTo(HaveOccurred())
			mcpProxy.Run(ctx)

			Expect(mcpProxy.GetActiveMCPServerNames()).To(HaveLen(2))

			mcppkg.CleanupAllMCPServersForTest(ctx, mcpProxy)

			Expect(mcpProxy.IsMCPServerExist("server-1")).To(BeFalse())
			Expect(mcpProxy.IsMCPServerExist("server-2")).To(BeFalse())
		})

		It("should not panic when no servers exist", func() {
			Expect(func() {
				mcppkg.CleanupAllMCPServersForTest(ctx, mcpProxy)
			}).NotTo(Panic())
		})
	})

	Describe("cleanupStaleMCPServers", func() {
		It("should delete servers not in active set", func() {
			err := mcpProxy.AddMCPServerFromOpenAPISpec(
				"server-1", "",
				1,
				openapiSpec,
				[]string{"getUsers"},
				nil,
				constant.MCPServerProtocolTypeSSE,
				false,
			)
			Expect(err).NotTo(HaveOccurred())
			err = mcpProxy.AddMCPServerFromOpenAPISpec(
				"server-2", "",
				1,
				openapiSpec,
				[]string{"getUsers"},
				nil,
				constant.MCPServerProtocolTypeSSE,
				false,
			)
			Expect(err).NotTo(HaveOccurred())
			mcpProxy.Run(ctx)

			// Only server-1 is active
			activeServers := map[string]struct{}{
				"server-1": {},
			}

			deletedCount := mcppkg.CleanupStaleMCPServersForTest(ctx, mcpProxy, activeServers)

			Expect(deletedCount).To(Equal(1))
			Expect(mcpProxy.IsMCPServerExist("server-1")).To(BeTrue())
			Expect(mcpProxy.IsMCPServerExist("server-2")).To(BeFalse())
		})

		It("should return 0 when all servers are active", func() {
			err := mcpProxy.AddMCPServerFromOpenAPISpec(
				"server-1", "",
				1,
				openapiSpec,
				[]string{"getUsers"},
				nil,
				constant.MCPServerProtocolTypeSSE,
				false,
			)
			Expect(err).NotTo(HaveOccurred())
			mcpProxy.Run(ctx)

			activeServers := map[string]struct{}{
				"server-1": {},
			}

			deletedCount := mcppkg.CleanupStaleMCPServersForTest(ctx, mcpProxy, activeServers)
			Expect(deletedCount).To(Equal(0))
		})

		It("should return 0 when no servers exist", func() {
			activeServers := map[string]struct{}{}
			deletedCount := mcppkg.CleanupStaleMCPServersForTest(ctx, mcpProxy, activeServers)
			Expect(deletedCount).To(Equal(0))
		})
	})

	Describe("prefetchServerConfigs", func() {
		It("should record panic as a server load error", func() {
			previousMaxConcurrentPrefetch := config.G.McpServer.MaxConcurrentPrefetch
			config.G.McpServer.MaxConcurrentPrefetch = 1
			DeferCleanup(func() {
				config.G.McpServer.MaxConcurrentPrefetch = previousMaxConcurrentPrefetch
			})

			results := mcppkg.PrefetchServerConfigsForTest(ctx, mcpProxy, []*model.MCPServer{nil})

			Expect(results).To(HaveLen(1))
			Expect(mcppkg.GetServerLoadResultError(results[0])).To(HaveOccurred())
		})
	})

	It("should flag native SDK support for server descriptions", func() {
		_, supported := reflect.TypeFor[sdkmcp.Implementation]().FieldByName("Description")
		Expect(supported).To(
			BeFalse(),
			"go-sdk now has Implementation.Description; revisit withServerDescription and preserve description refresh",
		)
	})

	DescribeTable("publishes the current server description on initialize", func(protocol string) {
		previousPromptCache := cacheimpls.GetMCPServerPromptCache()
		cacheimpls.SetMCPServerPromptCache(memory.NewCache(
			"mockPromptCache", func(context.Context, cache.Key) (any, error) {
				return nil, gorm.ErrRecordNotFound
			}, time.Minute, nil,
		))
		DeferCleanup(func() { cacheimpls.SetMCPServerPromptCache(previousPromptCache) })

		atLimit := strings.Repeat("网", 2047) + "关"
		initialDescription := atLimit + "工具"
		release := &model.Release{ResourceVersionID: 42}
		definition := &model.MCPServer{
			ID:            1,
			Name:          "server-with-description",
			Description:   initialDescription,
			ResourceNames: model.ArrayString{"getUsers"},
			ProtocolType:  protocol,
		}
		initial := mcppkg.NewServerLoadResult(
			definition, release, mcppkg.NewConfigWithOpenAPISpec(42, openapiSpec), nil, false, true, true,
		)
		mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, []*mcppkg.ServerLoadResult{initial})

		server := mcpProxy.GetMCPServer(definition.Name)
		Expect(server).NotTo(BeNil())
		handler := server.HandleSSE()
		if protocol == constant.MCPServerProtocolTypeStreamableHTTP {
			handler = server.HandleMCP()
		}
		httpServer := httptest.NewServer(handler)
		DeferCleanup(httpServer.Close)

		initialize := func() map[string]string {
			initCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
			defer cancel()
			var transport sdkmcp.Transport = &sdkmcp.SSEClientTransport{Endpoint: httpServer.URL}
			if protocol == constant.MCPServerProtocolTypeStreamableHTTP {
				transport = &sdkmcp.StreamableClientTransport{
					Endpoint:             httpServer.URL,
					DisableStandaloneSSE: true,
				}
			}
			conn, err := transport.Connect(initCtx)
			Expect(err).NotTo(HaveOccurred())
			defer func() { _ = conn.Close() }()
			request, err := jsonrpc.DecodeMessage([]byte(`{
				"jsonrpc":"2.0","id":1,"method":"initialize",
				"params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}
			}`))
			Expect(err).NotTo(HaveOccurred())
			Expect(conn.Write(initCtx, request)).To(Succeed())
			message, err := conn.Read(initCtx)
			Expect(err).NotTo(HaveOccurred())
			response, ok := message.(*jsonrpc.Response)
			Expect(ok).To(BeTrue())
			Expect(response.Error).To(BeNil())
			var result struct {
				ProtocolVersion string            `json:"protocolVersion"`
				Capabilities    map[string]any    `json:"capabilities"`
				ServerInfo      map[string]string `json:"serverInfo"`
			}
			Expect(json.Unmarshal(response.Result, &result)).To(Succeed())
			Expect(result.ProtocolVersion).To(Equal("2025-11-25"))
			Expect(result.Capabilities).To(HaveKey("tools"))
			Expect(result.ServerInfo).To(HaveKeyWithValue("name", definition.Name))
			Expect(result.ServerInfo).To(HaveKeyWithValue("version", "42"))
			return result.ServerInfo
		}

		Expect(initialize()).To(HaveKeyWithValue("description", atLimit))
		Expect(definition.Description).To(Equal(initialDescription))

		asciiAtLimit := strings.Repeat("a", 2048)
		for _, example := range []struct {
			name        string
			description string
			want        string
		}{
			{name: "short Chinese description", description: "更新后的描述", want: "更新后的描述"},
			{name: "exactly 2048 Chinese characters", description: atLimit, want: atLimit},
			{name: "overlong Chinese description", description: atLimit + "工具", want: atLimit},
			{name: "very long ASCII description", description: strings.Repeat(asciiAtLimit, 32), want: asciiAtLimit},
			{name: "cleared description"},
		} {
			By(example.name)
			definition.Description = example.description
			Expect(mcppkg.CheckNeedLoadForTest(mcpProxy, definition, release)).To(BeFalse())
			refresh := mcppkg.NewServerLoadResult(definition, release, nil, nil, true, false, false)
			mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, []*mcppkg.ServerLoadResult{refresh})
			Expect(mcpProxy.GetMCPServer(definition.Name)).To(BeIdenticalTo(server))

			info := initialize()
			if example.want == "" {
				Expect(info).NotTo(HaveKey("description"))
			} else {
				Expect(info["description"]).To(Equal(example.want))
			}
			Expect(definition.Description).To(Equal(example.description))
		}
	},
		Entry("SSE", constant.MCPServerProtocolTypeSSE),
		Entry("Streamable HTTP", constant.MCPServerProtocolTypeStreamableHTTP),
	)

	Describe("applyServerChanges", func() {
		It("should count errors for failed results", func() {
			r := mcppkg.NewServerLoadResult(
				&model.MCPServer{Name: "fail-server"},
				nil,
				nil,
				errors.New("load failed"),
				false,
				false,
				false,
			)
			results := []*mcppkg.ServerLoadResult{r}

			stats, activeServers := mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, results)
			added, updated, skipped, errCount := mcppkg.GetLoadStatsValues(stats)

			Expect(errCount).To(Equal(1))
			Expect(added).To(Equal(0))
			Expect(updated).To(Equal(0))
			Expect(skipped).To(Equal(0))
			Expect(activeServers).To(HaveKey("fail-server"))
		})

		It("should track all servers as active even with errors", func() {
			r1 := mcppkg.NewServerLoadResult(
				&model.MCPServer{Name: "server-a"},
				nil, nil,
				errors.New("error"),
				false, false, false,
			)
			r2 := mcppkg.NewServerLoadResult(
				&model.MCPServer{Name: "server-b"},
				nil, nil,
				errors.New("error"),
				false, false, false,
			)
			results := []*mcppkg.ServerLoadResult{r1, r2}

			_, activeServers := mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, results)

			Expect(activeServers).To(HaveLen(2))
			Expect(activeServers).To(HaveKey("server-a"))
			Expect(activeServers).To(HaveKey("server-b"))
		})

		It("should count multiple errors correctly", func() {
			r1 := mcppkg.NewServerLoadResult(
				&model.MCPServer{Name: "fail-1"},
				nil, nil,
				errors.New("error 1"),
				false, false, false,
			)
			r2 := mcppkg.NewServerLoadResult(
				&model.MCPServer{Name: "fail-2"},
				nil, nil,
				errors.New("error 2"),
				false, false, false,
			)
			r3 := mcppkg.NewServerLoadResult(
				&model.MCPServer{Name: "fail-3"},
				nil, nil,
				errors.New("error 3"),
				false, false, false,
			)
			results := []*mcppkg.ServerLoadResult{r1, r2, r3}

			stats, _ := mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, results)
			_, _, _, errCount := mcppkg.GetLoadStatsValues(stats)

			Expect(errCount).To(Equal(3))
		})

		It("should count nil-server apply results as errors and continue later servers", func() {
			previousPromptCache := cacheimpls.GetMCPServerPromptCache()
			retrieveFunc := func(ctx context.Context, key cache.Key) (any, error) {
				return nil, gorm.ErrRecordNotFound
			}
			cacheimpls.SetMCPServerPromptCache(
				memory.NewCache("mockPromptCache", retrieveFunc, time.Minute, nil),
			)
			DeferCleanup(func() {
				cacheimpls.SetMCPServerPromptCache(previousPromptCache)
			})

			goodSpec := &openapi3.T{
				OpenAPI: "3.0.0",
				Info:    &openapi3.Info{Title: "Good API", Version: "1.0.0"},
				Servers: []*openapi3.Server{{URL: "https://good.example.com"}},
				Paths:   &openapi3.Paths{},
			}
			goodSpec.Paths.Set("/good", &openapi3.PathItem{
				Get: &openapi3.Operation{
					OperationID: "goodTool",
					Responses:   &openapi3.Responses{},
				},
			})

			results := []*mcppkg.ServerLoadResult{
				mcppkg.NewServerLoadResult(
					nil,
					nil,
					nil,
					errors.New("prefetch panic"),
					false,
					false,
					false,
				),
				mcppkg.NewServerLoadResult(
					&model.MCPServer{
						ID:            2,
						Name:          "good-server",
						ResourceNames: model.ArrayString{"goodTool"},
						ProtocolType:  constant.MCPServerProtocolTypeSSE,
					},
					nil,
					mcppkg.NewConfigWithOpenAPISpec(1, goodSpec),
					nil,
					false,
					true,
					true,
				),
			}

			var stats *mcppkg.LoadStats
			var activeServers map[string]struct{}
			Expect(func() {
				stats, activeServers = mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, results)
			}).NotTo(Panic())

			added, updated, skipped, errCount := mcppkg.GetLoadStatsValues(stats)
			Expect(added).To(Equal(1))
			Expect(updated).To(Equal(0))
			Expect(skipped).To(Equal(0))
			Expect(errCount).To(Equal(1))
			Expect(activeServers).To(HaveKey("good-server"))
			Expect(mcpProxy.IsMCPServerExist("good-server")).To(BeTrue())
		})

		It("should keep existing tools when an update panics before applying the new spec", func() {
			initialSpec := &openapi3.T{
				OpenAPI: "3.0.0",
				Info:    &openapi3.Info{Title: "Initial API", Version: "1.0.0"},
				Servers: []*openapi3.Server{{URL: "https://initial.example.com"}},
				Paths:   &openapi3.Paths{},
			}
			initialSpec.Paths.Set("/keep", &openapi3.PathItem{
				Get: &openapi3.Operation{
					OperationID: "keepTool",
					Responses:   &openapi3.Responses{},
				},
			})
			initialSpec.Paths.Set("/remove", &openapi3.PathItem{
				Get: &openapi3.Operation{
					OperationID: "removeTool",
					Responses:   &openapi3.Responses{},
				},
			})
			err := mcpProxy.AddMCPServerFromOpenAPISpec(
				"bad-server", "",
				1,
				initialSpec,
				[]string{"keepTool", "removeTool"},
				nil,
				constant.MCPServerProtocolTypeSSE,
				false,
			)
			Expect(err).NotTo(HaveOccurred())

			badSpec := &openapi3.T{
				OpenAPI: "3.0.0",
				Info:    &openapi3.Info{Title: "Bad API", Version: "1.0.0"},
				Paths:   &openapi3.Paths{},
			}
			badSpec.Paths.Set("/keep", &openapi3.PathItem{
				Get: &openapi3.Operation{
					OperationID: "keepTool",
					Responses:   &openapi3.Responses{},
				},
			})
			results := []*mcppkg.ServerLoadResult{
				mcppkg.NewServerLoadResult(
					&model.MCPServer{
						ID:            1,
						Name:          "bad-server",
						ResourceNames: model.ArrayString{"keepTool"},
						ProtocolType:  constant.MCPServerProtocolTypeSSE,
					},
					nil,
					mcppkg.NewConfigWithOpenAPISpec(2, badSpec),
					nil,
					false,
					false,
					true,
				),
			}

			var stats *mcppkg.LoadStats
			Expect(func() {
				stats, _ = mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, results)
			}).NotTo(Panic())

			_, updated, skipped, errCount := mcppkg.GetLoadStatsValues(stats)
			Expect(updated).To(Equal(0))
			Expect(skipped).To(Equal(0))
			Expect(errCount).To(Equal(1))
			Expect(
				mcpProxy.GetMCPServer("bad-server").GetTools(),
			).To(
				ContainElements("keepTool", "removeTool"),
			)
		})

		It("should count update failures as errors", func() {
			results := []*mcppkg.ServerLoadResult{
				mcppkg.NewServerLoadResult(
					&model.MCPServer{
						ID:           1,
						Name:         "missing-server",
						ProtocolType: constant.MCPServerProtocolTypeSSE,
					},
					nil,
					nil,
					nil,
					false,
					false,
					true,
				),
			}

			stats, _ := mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, results)

			added, updated, skipped, errCount := mcppkg.GetLoadStatsValues(stats)
			Expect(added).To(Equal(0))
			Expect(updated).To(Equal(0))
			Expect(skipped).To(Equal(0))
			Expect(errCount).To(Equal(1))
		})

		It("should isolate panic from one server and continue applying later servers", func() {
			previousPromptCache := cacheimpls.GetMCPServerPromptCache()
			retrieveFunc := func(ctx context.Context, key cache.Key) (any, error) {
				return nil, gorm.ErrRecordNotFound
			}
			cacheimpls.SetMCPServerPromptCache(
				memory.NewCache("mockPromptCache", retrieveFunc, time.Minute, nil),
			)
			DeferCleanup(func() {
				cacheimpls.SetMCPServerPromptCache(previousPromptCache)
			})

			badSpec := &openapi3.T{
				OpenAPI: "3.0.0",
				Info:    &openapi3.Info{Title: "Bad API", Version: "1.0.0"},
				Paths:   &openapi3.Paths{},
			}
			badSpec.Paths.Set("/bad", &openapi3.PathItem{
				Get: &openapi3.Operation{
					OperationID: "badTool",
					Responses:   &openapi3.Responses{},
				},
			})

			goodSpec := &openapi3.T{
				OpenAPI: "3.0.0",
				Info:    &openapi3.Info{Title: "Good API", Version: "1.0.0"},
				Servers: []*openapi3.Server{{URL: "https://good.example.com"}},
				Paths:   &openapi3.Paths{},
			}
			goodSpec.Paths.Set("/good", &openapi3.PathItem{
				Get: &openapi3.Operation{
					OperationID: "goodTool",
					Responses:   &openapi3.Responses{},
				},
			})

			results := []*mcppkg.ServerLoadResult{
				mcppkg.NewServerLoadResult(
					&model.MCPServer{
						ID:            1,
						Name:          "bad-server",
						ResourceNames: model.ArrayString{"badTool"},
						ProtocolType:  constant.MCPServerProtocolTypeSSE,
					},
					nil,
					mcppkg.NewConfigWithOpenAPISpec(1, badSpec),
					nil,
					false,
					true,
					true,
				),
				mcppkg.NewServerLoadResult(
					&model.MCPServer{
						ID:            2,
						Name:          "good-server",
						ResourceNames: model.ArrayString{"goodTool"},
						ProtocolType:  constant.MCPServerProtocolTypeSSE,
					},
					nil,
					mcppkg.NewConfigWithOpenAPISpec(1, goodSpec),
					nil,
					false,
					true,
					true,
				),
			}

			var stats *mcppkg.LoadStats
			var activeServers map[string]struct{}
			Expect(func() {
				stats, activeServers = mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, results)
			}).NotTo(Panic())

			added, updated, skipped, errCount := mcppkg.GetLoadStatsValues(stats)
			Expect(added).To(Equal(1))
			Expect(updated).To(Equal(0))
			Expect(skipped).To(Equal(0))
			Expect(errCount).To(Equal(1))
			Expect(activeServers).To(HaveKey("bad-server"))
			Expect(activeServers).To(HaveKey("good-server"))
			Expect(mcpProxy.IsMCPServerExist("good-server")).To(BeTrue())
		})
	})

	Describe("loadStats", func() {
		It("should correctly return stat values", func() {
			// Simulate the scenario: 1 error, 0 added, 0 updated, 0 skipped
			r := mcppkg.NewServerLoadResult(
				&model.MCPServer{Name: "err-server"},
				nil, nil,
				errors.New("test"),
				false, false, false,
			)
			results := []*mcppkg.ServerLoadResult{r}

			stats, _ := mcppkg.ApplyServerChangesForTest(ctx, mcpProxy, results)
			added, updated, skipped, errCount := mcppkg.GetLoadStatsValues(stats)

			Expect(added).To(Equal(0))
			Expect(updated).To(Equal(0))
			Expect(skipped).To(Equal(0))
			Expect(errCount).To(Equal(1))
		})
	})
})
