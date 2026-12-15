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

package logging

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/getsentry/sentry-go"
	"github.com/stretchr/testify/require"
	"github.com/tchap/zapext/v2/zapsentry"
	"go.uber.org/zap"
	"go.uber.org/zap/zapcore"
	"go.uber.org/zap/zaptest/observer"
	ctrl "sigs.k8s.io/controller-runtime"

	"operator/pkg/config"
	"operator/pkg/utils/logredact"
)

func TestLoggerOutput(t *testing.T) {
	core, logs := observer.New(zap.DebugLevel)
	defaultLogger = zap.New(core)
	t.Cleanup(func() { defaultLogger = nil })
	logger := GetLogger().With("gateway", "test-gateway", "password", "inherited-fixture")
	logger.Errorf("failed: client_key=%s", "message-fixture")
	logger.Errorw("sync failed", "stage", "prod", "config", map[string]any{"arbitrary": "payload-fixture"})
	for _, entry := range logs.All() {
		data, err := json.Marshal(entry)
		require.NoError(t, err)
		for _, value := range []string{"inherited-fixture", "message-fixture", "payload-fixture"} {
			require.NotContains(t, string(data), value)
		}
		require.Equal(t, "test-gateway", entry.ContextMap()["gateway"])
	}
	require.Equal(t, "prod", logs.All()[1].ContextMap()["stage"])
}

type eventTransport struct{ events []*sentry.Event }

func (t *eventTransport) Configure(sentry.ClientOptions)        {}
func (t *eventTransport) SendEvent(event *sentry.Event)         { t.events = append(t.events, event) }
func (t *eventTransport) Flush(time.Duration) bool              { return true }
func (t *eventTransport) Close()                                {}
func (t *eventTransport) FlushWithContext(context.Context) bool { return true }

func TestSentryOutput(t *testing.T) {
	transport := &eventTransport{}
	client, err := sentry.NewClient(
		sentry.ClientOptions{
			Dsn:        "https://public@example.com/1",
			Transport:  transport,
			BeforeSend: logredact.BeforeSend,
		},
	)
	require.NoError(t, err)
	oldClient := sentry.CurrentHub().Client()
	sentry.CurrentHub().BindClient(client)
	t.Cleanup(func() { sentry.CurrentHub().BindClient(oldClient) })
	cfg := &config.Config{}
	cfg.Sentry.ReportLevel = int(zap.ErrorLevel)
	core, err := newSentryLogCore(cfg)
	require.NoError(t, err)
	defaultLogger = zap.New(core)
	t.Cleanup(func() { defaultLogger = nil })
	GetLogger().With(
		"gateway",
		"test-gateway",
		"api_key",
		"field-fixture",
	).Errorf(
		"failed password=%s",
		"message-fixture",
	)
	require.Len(t, transport.events, 1)
	require.Len(t, transport.events[0].Exception, 1)
	require.Equal(t, "failed password=[REDACTED]", transport.events[0].Exception[0].Value)
	data, err := json.Marshal(transport.events[0])
	require.NoError(t, err)
	require.NotContains(t, string(data), "field-fixture")
	require.NotContains(t, string(data), "message-fixture")
	require.Contains(t, string(data), "test-gateway")
	// Ensure the underlying Sentry core still accepts ordinary entries.
	require.True(t, zapsentry.NewCore(zap.ErrorLevel, client).Enabled(zapcore.ErrorLevel))
}

func TestConfiguredLoggerOutput(t *testing.T) {
	cfg := &config.Config{}
	path := t.TempDir()
	settings := map[string]string{"path": path, "name": "operator.log"}
	cfg.Logger.Default = config.LogConfig{Level: "debug", Writer: "file", Settings: settings}
	cfg.Logger.Controller = cfg.Logger.Default
	Init(cfg)
	t.Cleanup(func() { defaultLogger = nil })
	GetLogger().With("gateway", "test-gateway", "password", "system-fixture").Error("sync failed")
	ctrl.Log.WithName("controller").Error(nil, "controller sync failed", "password", "controller-fixture")
	require.NoError(t, defaultLogger.Sync())
	data, err := os.ReadFile(filepath.Join(path, "operator.log"))
	require.NoError(t, err)
	require.NotContains(t, string(data), "system-fixture")
	require.NotContains(t, string(data), "controller-fixture")
	require.Contains(t, string(data), "test-gateway")
	require.Contains(t, string(data), "init_test.go:")
	require.Contains(t, string(data), "TestConfiguredLoggerOutput")
}
