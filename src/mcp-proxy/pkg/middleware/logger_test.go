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

package middleware_test

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"

	"github.com/gin-gonic/gin"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"

	"mcp_proxy/pkg/config"
	"mcp_proxy/pkg/constant"
	"mcp_proxy/pkg/infra/logging"
	"mcp_proxy/pkg/infra/trace"
	"mcp_proxy/pkg/middleware"
	"mcp_proxy/pkg/util"
)

var _ = Describe("Logger", func() {
	BeforeEach(func() {
		gin.SetMode(gin.TestMode)
		logging.InitLogger(&config.Config{})
	})

	Describe("APILogger", func() {
		DescribeTable("logs the requested transport even when the request is rejected",
			func(route, transport string, status int) {
				router := gin.New()
				router.Use(middleware.RequestID(), middleware.APILogger())
				router.POST(route, func(c *gin.Context) { c.AbortWithStatus(status) })
				requestID := util.GenUUID4()
				req := httptest.NewRequest(http.MethodPost, route, nil)
				req.Header.Set(constant.BkGatewayRequestIDKey, requestID)
				req.Header.Set("Mcp-Protocol-Version", "2026-07-28")
				response := httptest.NewRecorder()
				router.ServeHTTP(response, req)
				Expect(response.Code).To(Equal(status))

				logs := apiLogsForRequest(requestID)
				Expect(logs).To(HaveLen(1))
				var fields map[string]any
				Expect(json.Unmarshal([]byte(logs[0]), &fields)).To(Succeed())
				Expect(fields).To(HaveKeyWithValue("protocol_type", transport))
				Expect(fields).To(HaveKeyWithValue("protocol_version", ""))
			},
			Entry("user SSE", "/server/sse", "sse", http.StatusUnsupportedMediaType),
			Entry("application HTTP", "/server/application/mcp", "streamable_http", http.StatusRequestEntityTooLarge),
			Entry("unknown route", "/server/other", "", http.StatusBadRequest),
		)

		It("should log GET requests", func() {
			r := gin.Default()
			r.Use(middleware.APILogger())
			util.NewTestRouter(r)

			req, _ := http.NewRequest("GET", "/ping", nil)
			w := httptest.NewRecorder()

			r.ServeHTTP(w, req)

			Expect(w.Code).To(Equal(200))
		})

		It("should log POST requests with body", func() {
			r := gin.New()
			r.Use(middleware.APILogger())
			r.POST("/test", func(c *gin.Context) {
				c.String(http.StatusOK, "ok")
			})

			body := bytes.NewBufferString(`{"key": "value"}`)
			req, _ := http.NewRequest("POST", "/test", body)
			req.Header.Set("Content-Type", "application/json")
			w := httptest.NewRecorder()

			r.ServeHTTP(w, req)

			Expect(w.Code).To(Equal(200))
		})

		It("should log requests with query params", func() {
			r := gin.New()
			r.Use(middleware.APILogger())
			r.GET("/test", func(c *gin.Context) {
				c.String(http.StatusOK, "ok")
			})

			req, _ := http.NewRequest("GET", "/test?param1=value1&param2=value2", nil)
			w := httptest.NewRecorder()

			r.ServeHTTP(w, req)

			Expect(w.Code).To(Equal(200))
		})

		It("should log requests with context values", func() {
			r := gin.New()
			r.Use(func(c *gin.Context) {
				util.SetGatewayID(c, 123)
				util.SetGatewayName(c, "test-gateway")
				util.SetMCPServerID(c, 456)
				util.SetMCPServerName(c, "test-server")
				c.Next()
			})
			r.Use(middleware.APILogger())
			r.GET("/test", func(c *gin.Context) {
				c.String(http.StatusOK, "ok")
			})

			req, _ := http.NewRequest("GET", "/test", nil)
			w := httptest.NewRecorder()

			r.ServeHTTP(w, req)

			Expect(w.Code).To(Equal(200))
		})

		It("should persist trace ID from traceparent header into request context", func() {
			r := gin.New()
			r.Use(middleware.APILogger())

			var capturedTraceID string
			r.GET("/test", func(c *gin.Context) {
				capturedTraceID = trace.GetTraceIDFromContext(c.Request.Context())
				c.String(http.StatusOK, "ok")
			})

			req, _ := http.NewRequest("GET", "/test", nil)
			req.Header.Set("Traceparent", "00-11223344556677889900aabbccddeeff-aabbccddeeff0011-01")
			w := httptest.NewRecorder()

			r.ServeHTTP(w, req)

			Expect(w.Code).To(Equal(200))
			Expect(capturedTraceID).To(Equal("11223344556677889900aabbccddeeff"))
		})

		DescribeTable("logs the outcome separately from the HTTP status code",
			func(code int, outcome string) {
				r := gin.New()
				r.Use(middleware.RequestID(), middleware.APILogger())
				r.GET("/mcp", func(c *gin.Context) { c.Status(code) })
				requestID := util.GenUUID4()
				req := httptest.NewRequest(http.MethodGet, "/mcp", nil)
				req.Header.Set(constant.BkGatewayRequestIDKey, requestID)
				w := httptest.NewRecorder()
				r.ServeHTTP(w, req)

				Expect(w.Code).To(Equal(code))
				logged := apiLogsForRequest(requestID)
				Expect(logged).To(HaveLen(1))
				var fields map[string]any
				Expect(json.Unmarshal([]byte(logged[0]), &fields)).To(Succeed())
				Expect(fields).To(HaveKeyWithValue("status", outcome))
				Expect(fields).To(HaveKeyWithValue("http_status", float64(code)))
			},
			Entry("ok", http.StatusOK, "success"),
			Entry("redirect", http.StatusFound, "success"),
			Entry("bad request", http.StatusBadRequest, "failed"),
			Entry("method not allowed", http.StatusMethodNotAllowed, "failed"),
			Entry("internal error", http.StatusInternalServerError, "failed"),
		)

		It("should create middleware function", func() {
			mw := middleware.APILogger()
			Expect(mw).NotTo(BeNil())
		})
	})
})
