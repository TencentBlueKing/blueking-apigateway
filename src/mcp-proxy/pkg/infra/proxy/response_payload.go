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
	"encoding/json"
	"fmt"
	"net/http"
	"strings"

	"mcp_proxy/pkg/util"
)

const truncatedSuffix = "...(truncated)"

// toolResponsePayload captures the upstream response of a tool call as raw bytes plus a small
// amount of metadata. It is intentionally allocation-light: the raw body is never decoded into
// a Go object graph, so this type stays O(rawBody) in memory regardless of payload shape.
//
// Two presentation methods are layered on top:
//   - marshalEnvelope / marshalRawResponse: produce the wire bytes returned to MCP clients.
//   - EnvelopePreview: produces a bounded, JSON-safe preview used by audit and API logs.
type toolResponsePayload struct {
	statusCode        int
	upstreamRequestID string
	contentType       string
	rawBody           []byte
	isDeclaredJSON    bool
}

func newToolResponsePayload(
	statusCode int,
	upstreamRequestID string,
	contentType string,
	rawBody []byte,
) *toolResponsePayload {
	isDeclaredJSON := isJSONContentType(contentType)
	return &toolResponsePayload{
		statusCode:        statusCode,
		upstreamRequestID: upstreamRequestID,
		contentType:       contentType,
		rawBody:           rawBody,
		isDeclaredJSON:    isDeclaredJSON,
	}
}

func isJSONContentType(contentType string) bool {
	if contentType == "" {
		return false
	}
	mediaType := strings.ToLower(strings.TrimSpace(strings.Split(contentType, ";")[0]))
	return mediaType == "application/json" || strings.HasSuffix(mediaType, "+json")
}

func truncateLogBody(body string, limit int) string {
	if limit <= 0 || len(body) == 0 {
		return ""
	}
	if len(body) <= limit {
		return body
	}
	return body[:limit] + truncatedSuffix
}

func isNoContentStatus(statusCode int) bool {
	return statusCode == http.StatusNoContent ||
		statusCode == http.StatusResetContent ||
		statusCode == http.StatusNotModified
}

func (p *toolResponsePayload) validateDeclaredJSONBody() error {
	if p == nil || !p.isDeclaredJSON {
		return nil
	}
	if len(p.rawBody) == 0 {
		if p.rawBody != nil && !isNoContentStatus(p.statusCode) {
			return p.invalidDeclaredJSONBodyError(fmt.Errorf("empty body"))
		}
		return nil
	}
	if json.Valid(p.rawBody) {
		return nil
	}
	return p.invalidDeclaredJSONBodyError(nil)
}

func (p *toolResponsePayload) invalidDeclaredJSONBodyError(cause error) error {
	if cause == nil {
		return fmt.Errorf("invalid JSON response body for Content-Type %q", p.contentType)
	}
	return fmt.Errorf("invalid JSON response body for Content-Type %q: %w", p.contentType, cause)
}

// bodyAsJSONValue returns a valid JSON value for the upstream body. Declared JSON is preserved
// as raw bytes; non-JSON bodies are encoded as JSON strings to match the MCP text-content contract.
func (p *toolResponsePayload) bodyAsJSONValue() (json.RawMessage, error) {
	if p == nil {
		return json.RawMessage("null"), nil
	}
	if err := p.validateDeclaredJSONBody(); err != nil {
		return nil, err
	}
	if len(p.rawBody) == 0 {
		if p.rawBody != nil && !p.isDeclaredJSON {
			return json.RawMessage(`""`), nil
		}
		return json.RawMessage("null"), nil
	}
	if p.isDeclaredJSON {
		return json.RawMessage(p.rawBody), nil
	}
	body, err := json.Marshal(string(p.rawBody))
	if err != nil {
		return nil, err
	}
	return body, nil
}

// previewBodyAsRawMessage masks the log copy before truncating it. The envelope
// always has a valid JSON body field, even when the preview is truncated.
func (p *toolResponsePayload) previewBodyAsRawMessage(limit int) json.RawMessage {
	if len(p.rawBody) == 0 {
		if p.rawBody != nil && !p.isDeclaredJSON {
			return json.RawMessage(`""`)
		}
		return json.RawMessage("null")
	}

	if p.isDeclaredJSON {
		masked := util.MaskLogJSON(p.rawBody)
		if limit <= 0 || len(masked) <= limit {
			return json.RawMessage(masked)
		}
		return encodeLogBodyText(truncateLogBody(string(masked), limit))
	}
	return encodeLogBodyText(truncateLogBody(util.MaskLogBodyText(p.rawBody), limit))
}

func encodeLogBodyText(text string) json.RawMessage {
	encoded, err := json.Marshal(text)
	if err != nil {
		// Unreachable: json.Marshal on a Go string cannot fail.
		return json.RawMessage("null")
	}
	return encoded
}

// EnvelopePreview returns a JSON string preview of the response envelope for log emission.
// The envelope shape matches what is sent to MCP clients (status_code, request_id, trace_id,
// x_request_id, response_body), so log readers can correlate audit entries with what the
// client actually saw. The response_body is bounded by `limit` so large upstream payloads
// do not blow up log storage.
//
// Returns an empty string if envelope marshaling unexpectedly fails.
func (p *toolResponsePayload) EnvelopePreview(traceID, xRequestID string, limit int) string {
	envelope := struct {
		StatusCode   int             `json:"status_code"`
		RequestID    string          `json:"request_id"`
		TraceID      string          `json:"trace_id"`
		XRequestID   string          `json:"x_request_id"`
		ResponseBody json.RawMessage `json:"response_body"`
	}{
		StatusCode:   p.statusCode,
		RequestID:    p.upstreamRequestID,
		TraceID:      traceID,
		XRequestID:   xRequestID,
		ResponseBody: p.previewBodyAsRawMessage(limit),
	}
	out, err := json.Marshal(envelope)
	if err != nil {
		return ""
	}
	return string(out)
}

func (p *toolResponsePayload) marshalEnvelope(traceID, xRequestID string) ([]byte, error) {
	responseBody, err := p.bodyAsJSONValue()
	if err != nil {
		return nil, err
	}
	envelope := struct {
		StatusCode   int             `json:"status_code"`
		RequestID    string          `json:"request_id"`
		TraceID      string          `json:"trace_id"`
		XRequestID   string          `json:"x_request_id"`
		ResponseBody json.RawMessage `json:"response_body"`
	}{
		StatusCode:   p.statusCode,
		RequestID:    p.upstreamRequestID,
		TraceID:      traceID,
		XRequestID:   xRequestID,
		ResponseBody: responseBody,
	}
	out, err := json.Marshal(envelope)
	if err != nil {
		if p != nil && len(p.rawBody) > 0 && p.isDeclaredJSON {
			return nil, p.invalidDeclaredJSONBodyError(err)
		}
		return nil, err
	}
	return out, nil
}

// marshalRawResponse returns the complete MCP tool response for raw_response_enabled mode.
// It does not wrap the upstream body in the normal envelope, so callers receive only the raw API
// response shape: declared JSON is returned unchanged, non-JSON bytes are encoded as a JSON
// string, explicit empty non-JSON bytes become "", and an absent body becomes null.
//
// This differs from marshalEnvelope: marshalRawResponse produces the entire response bytes returned
// to the MCP client, while marshalEnvelope embeds the value as its response_body field.
func (p *toolResponsePayload) marshalRawResponse() ([]byte, error) {
	body, err := p.bodyAsJSONValue()
	if err != nil {
		return nil, err
	}
	return []byte(body), nil
}
