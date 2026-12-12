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

// Package logredact filters diagnostic output.
package logredact

import (
	"bytes"
	"encoding/json"
	"regexp"
	"strings"

	"github.com/getsentry/sentry-go"
	"go.uber.org/zap"
	"go.uber.org/zap/zapcore"
)

const replacement = "[REDACTED]"

var (
	privateKey = regexp.MustCompile(
		`(?s)-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)`,
	)
	bearer     = regexp.MustCompile(`(?i)(authorization["']?\s*[:=]\s*["']?(?:bearer|basic)\s+)[^\s"',;}]+`)
	assignment = regexp.MustCompile(
		`(?i)(["']?(?:key|password|passwd|secret|dsn|client[_-]?secret|client[_-]?key|private[_-]?key|` +
			`api[_-]?key|access[_-]?key|access[_-]?token|refresh[_-]?token|token|authorization)["']?\s*[:=]\s*)` +
			`("(?:\\.|[^"\\])*(?:"|$)|'[^']*(?:'|$)|[^\s,;}]+)`,
	)
	numberError = regexp.MustCompile(`(strconv\.[A-Za-z]+: parsing )"(?:\\.|[^"\\])*"`)
)

// Text removes credential assignments and private key blocks from text.
func Text(value string) string {
	value = privateKey.ReplaceAllString(value, replacement)
	value = bearer.ReplaceAllString(value, "${1}"+replacement)
	return assignment.ReplaceAllString(value, "${1}"+replacement)
}

// JSONErrorText preserves the parse reason without json-iterator's raw input excerpts.
func JSONErrorText(err error) string {
	message, _, _ := strings.Cut(err.Error(), ", error found in #")
	message = numberError.ReplaceAllString(message, "${1}"+replacement)
	return Text(message)
}

func sensitive(key string) bool {
	key = strings.ToLower(strings.NewReplacer("_", "", "-", "", ".", "").Replace(key))
	switch key {
	case "config", "rawconfig", "content", "value", "password", "passwd", "secret", "clientsecret",
		"clientkey", "privatekey", "apikey", "accesskey", "accesskeyid", "accesskeysecret", "token",
		"accesstoken", "refreshtoken", "authorization", "cookie", "cookies", "dsn":
		return true
	}
	return strings.HasSuffix(key, "password") || strings.HasSuffix(key, "secret") || strings.HasSuffix(key, "token")
}

func clean(value any) any { return cleanValue(value, false) }

func cleanValue(value any, resourceKey bool) any {
	switch v := value.(type) {
	case map[string]any:
		for key, item := range v {
			if sensitive(key) || strings.EqualFold(key, "key") && !(resourceKey && isResourceKey(item)) {
				v[key] = replacement
			} else {
				v[key] = cleanValue(item, false)
			}
		}
		return v
	case []any:
		for i := range v {
			v[i] = cleanValue(v[i], false)
		}
		return v
	case string:
		return Text(v)
	default:
		return value
	}
}

func isResourceKey(value any) bool {
	text, ok := value.(string)
	return ok && strings.HasPrefix(text, "/") && !strings.ContainsAny(text, "\r\n")
}

func fields(values []zapcore.Field) []zapcore.Field {
	encoder := zapcore.NewMapObjectEncoder()
	for _, field := range values {
		field.AddTo(encoder)
	}
	data, err := json.Marshal(encoder.Fields)
	if err != nil {
		return []zapcore.Field{zap.String("diagnostic", replacement)}
	}
	var value map[string]any
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.UseNumber()
	if decoder.Decode(&value) != nil {
		return []zapcore.Field{zap.String("diagnostic", replacement)}
	}
	cleanValue(value, true)
	result := make([]zapcore.Field, 0, len(value))
	for key, item := range value {
		result = append(result, zap.Reflect(key, item))
	}
	return result
}

type core struct{ zapcore.Core }

// Core filters entries and fields before forwarding to every output core.
func Core(output zapcore.Core) zapcore.Core {
	if _, ok := output.(*core); ok {
		return output
	}
	return &core{Core: output}
}

// With filters persistent logger fields.
func (c *core) With(values []zapcore.Field) zapcore.Core { return Core(c.Core.With(fields(values))) }

func redactEntry(entry zapcore.Entry) zapcore.Entry {
	entry.Message = Text(entry.Message)
	entry.LoggerName = Text(entry.LoggerName)
	entry.Stack = Text(entry.Stack)
	return entry
}

// Check preserves the checked output chain.
func (c *core) Check(entry zapcore.Entry, checked *zapcore.CheckedEntry) *zapcore.CheckedEntry {
	entry = redactEntry(entry)
	underlying := c.Core.Check(entry, nil)
	if underlying != nil {
		output := &checkedCore{Core: c.Core, checked: underlying}
		checked = checked.AddCore(entry, output)
		output.outer = checked
		return checked
	}
	return checked
}

// Write filters entries written directly.
func (c *core) Write(entry zapcore.Entry, values []zapcore.Field) error {
	return c.Core.Write(redactEntry(entry), fields(values))
}

// Keep the underlying checked cores so hooks, sampling and tee outputs retain their behavior.
type checkedCore struct {
	zapcore.Core
	checked *zapcore.CheckedEntry
	outer   *zapcore.CheckedEntry
}

// Write filters fields before dispatching to checked cores.
func (c *checkedCore) Write(entry zapcore.Entry, values []zapcore.Field) error {
	// Zap annotates the outer entry after Check; forward those annotations and its error output.
	c.checked.Entry = redactEntry(entry)
	c.checked.ErrorOutput = c.outer.ErrorOutput
	c.checked.Write(fields(values)...)
	return nil
}

// BeforeSend filters direct captures as well as logger-generated Sentry events.
func BeforeSend(event *sentry.Event, _ *sentry.EventHint) *sentry.Event {
	if event == nil {
		return nil
	}
	// Exception values are diagnostic text, unlike arbitrary values in user data containers.
	exceptionValues := make([]string, len(event.Exception))
	for i := range event.Exception {
		exceptionValues[i] = Text(event.Exception[i].Value)
	}
	data, err := json.Marshal(event)
	if err != nil {
		return nil
	}
	var value map[string]any
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.UseNumber()
	if decoder.Decode(&value) != nil {
		return nil
	}
	data, err = json.Marshal(clean(value))
	if err != nil {
		return nil
	}
	if json.Unmarshal(data, event) != nil {
		return nil
	}
	event.Attachments = nil
	for i := range event.Exception {
		event.Exception[i].Value = exceptionValues[i]
		stripFrameData(event.Exception[i].Stacktrace)
	}
	for i := range event.Threads {
		stripFrameData(event.Threads[i].Stacktrace)
	}
	return event
}

func stripFrameData(stacktrace *sentry.Stacktrace) {
	if stacktrace == nil {
		return
	}
	for i := range stacktrace.Frames {
		frame := &stacktrace.Frames[i]
		frame.Vars = nil
		frame.PreContext = nil
		frame.ContextLine = ""
		frame.PostContext = nil
	}
}
