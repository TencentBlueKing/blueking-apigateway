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
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"strconv"
	"strings"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
)

var _ = Describe("readResponseBody", func() {
	DescribeTable("reads the complete response body regardless of the Content-Length hint",
		func(contentLength, body string) {
			result, err := readResponseBody(strings.NewReader(body), contentLength)

			Expect(err).NotTo(HaveOccurred())
			Expect(result).To(Equal([]byte(body)))
		},
		Entry("with an exact length", "13", "complete-body"),
		Entry("without a length", "", "complete-body"),
		Entry("with an invalid length", "not-a-number", "complete-body"),
		Entry("with a zero length", "0", "complete-body"),
		Entry("with a negative length", "-1", "complete-body"),
		Entry("with a length above the preallocation limit",
			strconv.Itoa(maxResponseBodyPreallocateSize+1), "complete-body"),
		Entry("with an underestimated length", "3", "complete-body"),
		Entry("with an overestimated length", "1024", "complete-body"),
	)

	It("returns bytes read before a reader error and preserves the error", func() {
		readErr := errors.New("response read failed")
		reader := &errorResponseReader{
			body: []byte("partial-body"),
			err:  readErr,
		}

		result, err := readResponseBody(reader, strconv.Itoa(len(reader.body)))

		Expect(result).To(Equal([]byte("partial-body")))
		Expect(err).To(MatchError(readErr))
	})

	DescribeTable("accepts responses at the 100 MiB boundary",
		func(contentLength string) {
			reader := &sizedBodyReader{remaining: 100 << 20}
			result, err := readResponseBody(reader, contentLength)
			Expect(err).NotTo(HaveOccurred())
			Expect(result).To(HaveLen(100 << 20))
			Expect(reader.remaining).To(BeZero())
		},
		Entry("declared length", strconv.Itoa(100<<20)),
		Entry("unknown length", ""),
	)

	DescribeTable("rejects oversized responses and stops reading at the boundary",
		func(contentLength string) {
			reader := &sizedBodyReader{remaining: (100 << 20) + 4096}
			result, err := readResponseBody(reader, contentLength)
			Expect(err).To(MatchError("upstream response body exceeds 100 MiB limit"))
			Expect(result).To(BeNil())
			Expect(reader.remaining).To(Equal(int64(4095)))
		},
		Entry("unknown length", ""),
		Entry("invalid length", "invalid"),
		Entry("underestimated length", "1"),
	)

	It("rejects a declared response over 100 MiB before reading", func() {
		reader := &sizedBodyReader{remaining: 1}
		result, err := readResponseBody(reader, strconv.Itoa((100<<20)+1))
		Expect(err).To(MatchError("upstream response body exceeds 100 MiB limit"))
		Expect(result).To(BeNil())
		Expect(reader.remaining).To(Equal(int64(1)))
	})
})

var _ = Describe("tool response body limits", func() {
	DescribeTable("returns a tool error for an oversized upstream response",
		func(status int, rawResponseEnabled bool) {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "text/plain")
				w.WriteHeader(status)
				w.(http.Flusher).Flush() // Force a response without a Content-Length hint.
				_, _ = io.Copy(w, &sizedBodyReader{remaining: (100 << 20) + 4096})
			}))
			DeferCleanup(upstream.Close)

			result := callTestToolHandler(upstream.URL, rawResponseEnabled)
			Expect(result.IsError).To(BeTrue())
			Expect(result.Content).To(HaveLen(1))
			Expect(result.Content[0].(*mcp.TextContent).Text).
				To(ContainSubstring("upstream response body exceeds 100 MiB limit"))
		},
		Entry("successful envelope response", http.StatusOK, false),
		Entry("successful raw response", http.StatusOK, true),
		Entry("failed envelope response", http.StatusServiceUnavailable, false),
		Entry("failed raw response", http.StatusServiceUnavailable, true),
	)
})

// sizedBodyReader supplies whitespace without allocating a large input body.
type sizedBodyReader struct {
	remaining int64
}

func (r *sizedBodyReader) Read(p []byte) (int, error) {
	if r.remaining == 0 {
		return 0, io.EOF
	}
	n := min(int64(len(p)), r.remaining)
	for i := range p[:n] {
		p[i] = ' '
	}
	r.remaining -= n
	return int(n), nil
}

type errorResponseReader struct {
	body []byte
	err  error
}

func (r *errorResponseReader) Read(p []byte) (int, error) {
	if len(r.body) == 0 {
		return 0, r.err
	}

	n := copy(p, r.body)
	r.body = r.body[n:]
	if len(r.body) == 0 {
		return n, r.err
	}
	return n, nil
}

var _ io.Reader = (*errorResponseReader)(nil)
