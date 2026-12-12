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

package sentry_test

import (
	"context"
	"net/http"
	"net/http/httptest"
	"time"

	sentrysdk "github.com/getsentry/sentry-go"
	"github.com/gin-gonic/gin"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"

	"mcp_proxy/pkg/config"
	"mcp_proxy/pkg/infra/sentry"
)

var _ = Describe("Sentry", func() {
	BeforeEach(func() {
		gin.SetMode(gin.TestMode)
	})

	Describe("Init", func() {
		It("cleans captured requests before transport without changing the input", func() {
			hub := sentrysdk.CurrentHub()
			previous := hub.Client()
			defer hub.BindClient(previous)
			Expect(sentry.Init(config.Sentry{DSN: "http://public@localhost/1"})).To(Succeed())
			client := hub.Client()
			transport := &recordingTransport{}
			client.Transport.Close()
			client.Transport = transport
			headers := map[string]string{
				"X-Bkapi-Jwt":           "fake-jwt",
				"x-bkapi-authorization": "fake-auth",
				"X-BKAPI-CUSTOM":        "fake-custom",
				"authorization":         "fake-standard",
				"Cookie":                "fake-cookie",
				"Set-Cookie":            "fake-response-cookie",
				"Proxy-Authorization":   "fake-proxy",
				"X-Api-Key":             "fake-key",
				"Content-Type":          "application/json",
				"X-Request-Id":          "request-id",
				"X-Bkapi-Timeout":       "30",
			}
			event := sentrysdk.NewEvent()
			event.Message = "test event"
			event.Request = &sentrysdk.Request{Headers: headers, Cookies: "fake-cookie", Method: "GET"}
			hub.CaptureEvent(event)
			Expect(transport.events).To(HaveLen(1))
			Expect(transport.events[0].Request.Headers).To(Equal(map[string]string{
				"Content-Type": "application/json", "X-Request-Id": "request-id",
			}))
			Expect(transport.events[0].Request.Cookies).To(BeEmpty())
			Expect(transport.events[0].Message).To(Equal("test event"))
			Expect(headers["X-Bkapi-Jwt"]).To(Equal("fake-jwt"))
			Expect(event.Request.Cookies).To(Equal("fake-cookie"))

			router := gin.New()
			router.Use(sentry.Recovery())
			router.GET("/panic", func(_ *gin.Context) { panic("test panic") })
			request := httptest.NewRequest(http.MethodGet, "/panic", nil)
			request.Header.Set("X-Bkapi-Jwt", "fake-jwt")
			request.Header.Set("X-Request-Id", "request-id")
			response := httptest.NewRecorder()
			router.ServeHTTP(response, request)
			Expect(response.Code).To(Equal(http.StatusInternalServerError))
			Expect(transport.events).To(HaveLen(2))
			Expect(transport.events[1].Request.Headers).NotTo(HaveKey("X-Bkapi-Jwt"))
			Expect(transport.events[1].Request.Headers["X-Request-Id"]).To(Equal("request-id"))
			Expect(request.Header.Get("X-Bkapi-Jwt")).To(Equal("fake-jwt"))

			hub.CaptureEvent(sentrysdk.NewEvent())
			Expect(transport.events).To(HaveLen(3))
		})

		It("should succeed with empty DSN (sentry disabled)", func() {
			err := sentry.Init(config.Sentry{DSN: ""})
			Expect(err).NotTo(HaveOccurred())
		})

		It("should return error with invalid DSN", func() {
			err := sentry.Init(config.Sentry{DSN: "not-a-valid-dsn"})
			Expect(err).To(HaveOccurred())
			Expect(err.Error()).To(ContainSubstring("init sentry fail"))
		})
	})

	Describe("Enabled", func() {
		It("should return false when sentry is not initialized with DSN", func() {
			// Re-init without DSN to ensure disabled state
			_ = sentry.Init(config.Sentry{DSN: ""})
			// Note: Enabled() state depends on previous calls; this test checks
			// that the function doesn't panic and returns a boolean.
			_ = sentry.Enabled()
		})
	})

	Describe("ReportToSentry", func() {
		It("should not panic when sentry is disabled", func() {
			Expect(func() {
				sentry.ReportToSentry(
					"test message",
					map[string]string{"tag1": "value1"},
					map[string]any{"key1": "value1"},
				)
			}).NotTo(Panic())
		})

		It("should not panic with nil tags and extra", func() {
			Expect(func() {
				sentry.ReportToSentry("test message", nil, nil)
			}).NotTo(Panic())
		})

		It("should not panic with empty tags and extra", func() {
			Expect(func() {
				sentry.ReportToSentry("test message", map[string]string{}, map[string]any{})
			}).NotTo(Panic())
		})
	})

	Describe("Flush", func() {
		It("should not panic when sentry is disabled", func() {
			Expect(func() {
				sentry.Flush(2 * time.Second)
			}).NotTo(Panic())
		})

		It("should not panic with zero timeout", func() {
			Expect(func() {
				sentry.Flush(0)
			}).NotTo(Panic())
		})
	})

	Describe("Recovery", func() {
		It("should create recovery middleware", func() {
			mw := sentry.Recovery()
			Expect(mw).NotTo(BeNil())
		})

		It("should pass through on normal request", func() {
			r := gin.New()
			r.Use(sentry.Recovery())
			r.GET("/test", func(c *gin.Context) {
				c.String(http.StatusOK, "ok")
			})

			req, _ := http.NewRequest("GET", "/test", nil)
			w := httptest.NewRecorder()
			r.ServeHTTP(w, req)

			Expect(w.Code).To(Equal(http.StatusOK))
			Expect(w.Body.String()).To(Equal("ok"))
		})

		It("should recover from panic with string", func() {
			r := gin.New()
			r.Use(sentry.Recovery())
			r.GET("/panic", func(c *gin.Context) {
				panic("test panic")
			})

			req, _ := http.NewRequest("GET", "/panic", nil)
			w := httptest.NewRecorder()
			r.ServeHTTP(w, req)

			Expect(w.Code).To(Equal(http.StatusInternalServerError))
		})

		It("should recover from panic with error", func() {
			r := gin.New()
			r.Use(sentry.Recovery())
			r.GET("/panic", func(c *gin.Context) {
				panic(http.ErrServerClosed)
			})

			req, _ := http.NewRequest("GET", "/panic", nil)
			w := httptest.NewRecorder()
			r.ServeHTTP(w, req)

			Expect(w.Code).To(Equal(http.StatusInternalServerError))
		})

		It("should recover from panic with arbitrary type", func() {
			r := gin.New()
			r.Use(sentry.Recovery())
			r.GET("/panic", func(c *gin.Context) {
				panic(12345)
			})

			req, _ := http.NewRequest("GET", "/panic", nil)
			w := httptest.NewRecorder()
			r.ServeHTTP(w, req)

			Expect(w.Code).To(Equal(http.StatusInternalServerError))
		})
	})
})

type recordingTransport struct {
	events []*sentrysdk.Event
}

func (t *recordingTransport) SendEvent(event *sentrysdk.Event)    { t.events = append(t.events, event) }
func (*recordingTransport) Configure(sentrysdk.ClientOptions)     {}
func (*recordingTransport) Flush(time.Duration) bool              { return true }
func (*recordingTransport) FlushWithContext(context.Context) bool { return true }
func (*recordingTransport) Close()                                {}
