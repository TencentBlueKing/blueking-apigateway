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
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"sync/atomic"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"

	"mcp_proxy/pkg/config"
)

var _ = Describe("Tool call path parameters", func() {
	DescribeTable("rejects invalid parameters before sending an upstream request",
		func(pattern string, params StringParamMap) {
			var requests atomic.Int32
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				requests.Add(1)
				w.Header().Set("Content-Type", "application/json")
				_, _ = io.WriteString(w, `{}`)
			}))
			defer upstream.Close()

			result := callPathParamTestTool(upstream.URL, pattern, params)
			Expect(result.IsError).To(BeTrue())
			Expect(result.Content[0].(*mcp.TextContent).Text).To(ContainSubstring("path parameter"))
			Expect(requests.Load()).To(BeZero())
		},
		Entry("empty value", "/items/{id}", StringParamMap{"id": ""}),
		Entry("dot", "/items/{id}", StringParamMap{"id": "."}),
		Entry("parent segment", "/items/{id}", StringParamMap{"id": ".."}),
		Entry("slash", "/items/{id}", StringParamMap{"id": "a/b"}),
		Entry("leading slash", "/items/{id}", StringParamMap{"id": "/item"}),
		Entry("backslash", "/items/{id}", StringParamMap{"id": `a\b`}),
		Entry("percent", "/items/{id}", StringParamMap{"id": "100%"}),
		Entry("encoded parent", "/items/{id}", StringParamMap{"id": "%2e%2e"}),
		Entry("uppercase encoded parent", "/items/{id}", StringParamMap{"id": "%2E%2E"}),
		Entry("mixed encoded parent", "/items/{id}", StringParamMap{"id": ".%2e"}),
		Entry("double encoded parent", "/items/{id}", StringParamMap{"id": "%252e%252e"}),
		Entry("encoded slash", "/items/{id}", StringParamMap{"id": "a%2fb"}),
		Entry("encoded backslash", "/items/{id}", StringParamMap{"id": "a%5cb"}),
		Entry("query delimiter", "/items/{id}", StringParamMap{"id": "a?b"}),
		Entry("fragment delimiter", "/items/{id}", StringParamMap{"id": "a#b"}),
		Entry("NUL", "/items/{id}", StringParamMap{"id": "a\x00b"}),
		Entry("newline", "/items/{id}", StringParamMap{"id": "a\nb"}),
		Entry("carriage return", "/items/{id}", StringParamMap{"id": "a\rb"}),
		Entry("tab", "/items/{id}", StringParamMap{"id": "a\tb"}),
		Entry("DEL", "/items/{id}", StringParamMap{"id": "a\x7fb"}),
		Entry("Unicode control", "/items/{id}", StringParamMap{"id": "a\u0085b"}),
		Entry("unknown name", "/items/{id}", StringParamMap{"other": "123"}),
		Entry("partial name", "/items/{item_id}", StringParamMap{"id": "123"}),
		Entry("case mismatch", "/items/{id}", StringParamMap{"ID": "123"}),
		Entry("empty name", "/items/{id}", StringParamMap{"": "123"}),
		Entry("static path", "/items/id", StringParamMap{"id": "123"}),
		Entry("mixed parameters", "/projects/{project}/items/{id}",
			StringParamMap{"project": "valid", "id": ".."}),
	)

	DescribeTable(
		"preserves valid parameter values and the selected path",
		func(pattern string, params StringParamMap, expectedPath string) {
			var requests atomic.Int32
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				defer GinkgoRecover()
				requests.Add(1)
				Expect(r.URL.Path).To(Equal(expectedPath))
				w.Header().Set("Content-Type", "application/json")
				_, _ = io.WriteString(w, `{"ok":true}`)
			}))
			defer upstream.Close()

			result := callPathParamTestTool(upstream.URL, pattern, params)
			Expect(result.IsError).To(BeFalse())
			Expect(requests.Load()).To(Equal(int32(1)))
		},
		Entry("numeric identifier", "/items/{id}", StringParamMap{"id": "2005000002"}, "/items/2005000002"),
		Entry("ordinary punctuation", "/items/{id}", StringParamMap{"id": "a-b_c.txt"}, "/items/a-b_c.txt"),
		Entry("dots within a name", "/items/{id}", StringParamMap{"id": "a..b"}, "/items/a..b"),
		Entry("three dots", "/items/{id}", StringParamMap{"id": "..."}, "/items/..."),
		Entry("Unicode", "/items/{id}", StringParamMap{"id": "中文"}, "/items/中文"),
		Entry("space", "/items/{id}", StringParamMap{"id": "a b"}, "/items/a b"),
		Entry("multiple parameters", "/projects/{project}/items/{id}",
			StringParamMap{"project": "project-1", "id": "42"}, "/projects/project-1/items/42"),
		Entry("embedded parameter", "/items/item-{id}.json", StringParamMap{"id": "42"}, "/items/item-42.json"),
		Entry(
			"repeated parameter",
			"/items/{id}/copies/{id}",
			StringParamMap{"id": "42"},
			"/items/42/copies/42",
		),
		Entry("no parameters", "/items", nil, "/items"),
		Entry("empty parameters", "/items", StringParamMap{}, "/items"),
	)
})

func callPathParamTestTool(upstream, pattern string, params StringParamMap) *mcp.CallToolResult {
	upstreamURL, err := url.Parse(upstream)
	Expect(err).NotTo(HaveOccurred())
	arguments, err := json.Marshal(map[string]any{"path_param": params})
	Expect(err).NotTo(HaveOccurred())
	ctx := testToolCallContext()
	InitSharedTransport(config.Transport{
		MaxIdleConns:          10,
		MaxIdleConnsPerHost:   10,
		IdleConnTimeoutSecond: 30,
	})
	handler := genToolHandler(&ToolConfig{
		Name:   "get_item",
		Method: http.MethodGet,
		Host:   upstreamURL.Host,
		Schema: upstreamURL.Scheme,
		Url:    pattern,
	}, "test-server", func() bool { return false })
	result, err := handler(ctx, &mcp.CallToolRequest{
		Params: &mcp.CallToolParamsRaw{Name: "get_item", Arguments: arguments},
	})
	Expect(err).NotTo(HaveOccurred())
	Expect(result).NotTo(BeNil())
	return result
}
