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
	"encoding/json/jsontext"
	"strings"
)

// ToolArgumentsLogPreview masks the tool's header_param object within a log byte limit.
func ToolArgumentsLogPreview(raw []byte, limit int) []byte {
	return toolHeaderLogPreview(raw, limit, []string{"header_param"})
}

// ToolCallParamsLogPreview handles the MCP params envelope when the tool handler is not reached.
func ToolCallParamsLogPreview(raw []byte, limit int) []byte {
	return toolHeaderLogPreview(raw, limit, []string{"arguments", "header_param"})
}

func toolHeaderLogPreview(raw []byte, limit int, path []string) []byte {
	prefix := raw[:min(len(raw), limit)]
	if len(prefix) == 0 {
		return prefix
	}
	preview := headerLogPreview{
		raw: prefix,
		decoder: jsontext.NewDecoder(
			bytes.NewReader(prefix), jsontext.AllowDuplicateNames(true), jsontext.AllowInvalidUTF8(true),
		),
	}
	preview.readObject(path)
	if preview.masked == nil {
		return prefix
	}
	preview.masked = append(preview.masked, prefix[preview.copied:]...)
	return preview.masked[:min(len(preview.masked), limit)]
}

// headerLogPreview reads only the bytes eligible for logging. It copies the original
// representation around header values, preserving the order and spelling of other fields.
type headerLogPreview struct {
	raw     []byte
	decoder *jsontext.Decoder
	masked  []byte
	copied  int
}

func (p *headerLogPreview) readObject(path []string) {
	if p.decoder.PeekKind() != '{' {
		return
	}
	_, _ = p.decoder.ReadToken()
	for p.decoder.PeekKind() == '"' {
		name, err := p.decoder.ReadToken()
		if err != nil {
			return
		}
		if len(path) == 0 && IsSensitiveHeader(name.String()) {
			if !p.maskValue() {
				return
			}
			continue
		}
		if len(path) > 0 && strings.EqualFold(name.String(), path[0]) && p.decoder.PeekKind() == '{' {
			p.readObject(path[1:])
			continue
		}
		if p.decoder.SkipValue() != nil {
			return
		}
	}
	if p.decoder.PeekKind() == '}' {
		_, _ = p.decoder.ReadToken()
	}
}

func (p *headerLogPreview) maskValue() bool {
	const quotedMask = `"` + SensitiveHeaderMask + `"`
	afterName := int(p.decoder.InputOffset())
	value, err := p.decoder.ReadValue()
	if err != nil {
		// The preview can end inside a credential. Replace the partial value as well.
		p.masked = append(p.masked, p.raw[p.copied:afterName]...)
		p.masked = append(p.masked, ':')
		p.masked = append(p.masked, quotedMask...)
		p.copied = len(p.raw)
		return false
	}
	end := int(p.decoder.InputOffset())
	p.masked = append(p.masked, p.raw[p.copied:end-len(value)]...)
	maskedValue := SensitiveHeaderMask
	if value.Kind() == '"' {
		decoded := value[1 : len(value)-1]
		if bytes.IndexByte(decoded, '\\') >= 0 {
			decoded, err = jsontext.AppendUnquote(nil, value)
		}
		if err == nil {
			maskedValue = MaskSensitiveHeaderValue(string(decoded))
		}
	}
	p.masked, _ = jsontext.AppendQuote(p.masked, maskedValue)
	p.copied = end
	return true
}
