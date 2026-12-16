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

package server

import (
	"bufio"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"

	"mcp_proxy/pkg/config"
)

func TestServer(t *testing.T) {
	RegisterFailHandler(Fail)
	RunSpecs(t, "Server Suite")
}

var _ = Describe("HTTP connection timeouts", func() {
	DescribeTable(
		"applies seconds and defaults while allowing active requests",
		func(cfg config.Server, header, idle time.Duration) {
			srv := newHTTPServer(cfg, http.NotFoundHandler())
			Expect(srv.ReadHeaderTimeout).To(Equal(header))
			Expect(srv.IdleTimeout).To(Equal(idle))
			Expect(srv.ReadTimeout).To(BeZero())
			Expect(srv.WriteTimeout).To(BeZero())
		},
		Entry("omitted limits", config.Server{}, 10*time.Second, 180*time.Second),
		Entry(
			"explicit limits",
			config.Server{ReadHeaderTimeout: 15, IdleTimeout: 600},
			15*time.Second,
			600*time.Second,
		),
		Entry(
			"non-positive limits",
			config.Server{ReadHeaderTimeout: -1, IdleTimeout: -1},
			10*time.Second,
			180*time.Second,
		),
		Entry(
			"legacy full request settings",
			config.Server{ReadTimeout: 60, WriteTimeout: 60},
			10*time.Second,
			180*time.Second,
		),
	)

	It("closes a connection whose headers are incomplete", func() {
		srv := httptest.NewUnstartedServer(http.NotFoundHandler())
		srv.Config = newHTTPServer(config.Server{}, srv.Config.Handler)
		srv.Config.ReadHeaderTimeout = 50 * time.Millisecond
		srv.Start()
		DeferCleanup(srv.Close)
		conn, err := net.Dial("tcp", srv.Listener.Addr().String())
		Expect(err).NotTo(HaveOccurred())
		DeferCleanup(conn.Close)
		_, err = fmt.Fprint(conn, "GET / HTTP/1.1\r\nHost: localhost\r\n")
		Expect(err).NotTo(HaveOccurred())
		Expect(conn.SetReadDeadline(time.Now().Add(time.Second))).To(Succeed())
		_, err = io.ReadAll(conn)
		Expect(err).NotTo(HaveOccurred(), "connection should close before the client deadline")
	})

	It("closes an idle keep-alive connection after a completed response", func() {
		srv := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
			w.WriteHeader(http.StatusNoContent)
		}))
		srv.Config = newHTTPServer(config.Server{}, srv.Config.Handler)
		srv.Config.IdleTimeout = 50 * time.Millisecond
		srv.Start()
		DeferCleanup(srv.Close)
		conn, err := net.Dial("tcp", srv.Listener.Addr().String())
		Expect(err).NotTo(HaveOccurred())
		DeferCleanup(conn.Close)
		_, err = fmt.Fprint(conn, "GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
		Expect(err).NotTo(HaveOccurred())
		reader := bufio.NewReader(conn)
		response, err := http.ReadResponse(reader, nil)
		Expect(err).NotTo(HaveOccurred())
		Expect(response.Body.Close()).To(Succeed())
		Expect(conn.SetReadDeadline(time.Now().Add(time.Second))).To(Succeed())
		_, err = reader.ReadByte()
		Expect(err).To(MatchError(io.EOF))
	})

	It("continues an active SSE response beyond header and idle limits", func() {
		srv := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
			w.Header().Set("Content-Type", "text/event-stream")
			_, _ = fmt.Fprint(w, "data: first\n\n")
			w.(http.Flusher).Flush()
			time.Sleep(150 * time.Millisecond)
			_, _ = fmt.Fprint(w, "data: second\n\n")
			w.(http.Flusher).Flush()
		}))
		srv.Config = newHTTPServer(config.Server{ReadTimeout: 1, WriteTimeout: 1}, srv.Config.Handler)
		srv.Config.ReadHeaderTimeout = 50 * time.Millisecond
		srv.Config.IdleTimeout = 50 * time.Millisecond
		srv.Start()
		DeferCleanup(srv.Close)
		client := srv.Client()
		client.Timeout = time.Second
		response, err := client.Get(srv.URL)
		Expect(err).NotTo(HaveOccurred())
		DeferCleanup(response.Body.Close)
		body, err := io.ReadAll(response.Body)
		Expect(err).NotTo(HaveOccurred())
		Expect(string(body)).To(Equal("data: first\n\ndata: second\n\n"))
	})
})
