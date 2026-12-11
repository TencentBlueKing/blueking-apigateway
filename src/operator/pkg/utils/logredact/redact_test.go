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
	"context"
	"encoding/json"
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
