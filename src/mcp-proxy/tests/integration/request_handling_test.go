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
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"

	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
)

var _ = Describe("HTTP request handling", func() {
	var client *TestClient
	BeforeEach(func() {
		var err error
		client, err = NewTestClient()
		Expect(err).NotTo(HaveOccurred())
	})

	It("returns the same response before authentication for existing and absent names", func() {
		httpClient := &http.Client{Timeout: 5 * time.Second}
		for _, suffix := range []string{"/sse", "/mcp", "/application/sse", "/application/mcp"} {
			for _, method := range []string{http.MethodGet, http.MethodPost} {
				for _, token := range []string{"", "invalid-token"} {
					var expectedBody string
					for _, name := range []string{"test-http-server", "absent-request-test"} {
						request, err := http.NewRequest(
							method,
							client.BaseURL+"/"+name+suffix,
							nil,
						)
						Expect(err).NotTo(HaveOccurred())
						request.Header.Set("X-Bkapi-Jwt", token)
						response, err := httpClient.Do(request)
						Expect(err).NotTo(HaveOccurred())
						body, err := io.ReadAll(response.Body)
						Expect(err).NotTo(HaveOccurred())
						Expect(response.Body.Close()).To(Succeed())
						Expect(response.StatusCode).To(Equal(http.StatusUnauthorized))
						if expectedBody == "" {
							expectedBody = string(body)
						} else {
							Expect(string(body)).To(Equal(expectedBody))
						}
					}
				}
			}
		}
	})

	It("records unresolved paths with a shared server label after authentication", func() {
		token, err := client.GenerateJWT("test-app", "test-user")
		Expect(err).NotTo(HaveOccurred())
		httpClient := &http.Client{Timeout: 5 * time.Second}
		for i := range 16 {
			request, err := http.NewRequest(
				http.MethodGet,
				fmt.Sprintf("%s/request-metric-%d/mcp", client.BaseURL, i),
				nil,
			)
			Expect(err).NotTo(HaveOccurred())
			request.Header.Set("X-Bkapi-Jwt", token)
			response, err := httpClient.Do(request)
			Expect(err).NotTo(HaveOccurred())
			Expect(response.StatusCode).To(Equal(http.StatusBadRequest))
			Expect(response.Body.Close()).To(Succeed())
		}
		output, err := fetchMetrics(client.BaseURL)
		Expect(err).NotTo(HaveOccurred())
		for _, name := range []string{"bk_apigateway_mcp_proxy_requests_total", "bk_apigateway_mcp_proxy_request_duration_milliseconds_count"} {
			Expect(containsMetricLine(output, name, map[string]string{
				"mcp_server_name": "unknown", "path": "/:name/mcp", "status": "400",
			})).To(BeTrue())
			for _, line := range strings.Split(output, "\n") {
				if strings.HasPrefix(line, name+"{") {
					Expect(line).NotTo(ContainSubstring(`mcp_server_name="request-metric-`))
				}
			}
		}
	})

	DescribeTable("records the stored server name for database-equivalent path spellings",
		func(appCode, status, suffix string) {
			token, err := client.GenerateJWT(appCode, "test-user")
			Expect(err).NotTo(HaveOccurred())
			httpClient := &http.Client{Timeout: 5 * time.Second}
			names := []string{"TEST-http-server", "Test-HTTP-server", "TEST-HTTP-SERVER"}
			for _, name := range names {
				request, err := http.NewRequest(http.MethodGet, client.BaseURL+"/"+name+suffix, nil)
				Expect(err).NotTo(HaveOccurred())
				request.Header.Set("X-Bkapi-Jwt", token)
				response, err := httpClient.Do(request)
				Expect(err).NotTo(HaveOccurred())
				Expect(response.Body.Close()).To(Succeed())
				Expect(fmt.Sprint(response.StatusCode)).To(Equal(status))
			}
			output, err := fetchMetrics(client.BaseURL)
			Expect(err).NotTo(HaveOccurred())
			for _, metricName := range []string{
				"bk_apigateway_mcp_proxy_requests_total",
				"bk_apigateway_mcp_proxy_request_duration_milliseconds_count",
			} {
				Expect(containsMetricLine(output, metricName, map[string]string{
					"mcp_server_name": "test-http-server",
					"path":            "/:name" + suffix,
					"status":          status,
				})).To(BeTrue())
				for _, line := range strings.Split(output, "\n") {
					if strings.HasPrefix(line, metricName+"{") {
						for _, name := range names {
							Expect(
								line,
							).NotTo(
								ContainSubstring(`mcp_server_name="` + name + `"`),
							)
						}
					}
				}
			}
		},
		Entry("user permission denied", "name-metric-ungranted", "403", "/mcp"),
		Entry("application permission denied", "name-metric-ungranted", "403", "/application/mcp"),
		Entry("user handler rejects an alias", "test-app", "400", "/mcp"),
		Entry("application handler rejects an alias", "test-app", "400", "/application/mcp"),
	)
})
