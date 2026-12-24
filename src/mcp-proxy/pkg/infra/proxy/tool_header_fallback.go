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
	"fmt"
	"maps"
	"slices"
	"strings"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"mcp_proxy/pkg/infra/logging"
)

const paramHeaderAnnotation = "x-mcp-header"

func (s *MCPServer) addToolWithHeaderFallback(tool *mcp.Tool, handler ToolHandler) {
	defer func() {
		recovered := recover()
		if recovered == nil {
			return
		}

		// go-sdk v1.9.1 has no typed error for this AddTool validation failure.
		err, ok := recovered.(error)
		if !ok || tool == nil {
			panic(recovered)
		}
		prefix := fmt.Sprintf("AddTool %q: invalid parameter header annotations: ", tool.Name)
		if !strings.HasPrefix(err.Error(), prefix) {
			panic(recovered)
		}

		// buildToolInputSchema yields a JSON-decoded map. Propagate the panic
		// for any other representation rather than guessing how to rewrite it.
		schema, ok := tool.InputSchema.(map[string]any)
		if !ok {
			panic(recovered)
		}

		retry := *tool
		retry.InputSchema = schemaWithoutParamHeaders(schema)
		// The SDK error can include untrusted annotation values, so use a fixed reason.
		if logger := logging.GetLogger(); logger != nil {
			logger.Warnw(
				"retrying MCP tool registration without parameter header annotations",
				"mcp_server",
				s.name,
				"tool_name",
				tool.Name,
				"reason",
				"invalid x-mcp-header annotations",
			)
		}
		s.Server.AddTool(&retry, handler)
	}()

	s.Server.AddTool(tool, handler)
}

// schemaWithoutParamHeaders copies schema containers before removing annotations.
// Only visit schema-bearing keywords, so property names, examples and defaults
// that contain the same key are preserved.
func schemaWithoutParamHeaders(schema any) any {
	switch schema := schema.(type) {
	case map[string]any:
		result := maps.Clone(schema)
		delete(result, paramHeaderAnnotation)

		for _, key := range []string{
			"properties", "patternProperties", "$defs", "definitions", "dependencies", "dependentSchemas",
		} {
			if children, ok := schema[key].(map[string]any); ok {
				copied := maps.Clone(children)
				for name, child := range children {
					copied[name] = schemaWithoutParamHeaders(child)
				}
				result[key] = copied
			}
		}
		for _, key := range []string{
			"additionalItems", "additionalProperties", "allOf", "anyOf", "contains", "contentSchema",
			"else", "if", "items", "not", "oneOf", "prefixItems", "propertyNames", "then",
			"unevaluatedItems", "unevaluatedProperties",
		} {
			if child, ok := schema[key]; ok {
				result[key] = schemaWithoutParamHeaders(child)
			}
		}
		return result
	case []any:
		result := slices.Clone(schema)
		for i, child := range schema {
			result[i] = schemaWithoutParamHeaders(child)
		}
		return result
	default:
		return schema
	}
}
