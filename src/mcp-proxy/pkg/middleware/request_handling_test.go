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
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"time"

	"github.com/TencentBlueKing/gopkg/cache"
	"github.com/TencentBlueKing/gopkg/cache/memory"
	sentrysdk "github.com/getsentry/sentry-go"
	"github.com/gin-gonic/gin"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
	"github.com/prometheus/client_golang/prometheus"
	"gorm.io/gorm"

	"mcp_proxy/pkg/cacheimpls"
	"mcp_proxy/pkg/config"
	"mcp_proxy/pkg/constant"
	"mcp_proxy/pkg/entity/model"
	"mcp_proxy/pkg/infra/logging"
	"mcp_proxy/pkg/infra/sentry"
	"mcp_proxy/pkg/metric"
	"mcp_proxy/pkg/middleware"
	"mcp_proxy/pkg/util"
)

var _ = Describe("Request handling", func() {
	BeforeEach(func() { gin.SetMode(gin.TestMode) })

	DescribeTable(
		"records an early JWT authentication failure",
		func(token string, lookupErr error, status int) {
			events := captureSentryEvents()
			lookups := 0
			original := cacheimpls.GetGatewayNameCache()
			DeferCleanup(func() { cacheimpls.SetGatewayNameCache(original) })
			cacheimpls.SetGatewayNameCache(
				memory.NewCache("request-test", func(context.Context, cache.Key) (any, error) {
					lookups++
					return nil, lookupErr
				}, time.Minute, nil),
			)
			called := false
			router := gin.New()
			router.Use(middleware.RequestID())
			router.GET("/:name/mcp", middleware.BkGatewayJWTAuthMiddleware(), func(c *gin.Context) {
				called = true
				c.Status(http.StatusOK)
			})
			const privateValue = "not-for-telemetry"
			requestID := util.GenUUID4()
			request := httptest.NewRequest(http.MethodGet, "/"+privateValue+"/mcp", nil)
			request.Header.Set(constant.BkGatewayRequestIDKey, requestID)
			request.Header.Set(constant.RequestIDHeaderKey, "chain-id")
			request.Header.Set(constant.BkGatewayJWTHeaderKey, token)
			request.Header.Set("Authorization", privateValue)
			response := httptest.NewRecorder()
			router.ServeHTTP(response, request)
			Expect(response.Code).To(Equal(status))
			Expect(called).To(BeFalse())
			if token == "" {
				Expect(lookups).To(BeZero())
			}

			logged := apiLogsForRequest(requestID)
			Expect(logged).To(HaveLen(1))
			Expect(logged[0]).NotTo(ContainSubstring(privateValue))
			var fields map[string]any
			Expect(json.Unmarshal([]byte(logged[0]), &fields)).To(Succeed())
			Expect(fields).To(HaveKeyWithValue("x_request_id", "chain-id"))
			Expect(fields).To(HaveKeyWithValue("status", "failed"))
			Expect(fields).To(HaveKeyWithValue("http_status", float64(status)))
			Expect(fields).To(HaveKeyWithValue("latency", Not(BeEmpty())))
			Expect(fields).NotTo(HaveKey("gateway_id"))

			if status == http.StatusInternalServerError {
				Expect(*events).To(HaveLen(1))
				Expect((*events)[0].Extra).To(HaveKeyWithValue("request_id", requestID))
				Expect((*events)[0].Extra).To(HaveKeyWithValue("status", status))
				Expect((*events)[0].Request).To(BeNil())
				encoded, err := json.Marshal((*events)[0])
				Expect(err).NotTo(HaveOccurred())
				Expect(string(encoded)).NotTo(ContainSubstring(privateValue))
			} else {
				Expect(*events).To(BeEmpty())
			}
		},
		Entry("missing token", "", nil, http.StatusUnauthorized),
		Entry("SQL missing row", "not-for-telemetry", sql.ErrNoRows, http.StatusNotFound),
		Entry(
			"wrapped SQL missing row",
			"not-for-telemetry",
			fmt.Errorf("lookup: %w", sql.ErrNoRows),
			http.StatusNotFound,
		),
		Entry("GORM missing row", "not-for-telemetry", gorm.ErrRecordNotFound, http.StatusNotFound),
		Entry(
			"wrapped GORM missing row",
			"not-for-telemetry",
			fmt.Errorf("lookup: %w", gorm.ErrRecordNotFound),
			http.StatusNotFound,
		),
		Entry(
			"lookup failure",
			"not-for-telemetry",
			errors.New("not-for-telemetry"),
			http.StatusInternalServerError,
		),
	)

	Describe("HTTP metrics", func() {
		var registry *prometheus.Registry
		BeforeEach(func() {
			count, duration := metric.RequestCount, metric.RequestDuration
			DeferCleanup(func() { metric.RequestCount, metric.RequestDuration = count, duration })
			labels := []string{"method", "path", "status", "mcp_server_name"}
			metric.RequestCount = prometheus.NewCounterVec(
				prometheus.CounterOpts{Name: "request_count"},
				labels,
			)
			metric.RequestDuration = prometheus.NewHistogramVec(
				prometheus.HistogramOpts{Name: "request_duration"},
				labels,
			)
			registry = prometheus.NewRegistry()
			registry.MustRegister(metric.RequestCount, metric.RequestDuration)
		})

		It("uses one label value for unresolved names in both collectors", func() {
			router := gin.New()
			router.Use(middleware.Metrics())
			router.GET("/:name/mcp", func(c *gin.Context) { c.AbortWithStatus(http.StatusUnauthorized) })
			for i := range 64 {
				router.ServeHTTP(
					httptest.NewRecorder(),
					httptest.NewRequest(http.MethodGet, fmt.Sprintf("/random-%d/mcp", i), nil),
				)
			}
			families, err := registry.Gather()
			Expect(err).NotTo(HaveOccurred())
			Expect(families).To(HaveLen(2))
			for _, family := range families {
				Expect(family.Metric).To(HaveLen(1))
				for _, label := range family.Metric[0].Label {
					if label.GetName() == "mcp_server_name" {
						Expect(label.GetValue()).To(Equal("unknown"))
					}
				}
				if family.GetName() == "request_count" {
					Expect(family.Metric[0].GetCounter().GetValue()).To(Equal(float64(64)))
				} else {
					Expect(family.Metric[0].GetHistogram().GetSampleCount()).To(Equal(uint64(64)))
				}
			}
		})

		It("keeps the resolved server name even when a later middleware rejects the request", func() {
			router := gin.New()
			router.Use(middleware.Metrics())
			router.GET("/:name/mcp", func(c *gin.Context) {
				util.SetMCPServerName(c, "resolved-server")
				c.AbortWithStatus(http.StatusForbidden)
			})
			router.ServeHTTP(
				httptest.NewRecorder(),
				httptest.NewRequest(http.MethodGet, "/path-name/mcp", nil),
			)
			families, err := registry.Gather()
			Expect(err).NotTo(HaveOccurred())
			for _, family := range families {
				Expect(family.Metric).To(HaveLen(1))
				for _, label := range family.Metric[0].Label {
					if label.GetName() == "mcp_server_name" {
						Expect(label.GetValue()).To(Equal("resolved-server"))
					}
				}
			}
		})

		DescribeTable("uses the stored name when path spellings resolve to the same server",
			func(suffix string, status int) {
				logging.InitLogger(&config.Config{})
				serverCache := cacheimpls.GetMCPServerCache()
				gatewayCache := cacheimpls.GetGatewayIDCache()
				permissionCache := cacheimpls.GetAppMCPServerPermission()
				DeferCleanup(func() {
					cacheimpls.SetMCPServerCache(serverCache)
					cacheimpls.SetGatewayIDCache(gatewayCache)
					cacheimpls.SetAppMCPServerPermission(permissionCache)
				})
				cacheimpls.SetMCPServerCache(memory.NewCache("server-name-test",
					func(context.Context, cache.Key) (any, error) {
						return &model.MCPServer{
							ID:        42,
							Name:      "test-http-server",
							GatewayID: 1,
						}, nil
					}, time.Minute, nil))
				cacheimpls.SetGatewayIDCache(memory.NewCache("gateway-name-test",
					func(context.Context, cache.Key) (any, error) {
						return &model.Gateway{ID: 1, Name: "test-gateway"}, nil
					}, time.Minute, nil))
				cacheimpls.SetAppMCPServerPermission(memory.NewCache("permission-name-test",
					func(context.Context, cache.Key) (any, error) {
						if status == http.StatusForbidden {
							return nil, gorm.ErrRecordNotFound
						}
						return &model.MCPServerAppPermission{
							Expires: time.Now().Add(time.Hour),
						}, nil
					}, time.Minute, nil))

				called := 0
				router := gin.New()
				router.Use(middleware.Metrics())
				router.GET("/:name"+suffix, func(c *gin.Context) {
					util.SetBkAppCode(c, "test-app")
					c.Next()
				}, middleware.APILogger(), middleware.MCPServerPermissionMiddleware(), func(c *gin.Context) {
					called++
					c.Status(http.StatusNoContent)
				})
				names := []string{
					"test-http-server",
					"TEST-http-server",
					"Test-HTTP-server",
					"TEST-HTTP-SERVER",
				}
				for _, name := range names {
					response := httptest.NewRecorder()
					router.ServeHTTP(
						response,
						httptest.NewRequest(http.MethodGet, "/"+name+suffix, nil),
					)
					Expect(response.Code).To(Equal(status))
				}
				if status == http.StatusForbidden {
					Expect(called).To(BeZero())
				} else {
					Expect(called).To(Equal(len(names)))
				}
				families, err := registry.Gather()
				Expect(err).NotTo(HaveOccurred())
				Expect(families).To(HaveLen(2))
				for _, family := range families {
					Expect(family.Metric).To(HaveLen(1))
					labels := map[string]string{}
					for _, label := range family.Metric[0].Label {
						labels[label.GetName()] = label.GetValue()
					}
					Expect(labels).To(HaveKeyWithValue("mcp_server_name", "test-http-server"))
					if family.GetName() == "request_count" {
						Expect(
							family.Metric[0].GetCounter().GetValue(),
						).To(
							Equal(float64(len(names))),
						)
					} else {
						Expect(
							family.Metric[0].GetHistogram().GetSampleCount(),
						).To(
							Equal(uint64(len(names))),
						)
					}
				}
			},
			Entry("user request", "/mcp", http.StatusNoContent),
			Entry("application request", "/application/mcp", http.StatusNoContent),
			Entry("user permission denied", "/mcp", http.StatusForbidden),
			Entry("application permission denied", "/application/mcp", http.StatusForbidden),
		)
	})
})

func apiLogsForRequest(requestID string) []string {
	logs, err := os.ReadFile(apiLogPath)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	Expect(err).NotTo(HaveOccurred())
	var matches []string
	for _, line := range strings.Split(string(logs), "\n") {
		if strings.Contains(line, requestID) {
			matches = append(matches, line)
		}
	}
	return matches
}

func captureSentryEvents() *[]*sentrysdk.Event {
	hub := sentrysdk.CurrentHub()
	previous := hub.Client()
	DeferCleanup(func() { hub.BindClient(previous) })
	Expect(sentry.Init(config.Sentry{DSN: "http://public@localhost/1"})).To(Succeed())
	hub.Client().Transport.Close()

	var events []*sentrysdk.Event
	client, err := sentrysdk.NewClient(sentrysdk.ClientOptions{
		Dsn:       "http://public@localhost/1",
		Transport: sentrysdk.NewHTTPSyncTransport(),
		BeforeSend: func(event *sentrysdk.Event, _ *sentrysdk.EventHint) *sentrysdk.Event {
			events = append(events, event)
			return nil
		},
	})
	Expect(err).NotTo(HaveOccurred())
	hub.BindClient(client)
	return &events
}
