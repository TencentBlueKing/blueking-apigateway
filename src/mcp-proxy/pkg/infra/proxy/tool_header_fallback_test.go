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
	"context"
	"encoding/json"
	"errors"
	"time"

	"github.com/getkin/kin-openapi/openapi3"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
)

func buildToolFromOpenAPIForHeaderTest(name string, schema *openapi3.Schema) *mcp.Tool {
	GinkgoHelper()
	spec := &openapi3.T{
		Servers: openapi3.Servers{{URL: "https://api.example.com"}},
		Paths:   openapi3.NewPaths(),
	}
	spec.Paths.Set("/tool", &openapi3.PathItem{
		Post: &openapi3.Operation{
			OperationID: name,
			RequestBody: &openapi3.RequestBodyRef{Value: openapi3.NewRequestBody().WithJSONSchema(schema)},
		},
	})
	configs := OpenapiToMcpToolConfig(spec, nil, nil)
	Expect(configs).To(HaveLen(1))
	return buildMCPTool(configs[0], "test-server")
}

type schemaFailingOnRetry struct {
	marshals int
}

func (s *schemaFailingOnRetry) MarshalJSON() ([]byte, error) {
	s.marshals++
	if s.marshals > 1 {
		return nil, errors.New("output schema failed on retry")
	}
	return []byte(`{"type":"object"}`), nil
}

var _ = Describe("MCP parameter header registration", func() {
	var (
		server  *MCPServer
		handler ToolHandler
	)
	BeforeEach(func() {
		server = NewMCPServer(mcp.NewServer(&mcp.Implementation{Name: "test-server", Version: "test"}, nil),
			nil, nil, "test-server", 1, false)
		handler = func(_ context.Context, _ *mcp.CallToolRequest) (*mcp.CallToolResult, error) {
			return &mcp.CallToolResult{Content: []mcp.Content{&mcp.TextContent{Text: "called"}}}, nil
		}
	})

	It("preserves business data when stripping annotations from a rejected tool", func(ctx SpecContext) {
		region := openapi3.NewStringSchema()
		region.Extensions = map[string]any{paramHeaderAnnotation: "Region"}
		valid := buildToolFromOpenAPIForHeaderTest(
			"valid",
			openapi3.NewObjectSchema().WithProperty("region", region),
		)
		validJSON, err := json.Marshal(valid.InputSchema)
		Expect(err).NotTo(HaveOccurred())

		arrayItem := openapi3.NewStringSchema()
		arrayItem.Extensions = map[string]any{paramHeaderAnnotation: "ArrayItem"}
		businessValue := map[string]any{paramHeaderAnnotation: "business value"}
		body := openapi3.NewObjectSchema().
			WithProperty("region", region).
			WithProperty(paramHeaderAnnotation, openapi3.NewStringSchema()).
			WithProperty("values", openapi3.NewArraySchema().WithItems(arrayItem))
		body.Default = businessValue
		body.Example = businessValue
		invalid := buildToolFromOpenAPIForHeaderTest("invalid", body)
		invalidJSON, err := json.Marshal(invalid.InputSchema)
		Expect(err).NotTo(HaveOccurred())
		Expect(string(invalidJSON)).To(ContainSubstring(`"x-mcp-header":"ArrayItem"`))

		server.AddTool(valid, handler)
		Expect(func() { server.AddTool(invalid, handler) }).NotTo(Panic())
		Expect(server.IsRegisteredTool("invalid")).To(BeTrue())

		callCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
		DeferCleanup(cancel)
		serverTransport, clientTransport := mcp.NewInMemoryTransports()
		serverSession, err := server.Server.Connect(callCtx, serverTransport, nil)
		Expect(err).NotTo(HaveOccurred())
		DeferCleanup(func() { _ = serverSession.Close() })
		client := mcp.NewClient(&mcp.Implementation{Name: "test-client", Version: "test"}, nil)
		clientSession, err := client.Connect(callCtx, clientTransport, nil)
		Expect(err).NotTo(HaveOccurred())
		DeferCleanup(func() { _ = clientSession.Close() })

		list, err := clientSession.ListTools(callCtx, nil)
		Expect(err).NotTo(HaveOccurred())
		Expect(list.Tools).To(HaveLen(2))
		actual := make(map[string]string)
		for _, tool := range list.Tools {
			data, err := json.Marshal(tool.InputSchema)
			Expect(err).NotTo(HaveOccurred())
			actual[tool.Name] = string(data)
		}
		Expect(actual["valid"]).To(MatchJSON(validJSON))
		// Compare the complete published schema, preserving data values and property names.
		expected := `{
			"type":"object",
			"properties":{"body_param":{
				"type":"object",
				"description":"HTTP request body in JSON format, containing the main data payload for the API request.",
				"properties":{
					"region":{"type":"string"},
					"x-mcp-header":{"type":"string"},
					"values":{"type":"array","items":{"type":"string"}}
				},
				"default":{"x-mcp-header":"business value"},
				"example":{"x-mcp-header":"business value"}
			}}
		}`
		Expect(actual["invalid"]).To(MatchJSON(expected))
		original, err := json.Marshal(invalid.InputSchema)
		Expect(err).NotTo(HaveOccurred())
		Expect(original).To(MatchJSON(invalidJSON))

		result, err := clientSession.CallTool(callCtx, &mcp.CallToolParams{
			Name: "invalid", Arguments: map[string]any{"body_param": businessValue},
		})
		Expect(err).NotTo(HaveOccurred())
		Expect(result.IsError).To(BeFalse())
		Expect(result.Content).To(Equal([]mcp.Content{&mcp.TextContent{Text: "called"}}))
	})

	It("removes annotations from schema maps and compositions", func() {
		annotated := map[string]any{"type": "string", paramHeaderAnnotation: "Region"}
		tool := &mcp.Tool{Name: "composed", InputSchema: map[string]any{
			"type": "object",
			"$defs": map[string]any{
				paramHeaderAnnotation: annotated,
			},
			"allOf": []any{
				map[string]any{"properties": map[string]any{"region": annotated}},
			},
		}}
		Expect(func() { server.AddTool(tool, handler) }).NotTo(Panic())
		Expect(server.IsRegisteredTool(tool.Name)).To(BeTrue())
		Expect(annotated).To(HaveKeyWithValue(paramHeaderAnnotation, "Region"))
	})

	It("propagates unrelated SDK registration panics", func() {
		tool := &mcp.Tool{Name: "invalid-type", InputSchema: map[string]any{
			"type": "array", paramHeaderAnnotation: "Region",
		}}
		Expect(func() { server.AddTool(tool, handler) }).To(
			PanicWith(MatchError(ContainSubstring("input schema must have type"))),
		)
		Expect(server.IsRegisteredTool(tool.Name)).To(BeFalse())
	})

	It("propagates retry panics and leaves the tool unregistered", func() {
		output := &schemaFailingOnRetry{}
		tool := &mcp.Tool{Name: "retry", InputSchema: map[string]any{
			"type": "object", paramHeaderAnnotation: "Root",
		}, OutputSchema: output}
		Expect(func() { server.AddTool(tool, handler) }).To(
			PanicWith(MatchError(ContainSubstring("output schema failed on retry"))),
		)
		Expect(output.marshals).To(Equal(2))
		Expect(server.IsRegisteredTool(tool.Name)).To(BeFalse())
	})
})
