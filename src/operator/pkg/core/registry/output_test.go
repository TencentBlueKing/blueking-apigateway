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

package registry

import (
	"encoding/json"
	"testing"

	"github.com/stretchr/testify/require"
	"go.etcd.io/etcd/api/v3/mvccpb"
	clientv3 "go.etcd.io/etcd/client/v3"
	"go.uber.org/zap"
	"go.uber.org/zap/zaptest/observer"

	"operator/pkg/utils/logredact"
)

func TestRegistryOutput(t *testing.T) {
	core, logs := observer.New(zap.DebugLevel)
	logger := zap.New(logredact.Core(core)).Sugar()
	payload := []byte(`{"id":"test-resource","key":"private-fixture","password":"plugin-fixture"`)
	source := &APIGWEtcdRegistry{logger: logger}
	_, err := source.extractResourceMetadata("/gateway/test/prod/ssl/test-resource", payload)
	require.Error(t, err)
	assertParseError(t, err, "isObjectEnd")
	assertRegistryOutput(t, logs.TakeAll(), "/gateway/test/prod/ssl/test-resource")
	target := &ApisixEtcdRegistry{Prefix: "/apisix/ssls/", logger: logger}
	for _, eventType := range []mvccpb.Event_EventType{clientv3.EventTypePut, clientv3.EventTypeDelete} {
		kv := &mvccpb.KeyValue{Key: []byte("/apisix/ssls/test-resource"), Value: payload}
		err = target.handlerEvent(&clientv3.Event{Type: eventType, Kv: kv, PrevKv: kv})
		require.Error(t, err)
		assertParseError(t, err, "struct Decode: expect }")
		assertRegistryOutput(t, logs.TakeAll(), "/apisix/ssls/test-resource")
	}
}

func TestRegistryParseErrorDiagnostics(t *testing.T) {
	logger := zap.NewNop().Sugar()
	payload := []byte(`{"key":"private-fixture","id":123,"password":"plugin-fixture"}`)
	source := &APIGWEtcdRegistry{logger: logger}
	_, err := source.extractResourceMetadata("/gateway/test/prod/ssl/test-resource", payload)
	require.Error(t, err)
	assertParseError(t, err, "ReadString")
	_, err = source.ValueToStageReleaseInfo(&clientv3.GetResponse{Kvs: []*mvccpb.KeyValue{
		{Key: []byte("/gateway/test/prod/_bk_release/test-resource"), Value: payload},
	}})
	require.Error(t, err)
	assertParseError(t, err, "ReadString")
	for _, kind := range []string{"routes", "services", "ssls", "plugin_metadata"} {
		t.Run(kind, func(t *testing.T) {
			target := &ApisixEtcdRegistry{Prefix: "/apisix/" + kind + "/", logger: logger}
			_, err := target.parseResource([]byte(target.Prefix+"test-resource"), payload)
			require.Error(t, err)
			assertParseError(t, err, "ReadString")
		})
	}
}

func TestRegistryNumericParseErrorOutput(t *testing.T) {
	core, logs := observer.New(zap.DebugLevel)
	target := &ApisixEtcdRegistry{Prefix: "/apisix/routes/", logger: zap.New(logredact.Core(core)).Sugar()}
	kv := &mvccpb.KeyValue{
		Key:   []byte("/apisix/routes/test-resource"),
		Value: []byte(`{"id":"test-resource","plugins":{"key-auth":{"key":1e123456789}}}`),
	}
	err := target.handlerEvent(&clientv3.Event{Type: clientv3.EventTypePut, Kv: kv})
	require.Error(t, err)
	require.Contains(t, err.Error(), "strconv.ParseFloat")
	require.Contains(t, err.Error(), "value out of range")
	require.NotContains(t, err.Error(), "1e123456789")
	data, marshalErr := json.Marshal(logs.All())
	require.NoError(t, marshalErr)
	require.NotContains(t, string(data), "1e123456789")
}

func assertParseError(t *testing.T, err error, operation string) {
	t.Helper()
	require.Contains(t, err.Error(), operation)
	require.NotContains(t, err.Error(), "*errors.errorString")
	require.NotContains(t, err.Error(), "private-fixture")
	require.NotContains(t, err.Error(), "plugin-fixture")
	require.NotContains(t, err.Error(), "bigger context")
}

func assertRegistryOutput(t *testing.T, entries []observer.LoggedEntry, key string) {
	t.Helper()
	require.NotEmpty(t, entries)
	for _, entry := range entries {
		require.Equal(t, key, entry.ContextMap()["key"])
	}
	data, err := json.Marshal(entries)
	require.NoError(t, err)
	require.NotContains(t, string(data), "private-fixture")
	require.NotContains(t, string(data), "plugin-fixture")
	require.Contains(t, string(data), "test-resource")
}
