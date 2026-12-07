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
	"bytes"
	"encoding/json"
	"regexp"
	"strings"
	"unicode/utf8"
)

const (
	LogMask         = "***"
	maxLogMaskBytes = 1 << 20
	maxLogMaskDepth = 32
)

var logCredentialKeys = map[string]struct{}{
	"authorization": {}, "proxy_authorization": {}, "x_bkapi_authorization": {}, "x_bkapi_jwt": {},
	"cookie": {}, "set_cookie": {}, "x_api_key": {}, "api_key": {}, "apikey": {},
	"access_token": {}, "refresh_token": {}, "id_token": {}, "auth_token": {}, "token": {},
	"bk_token": {}, "bk_ticket": {}, "oa_ticket": {}, "inner_jwt": {}, "jwt": {},
	"password": {}, "passwd": {}, "secret": {}, "app_secret": {}, "bk_app_secret": {}, "client_secret": {},
	"accesstoken": {}, "refreshtoken": {}, "authtoken": {}, "idtoken": {}, "clientsecret": {}, "appsecret": {},
	"signature": {}, "bk_signature": {}, "skey": {}, "openkey": {},
}

var (
	credentialAssignment = regexp.MustCompile(`(?i)\b([a-z][a-z0-9_-]*)["']?\s*[:=]`)
	authText             = regexp.MustCompile(
		`(?i)\bbearer[ \t]+[a-z0-9+/._~=-]{6,}|\beyJ[a-z0-9_-]+\.[a-z0-9_-]+\.[a-z0-9_-]+`,
	)
)

// IsLogCredentialKey recognizes credential names across headers and structured payloads.
func IsLogCredentialKey(key string) bool {
	key = strings.ReplaceAll(strings.ToLower(key), "-", "_")
	_, ok := logCredentialKeys[key]
	return ok || strings.HasSuffix(key, "_password") || strings.HasSuffix(key, "_secret") ||
		strings.HasSuffix(key, "_token") || strings.HasSuffix(key, "_api_key")
}

// MaskSensitiveHeaders returns a copy of headerInfo with sensitive values masked.
func MaskSensitiveHeaders(headerInfo map[string]string) map[string]string {
	masked := make(map[string]string, len(headerInfo))
	for k, v := range headerInfo {
		if IsLogCredentialKey(k) {
			masked[k] = LogMask
		} else {
			masked[k] = MaskLogText(v)
		}
	}
	return masked
}

// MaskLogJSON builds a masked representation for logging, before any preview limit is applied.
// The returned bytes are always valid JSON, even for malformed or oversized input.
func MaskLogJSON(raw []byte) []byte {
	masked, ok := maskLogJSON(raw, 0)
	if !ok {
		return []byte(`"***"`)
	}
	return masked
}

func maskLogJSON(raw []byte, depth int) ([]byte, bool) {
	if len(raw) > maxLogMaskBytes || !utf8.Valid(raw) || !json.Valid(raw) {
		return nil, false
	}
	decoder := json.NewDecoder(bytes.NewReader(raw))
	decoder.UseNumber()
	var value any
	if err := decoder.Decode(&value); err != nil {
		return nil, false
	}
	masked, err := json.Marshal(maskLogValue(value, depth))
	return masked, err == nil
}

func maskLogValue(value any, depth int) any {
	if depth >= maxLogMaskDepth {
		return LogMask
	}
	switch v := value.(type) {
	case map[string]any:
		for key, item := range v {
			if IsLogCredentialKey(key) {
				v[key] = LogMask
			} else {
				v[key] = maskLogValue(item, depth+1)
			}
		}
	case []any:
		for i, item := range v {
			v[i] = maskLogValue(item, depth+1)
		}
	case string:
		return maskLogString(v, depth+1)
	}
	return value
}

// MaskLogText retains ordinary diagnostic text and hides a text field if a recognizable
// credential is present but its boundaries cannot be reliably determined.
func MaskLogText(value string) string {
	return maskLogString(value, 0)
}

// MaskLogBodyText checks the log budget before converting a body to text.
func MaskLogBodyText(raw []byte) string {
	if len(raw) > maxLogMaskBytes {
		return LogMask
	}
	return MaskLogText(string(raw))
}

func maskLogString(value string, depth int) string {
	if len(value) > maxLogMaskBytes || depth >= maxLogMaskDepth || !utf8.ValidString(value) {
		return LogMask
	}
	trimmed := strings.TrimSpace(value)
	if strings.HasPrefix(trimmed, "{") || strings.HasPrefix(trimmed, "[") {
		if masked, ok := maskLogJSON([]byte(trimmed), depth); ok {
			return string(masked)
		}
		return LogMask
	}
	if authText.MatchString(value) {
		return LogMask
	}
	for _, match := range credentialAssignment.FindAllStringSubmatch(value, -1) {
		if IsLogCredentialKey(match[1]) {
			return LogMask
		}
	}
	return value
}
