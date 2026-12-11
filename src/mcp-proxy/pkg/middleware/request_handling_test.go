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
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"time"

	"github.com/TencentBlueKing/gopkg/cache"
	"github.com/TencentBlueKing/gopkg/cache/memory"
	"github.com/gin-gonic/gin"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
	"github.com/prometheus/client_golang/prometheus"
	"gorm.io/gorm"

	"mcp_proxy/pkg/cacheimpls"
	"mcp_proxy/pkg/metric"
	"mcp_proxy/pkg/middleware"
	"mcp_proxy/pkg/util"
)

var _ = Describe("Request handling", func() {
	BeforeEach(func() { gin.SetMode(gin.TestMode) })

	DescribeTable(
		"stops the chain when gateway credentials cannot be loaded",
		func(lookupErr error, status int) {
			original := cacheimpls.GetGatewayNameCache()
			DeferCleanup(func() { cacheimpls.SetGatewayNameCache(original) })
			cacheimpls.SetGatewayNameCache(
				memory.NewCache("request-test", func(context.Context, cache.Key) (any, error) {
					return nil, lookupErr
				}, time.Minute, nil),
			)
			called := false
			router := gin.New()
			router.GET("/:name/mcp", middleware.BkGatewayJWTAuthMiddleware(), func(c *gin.Context) {
				called = true
				c.Status(http.StatusOK)
			})
			request := httptest.NewRequest(http.MethodGet, "/sample/mcp", nil)
			request.Header.Set("X-Bkapi-Jwt", "token")
			response := httptest.NewRecorder()
			router.ServeHTTP(response, request)
			Expect(response.Code).To(Equal(status))
			Expect(called).To(BeFalse())
		},
		Entry("SQL missing row", sql.ErrNoRows, http.StatusNotFound),
		Entry("wrapped SQL missing row", fmt.Errorf("lookup: %w", sql.ErrNoRows), http.StatusNotFound),
		Entry("GORM missing row", gorm.ErrRecordNotFound, http.StatusNotFound),
		Entry(
			"wrapped GORM missing row",
			fmt.Errorf("lookup: %w", gorm.ErrRecordNotFound),
			http.StatusNotFound,
		),
		Entry("lookup failure", errors.New("lookup unavailable"), http.StatusInternalServerError),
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
	})
})
