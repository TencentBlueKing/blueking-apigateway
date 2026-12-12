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

package logredact

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"testing"
	"time"

	"github.com/getsentry/sentry-go"
	"github.com/stretchr/testify/require"
	"go.uber.org/zap"
	"go.uber.org/zap/zapcore"
	"go.uber.org/zap/zaptest/observer"
)

func TestText(t *testing.T) {
	for _, text := range []string{
		`password="text-fixture with spaces" gateway=test`,
		`{"client_key":"text-fixture"}`,
		"Authorization: Bearer text-fixture",
		"-----BEGIN RSA PRIVATE KEY-----\ntext-fixture\n-----END RSA PRIVATE KEY-----",
		"-----BEGIN PRIVATE KEY-----\ntext-fixture",
	} {
		require.NotContains(t, Text(text), "text-fixture")
	}
	require.Equal(t, "gateway=test stage=prod", Text("gateway=test stage=prod"))
}

func TestJSONErrorText(t *testing.T) {
	for _, test := range []struct {
		name    string
		message string
		want    string
	}{
		{
			name: "input excerpts",
			message: `ID: ReadString: expects string, error found in #10 byte of ...|fixture|..., ` +
				`bigger context ...|private-fixture|...`,
			want: "ID: ReadString: expects string",
		},
		{name: "no excerpts", message: "unexpected EOF", want: "unexpected EOF"},
		{name: "credential assignment", message: "password=private-fixture", want: "password=[REDACTED]"},
		{
			name:    "private key",
			message: "-----BEGIN PRIVATE KEY-----\nprivate-fixture\n-----END PRIVATE KEY-----",
			want:    "[REDACTED]",
		},
	} {
		t.Run(test.name, func(t *testing.T) {
			require.Equal(t, test.want, JSONErrorText(errors.New(test.message)))
		})
	}
}

func TestCoreOutput(t *testing.T) {
	output, logs := observer.New(zap.DebugLevel)
	logger := zap.New(
		Core(output),
	).With(
		zap.String("gateway", "test-gateway"),
		zap.String("client_key", "inherited-fixture"),
	)
	logger.Debug("sync", zap.String("key", "/apisix/routes/test"), zap.Any("details", map[string]any{
		"list": []any{map[string]any{"Key": "nested-fixture", "api-key": "plugin-fixture"}},
	}), zap.Any("content", map[string]any{"arbitrary": "content-fixture"}))
	data, err := json.Marshal(logs.All())
	require.NoError(t, err)
	for _, secret := range []string{"inherited-fixture", "nested-fixture", "plugin-fixture", "content-fixture"} {
		require.NotContains(t, string(data), secret)
	}
	require.Contains(t, string(data), "test-gateway")
	require.Contains(t, string(data), "/apisix/routes/test")
}

type captureTransport struct{ events []*sentry.Event }

func (t *captureTransport) Configure(sentry.ClientOptions)        {}
func (t *captureTransport) SendEvent(event *sentry.Event)         { t.events = append(t.events, event) }
func (t *captureTransport) Flush(time.Duration) bool              { return true }
func (t *captureTransport) FlushWithContext(context.Context) bool { return true }
func (t *captureTransport) Close()                                {}

func TestDirectSentryCapture(t *testing.T) {
	transport := &captureTransport{}
	client, err := sentry.NewClient(sentry.ClientOptions{
		Dsn: "https://public@example.com/1", Transport: transport, BeforeSend: BeforeSend,
	})
	require.NoError(t, err)
	hub := sentry.NewHub(client, sentry.NewScope())
	event := sentry.NewEvent()
	event.Message = "failed client_secret=message-fixture"
	event.Extra = map[string]any{"gateway": "test-gateway", "config": map[string]any{"arbitrary": "config-fixture"}}
	event.Tags = map[string]string{"api_key": "tag-fixture"}
	event.Breadcrumbs = []*sentry.Breadcrumb{{Message: "password=breadcrumb-fixture"}}
	event.Exception = []sentry.Exception{{Type: "failure", Value: "password=exception-fixture"}}
	event.Request = &sentry.Request{Headers: map[string]string{"Authorization": "Bearer header-fixture"}}
	hub.CaptureEvent(event)
	require.Len(t, transport.events, 1)
	data, err := json.Marshal(transport.events[0])
	require.NoError(t, err)
	for _, secret := range []string{"message-fixture", "config-fixture", "tag-fixture", "breadcrumb-fixture", "exception-fixture", "header-fixture"} {
		require.NotContains(t, string(data), secret)
	}
	require.Contains(t, string(data), "test-gateway")
}

func TestCoreHooksAndSampling(t *testing.T) {
	output, logs := observer.New(zap.DebugLevel)
	var messages []string
	hooked := zapcore.RegisterHooks(output, func(entry zapcore.Entry) error {
		messages = append(messages, entry.Message)
		return nil
	})
	sampled := zapcore.NewSamplerWithOptions(hooked, time.Hour, 1, 0)
	logger := zap.New(Core(sampled))
	logger.Error("password=hook-fixture")
	logger.Error("password=hook-fixture")
	require.Len(t, logs.All(), 1)
	require.Len(t, messages, 1)
	require.NotContains(t, messages[0], "hook-fixture")
}

func TestCoreKeepsResourceIdentity(t *testing.T) {
	core, logs := observer.New(zap.DebugLevel)
	logger := zap.New(Core(core))
	logger.Info("sync", zap.Int64("release_id", 9007199254740993), zap.String("resource_id", "resource-1"))
	data, err := json.Marshal(logs.All())
	require.NoError(t, err)
	require.Contains(t, string(data), "9007199254740993")
	require.Contains(t, string(data), "resource-1")
}

func TestCoreCallerAndStack(t *testing.T) {
	first, firstLogs := observer.New(zap.DebugLevel)
	second, secondLogs := observer.New(zap.DebugLevel)
	var hookEntry zapcore.Entry
	output := zapcore.RegisterHooks(zapcore.NewTee(first, second), func(entry zapcore.Entry) error {
		hookEntry = entry
		return nil
	})
	logger := zap.New(Core(output), zap.AddCaller(), zap.AddStacktrace(zap.ErrorLevel))
	checked := logger.Check(zap.ErrorLevel, "sync failed password=caller-fixture")
	require.NotNil(t, checked)
	checked.Stack += "\nclient_secret=stack-fixture"
	checked.Write()
	for _, logs := range []*observer.ObservedLogs{firstLogs, secondLogs} {
		require.Len(t, logs.All(), 1)
		entry := logs.All()[0].Entry
		require.True(t, entry.Caller.Defined)
		require.Contains(t, entry.Caller.File, "redact_test.go")
		require.Positive(t, entry.Caller.Line)
		require.Contains(t, entry.Stack, "TestCoreCallerAndStack")
		require.NotContains(t, entry.Stack, "stack-fixture")
		require.NotContains(t, entry.Message, "caller-fixture")
		require.Equal(t, entry, hookEntry)
	}
}

type failingWriter struct{ writes int }

func (w *failingWriter) Write([]byte) (int, error) {
	w.writes++
	return 0, errors.New("fixture output unavailable")
}

func (w *failingWriter) Sync() error { return nil }

func TestCoreWriteFailure(t *testing.T) {
	writer := &failingWriter{}
	var diagnostics bytes.Buffer
	output, logs := observer.New(zap.DebugLevel)
	failed := zapcore.NewCore(zapcore.NewJSONEncoder(zap.NewProductionEncoderConfig()), writer, zap.DebugLevel)
	logger := zap.New(Core(zapcore.NewTee(failed, output)), zap.ErrorOutput(zapcore.AddSync(&diagnostics)))
	logger.Error("sync failed password=write-fixture")
	require.Equal(t, 1, writer.writes)
	require.Len(t, logs.All(), 1)
	require.Contains(t, diagnostics.String(), "write error")
	require.Contains(t, diagnostics.String(), "fixture output unavailable")
	require.NotContains(t, logs.All()[0].Message, "write-fixture")
}

func TestSentryExceptionDiagnostics(t *testing.T) {
	event := sentry.NewEvent()
	event.Exception = []sentry.Exception{
		{Type: "SyncError", Value: "sync failed for gateway=test"},
		{Type: "SyncError", Value: "sync failed password=exception-fixture"},
	}
	event.Extra = map[string]any{"value": "extra-fixture", "nested": map[string]any{"value": "nested-fixture"}}
	result := BeforeSend(event, nil)
	require.NotNil(t, result)
	require.Equal(t, "sync failed for gateway=test", result.Exception[0].Value)
	require.Equal(t, "sync failed password=[REDACTED]", result.Exception[1].Value)
	data, err := json.Marshal(result)
	require.NoError(t, err)
	for _, fixture := range []string{"exception-fixture", "extra-fixture", "nested-fixture"} {
		require.NotContains(t, string(data), fixture)
	}
}
