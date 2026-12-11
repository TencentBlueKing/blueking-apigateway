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
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
)

// TruncateJSON 将任意对象序列化为 JSON 并截断到指定长度。
// 当 json.Marshal 失败时，回退为 fmt.Sprintf 转成 string 后再截断。
func TruncateJSON(v any, maxLen int) string {
	if v == nil {
		return ""
	}
	b, err := json.Marshal(v)
	var s string
	if err != nil {
		s = fmt.Sprintf("%v", v)
	} else {
		s = string(b)
	}
	if len(s) > maxLen {
		return s[:maxLen] + "...(truncated)"
	}
	return s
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
			if len(v) > 6 {
				masked[k] = v[:3] + "***" + v[len(v)-3:]
			} else {
				masked[k] = "***"
			}
		} else {
			masked[k] = v
		}
	}
	return masked
}
