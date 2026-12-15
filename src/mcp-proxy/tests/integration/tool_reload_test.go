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

package integration_test

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"net/http"
	"time"

	_ "github.com/go-sql-driver/mysql"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
)

var _ = DescribeTable("Tool selection reload", func(id int, protocol string) {
	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Minute)
	DeferCleanup(cancel)
	db, err := sql.Open("mysql", getEnv("MCP_TEST_MYSQL_DSN", "root:123456@tcp(127.0.0.1:3307)/bk_apigateway"))
	Expect(err).NotTo(HaveOccurred())
	DeferCleanup(func() { _ = db.Close() })
	name := fmt.Sprintf("test-tool-reload-%d", id)
	_, err = db.ExecContext(ctx, `INSERT INTO mcp_server
        (id, name, description, is_public, labels, resource_names, gateway_id, stage_id,
         protocol_type, status, created_time, updated_time)
        VALUES (?, ?, 'Reload test', 1, '', 'echo@echo_message;ping', 1, 1, ?, 1, NOW(), NOW())`, id, name, protocol)
	Expect(err).NotTo(HaveOccurred())
	DeferCleanup(func() {
		cleanupCtx, cleanupCancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cleanupCancel()
		_, cleanupErr := db.ExecContext(
			cleanupCtx,
			"DELETE FROM mcp_server_app_permission WHERE mcp_server_id = ?",
			id,
		)
		Expect(cleanupErr).NotTo(HaveOccurred())
		_, cleanupErr = db.ExecContext(cleanupCtx, "DELETE FROM mcp_server WHERE id = ?", id)
		Expect(cleanupErr).NotTo(HaveOccurred())
	})
	_, err = db.ExecContext(ctx, `INSERT INTO mcp_server_app_permission
        (mcp_server_id, bk_app_code, grant_type, expires, created_time, updated_time)
        VALUES (?, 'test-app', 'grant', '2099-12-31 23:59:59', NOW(), NOW())`, id)
	Expect(err).NotTo(HaveOccurred())
	client, err := NewTestClient()
	Expect(err).NotTo(HaveOccurred())
	token, err := client.GenerateJWT("test-app", "test-user")
	Expect(err).NotTo(HaveOccurred())
	httpClient := &http.Client{Transport: &jwtRoundTripper{token: token, base: http.DefaultTransport}}
	endpoint := fmt.Sprintf("%s/%s/mcp", client.BaseURL, name)
	var transport mcp.Transport = &mcp.StreamableClientTransport{Endpoint: endpoint, HTTPClient: httpClient}
	if protocol == "sse" {
		endpoint = fmt.Sprintf("%s/%s/sse", client.BaseURL, name)
		transport = &mcp.SSEClientTransport{Endpoint: endpoint, HTTPClient: httpClient}
	}
	sdkClient := mcp.NewClient(&mcp.Implementation{Name: "reload-test", Version: "1"}, nil)
	var session *mcp.ClientSession
	Eventually(func() error {
		var connectErr error
		session, connectErr = sdkClient.Connect(ctx, transport, nil)
		return connectErr
	}, 75*time.Second, time.Second).Should(Succeed())
	DeferCleanup(func() { _ = session.Close() })
	listNames := func() ([]string, error) {
		result, listErr := session.ListTools(ctx, nil)
		if listErr != nil {
			return nil, listErr
		}
		names := make([]string, 0, len(result.Tools))
		for _, tool := range result.Tools {
			names = append(names, tool.Name)
		}
		return names, nil
	}
	Expect(listNames()).To(ConsistOf("echo_message", "ping"))
	result, err := session.CallTool(ctx, &mcp.CallToolParams{Name: "ping"})
	Expect(err).NotTo(HaveOccurred())
	Expect(result).NotTo(BeNil())
	Expect(result.IsError).To(BeFalse())

	_, err = db.ExecContext(ctx, "UPDATE mcp_server SET resource_names = 'echo@echo_message' WHERE id = ?", id)
	Expect(err).NotTo(HaveOccurred())
	Eventually(listNames, 75*time.Second, time.Second).Should(ConsistOf("echo_message"))
	_, err = session.CallTool(ctx, &mcp.CallToolParams{Name: "ping"})
	Expect(err).To(MatchError(ContainSubstring("unknown tool")))
	result, err = session.CallTool(
		ctx,
		&mcp.CallToolParams{
			Name:      "echo_message",
			Arguments: map[string]any{"body_param": map[string]any{"message": "test"}},
		},
	)
	Expect(err).NotTo(HaveOccurred())
	Expect(result).NotTo(BeNil())
	Expect(result.IsError).To(BeFalse())
	Expect(result.Content).NotTo(BeEmpty())
	textContent, ok := result.Content[0].(*mcp.TextContent)
	Expect(ok).To(BeTrue())
	var response struct {
		ResponseBody struct {
			JSON struct {
				Message string `json:"message"`
			} `json:"json"`
		} `json:"response_body"`
	}
	Expect(json.Unmarshal([]byte(textContent.Text), &response)).To(Succeed())
	Expect(response.ResponseBody.JSON.Message).To(Equal("test"))

	_, err = db.ExecContext(ctx, "UPDATE mcp_server SET resource_names = '' WHERE id = ?", id)
	Expect(err).NotTo(HaveOccurred())
	Eventually(listNames, 75*time.Second, time.Second).Should(BeEmpty())
	_, err = session.CallTool(
		ctx,
		&mcp.CallToolParams{
			Name:      "echo_message",
			Arguments: map[string]any{"body_param": map[string]any{"message": "test"}},
		},
	)
	Expect(err).To(MatchError(ContainSubstring("unknown tool")))
},
	Entry("SSE removes and clears tools on an existing session", 101, "sse"),
	Entry("Streamable HTTP removes and clears tools on an existing session", 102, "streamable_http"),
)
