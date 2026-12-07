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
		It("should mask BkApiAuthorization header", func() {
			headers := map[string]string{
				constant.BkApiAuthorizationHeaderKey: "abcdefghijk",
				"Content-Type":                       "application/json",
			}
			masked := util.MaskSensitiveHeaders(headers)

			Expect(masked[constant.BkApiAuthorizationHeaderKey]).To(Equal("***"))
			Expect(masked["Content-Type"]).To(Equal("application/json"))
		})

		It("should mask BkGatewayJWT header", func() {
			headers := map[string]string{
				constant.BkGatewayJWTHeaderKey: "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9",
			}
			masked := util.MaskSensitiveHeaders(headers)

			Expect(masked[constant.BkGatewayJWTHeaderKey]).To(Equal("***"))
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

			Expect(masked[constant.BkApiAuthorizationHeaderKey]).To(Equal("***"))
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

	Describe("MaskLogJSON", func() {
		It("preserves field names, business values and number precision", func() {
			raw := []byte(
				`{"header_param":{"x-BkApi-Authorization":{"inner_jwt":"fake"},"x-mode":"debug"},` +
					`"nested":[{"cookie":["one","two"],"count":9007199254740993}],"msg":"keep this"}`,
			)
			Expect(util.MaskLogJSON(raw)).To(MatchJSON(
				`{"header_param":{"x-BkApi-Authorization":"***","x-mode":"debug"},` +
					`"nested":[{"cookie":"***","count":9007199254740993}],"msg":"keep this"}`,
			))
			Expect(string(raw)).To(ContainSubstring(`"inner_jwt":"fake"`))
		})

		It("masks credentials in a JSON string and in recognized free text", func() {
			raw := []byte(`{"text":"{\"access_token\":\"fake\"}","detail":"Authorization: Bearer fake"}`)
			Expect(
				util.MaskLogJSON(raw),
			).To(
				MatchJSON(`{"text":"{\"access_token\":\"***\"}","detail":"***"}`),
			)
		})
	})
})
