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

package util_test

import (
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"

	"mcp_proxy/pkg/constant"
	"mcp_proxy/pkg/util"
)

var _ = Describe("Mask Utilities", func() {
	Describe("MaskSensitiveHeaders", func() {
		It("matches credential headers in every case and preserves input keys", func() {
			headers := map[string]string{
				"authorization": "credential", "AUTHORIZATION": "credential",
				"cOoKiE": "credential", "Set-Cookie": "credential",
				"Proxy-Authorization": "credential", "X-Api-Key": "credential",
				"x-bkapi-jwt": "credential", "X-BKAPI-AUTHORIZATION": "credential",
				"x-BkApi-Custom": "credential", "X-Bkapi-Timeout": "30",
			}
			masked := util.MaskSensitiveHeaders(headers)
			Expect(masked).To(HaveLen(len(headers)))
			for name, value := range headers {
				Expect(headers[name]).To(Equal(value))
				if name == "X-Bkapi-Timeout" {
					Expect(masked[name]).To(Equal("***"))
				} else {
					Expect(masked[name]).To(Equal("cre***ial"), name)
				}
			}
		})

		It("should mask BkApiAuthorization header", func() {
			headers := map[string]string{
				constant.BkApiAuthorizationHeaderKey: "abcdefghijk",
				"Content-Type":                       "application/json",
			}
			masked := util.MaskSensitiveHeaders(headers)

			Expect(masked[constant.BkApiAuthorizationHeaderKey]).To(Equal("abc***ijk"))
			Expect(masked["Content-Type"]).To(Equal("application/json"))
		})

		It("should mask BkGatewayJWT header", func() {
			headers := map[string]string{
				constant.BkGatewayJWTHeaderKey: "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9",
			}
			masked := util.MaskSensitiveHeaders(headers)

			Expect(masked[constant.BkGatewayJWTHeaderKey]).To(Equal("eyJ***CJ9"))
		})

		It("should mask short sensitive headers with ***", func() {
			headers := map[string]string{
				constant.BkApiAuthorizationHeaderKey: "short",
			}
			masked := util.MaskSensitiveHeaders(headers)

			Expect(masked[constant.BkApiAuthorizationHeaderKey]).To(Equal("***"))
		})

		It("should handle exactly 6-char sensitive value", func() {
			headers := map[string]string{
				constant.BkApiAuthorizationHeaderKey: "abcdef",
			}
			masked := util.MaskSensitiveHeaders(headers)

			Expect(masked[constant.BkApiAuthorizationHeaderKey]).To(Equal("***"))
		})

		It("should handle 7-char sensitive value", func() {
			headers := map[string]string{
				constant.BkApiAuthorizationHeaderKey: "abcdefg",
			}
			masked := util.MaskSensitiveHeaders(headers)

			Expect(masked[constant.BkApiAuthorizationHeaderKey]).To(Equal("abc***efg"))
		})

		It("should not modify non-sensitive headers", func() {
			headers := map[string]string{
				"Content-Type": "application/json",
				"Accept":       "text/html",
			}
			masked := util.MaskSensitiveHeaders(headers)

			Expect(masked["Content-Type"]).To(Equal("application/json"))
			Expect(masked["Accept"]).To(Equal("text/html"))
		})

		It("should handle empty headers map", func() {
			masked := util.MaskSensitiveHeaders(map[string]string{})
			Expect(masked).To(BeEmpty())
		})

		It("should return a new map (not modify original)", func() {
			headers := map[string]string{
				constant.BkApiAuthorizationHeaderKey: "original_value",
			}
			masked := util.MaskSensitiveHeaders(headers)

			Expect(headers[constant.BkApiAuthorizationHeaderKey]).To(Equal("original_value"))
			Expect(masked[constant.BkApiAuthorizationHeaderKey]).NotTo(Equal("original_value"))
		})
	})
	Describe("tool request log previews", func() {
		It("preserves ordinary headers and business JSON verbatim", func() {
			raw := []byte(
				`{"body_param":{"Authorization":"business","html":"<b>&"},"Header_Param":{"AUTHORIZATION":"fake","x-bkapi-jwt":"jwt","X-Mode":"debug"}}`,
			)
			preview := util.ToolArgumentsLogPreview(raw, len(raw))
			Expect(
				string(preview),
			).To(
				Equal(
					`{"body_param":{"Authorization":"business","html":"<b>&"},"Header_Param":{"AUTHORIZATION":"***","x-bkapi-jwt":"***","X-Mode":"debug"}}`,
				),
			)
			Expect(string(raw)).To(ContainSubstring(`"AUTHORIZATION":"fake"`))
		})

		It("masks every visible part of a sensitive header value at the cutoff", func() {
			raw := []byte(
				`{"header_param":{"authorization":"abc~fake-secret","Authorization":"def~second-secret","X-Mode":"debug"}}`,
			)
			for limit := range len(raw) + 1 {
				preview := util.ToolArgumentsLogPreview(raw, limit)
				Expect(len(preview)).To(BeNumerically("<=", limit))
				Expect(string(preview)).NotTo(ContainSubstring("~"), "limit=%d", limit)
			}
		})

		It("masks headers inside the MCP params envelope", func() {
			raw := []byte(
				`{"name":"list","arguments":{"header_param":{"X-Api-Key":"fake-credential"},"query_param":{"Authorization":"ordinary"}}}`,
			)
			Expect(string(util.ToolCallParamsLogPreview(raw, len(raw)))).To(Equal(
				`{"name":"list","arguments":{"header_param":{"X-Api-Key":"fak***ial"},"query_param":{"Authorization":"ordinary"}}}`,
			))
		})

		It("masks decoded characters and quotes the result as JSON", func() {
			raw := []byte(`{"header_param":{"Authorization":"\u5317\"a-hidden-深\\圳"}}`)
			Expect(string(util.ToolArgumentsLogPreview(raw, len(raw)))).To(Equal(
				`{"header_param":{"Authorization":"北\"a***深\\圳"}}`,
			))
		})

		It("fully masks a sensitive header when the preview ends within its value", func() {
			raw := []byte(`{"header_param":{"Authorization":"abc-fake-credential"}}`)
			Expect(string(util.ToolArgumentsLogPreview(raw, len(raw)-8))).To(Equal(
				`{"header_param":{"Authorization":"***"`,
			))
		})
	})
})
