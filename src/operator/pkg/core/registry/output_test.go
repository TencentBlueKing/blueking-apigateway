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
)

func TestRegistryOutput(t *testing.T) {
	core, logs := observer.New(zap.DebugLevel)
	logger := zap.New(core).Sugar()
	payload := []byte(`{"id":"test-resource","key":"private-fixture","password":"plugin-fixture"`)
	source := &APIGWEtcdRegistry{logger: logger}
	_, err := source.extractResourceMetadata("/gateway/test/prod/ssl/test-resource", payload)
	require.Error(t, err)
	target := &ApisixEtcdRegistry{Prefix: "/apisix/ssls/", logger: logger}
	for _, eventType := range []mvccpb.Event_EventType{clientv3.EventTypePut, clientv3.EventTypeDelete} {
		kv := &mvccpb.KeyValue{Key: []byte("/apisix/ssls/test-resource"), Value: payload}
		err = target.handlerEvent(&clientv3.Event{Type: eventType, Kv: kv, PrevKv: kv})
		require.Error(t, err)
	}
	require.NotEmpty(t, logs.All())
	data, err := json.Marshal(logs.All())
	require.NoError(t, err)
	require.NotContains(t, string(data), "private-fixture")
	require.NotContains(t, string(data), "plugin-fixture")
	require.Contains(t, string(data), "test-resource")
}
