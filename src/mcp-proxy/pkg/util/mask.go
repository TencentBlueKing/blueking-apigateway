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

package util

import (
	"net/http"
	"strings"
	"unicode/utf8"
)

// SensitiveHeaderMask replaces credential characters in log fields.
const SensitiveHeaderMask = "***"

// MaskSensitiveHeaderValue preserves three characters at each end when they do not overlap.
func MaskSensitiveHeaderValue(value string) string {
	const visibleChars = 3
	start, end := 0, len(value)
	for range visibleChars {
		_, width := utf8.DecodeRuneInString(value[start:end])
		start += width
		_, width = utf8.DecodeLastRuneInString(value[start:end])
		end -= width
	}
	if start == end {
		return SensitiveHeaderMask
	}
	return value[:start] + SensitiveHeaderMask + value[end:]
}

// IsSensitiveHeader matches authentication and gateway headers regardless of case.
func IsSensitiveHeader(name string) bool {
	name = http.CanonicalHeaderKey(name)
	if strings.HasPrefix(name, "X-Bkapi-") {
		return true
	}
	switch name {
	case "Authorization", "Proxy-Authorization", "X-Api-Key", "Cookie", "Set-Cookie":
		return true
	default:
		return false
	}
}

// MaskSensitiveHeaders returns a copy of headerInfo with sensitive values masked.
func MaskSensitiveHeaders(headerInfo map[string]string) map[string]string {
	masked := make(map[string]string, len(headerInfo))
	for k, v := range headerInfo {
		if IsSensitiveHeader(k) {
			masked[k] = MaskSensitiveHeaderValue(v)
		} else {
			masked[k] = v
		}
	}
	return masked
}
