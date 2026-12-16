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

package eventreporter

import (
	"bytes"
	"log"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/stretchr/testify/require"

	"operator/pkg/client"
	"operator/pkg/config"
	"operator/pkg/constant"
	"operator/pkg/entity"
)

// InitApisixClient runs once per process, so the server must outlive individual tests.
var probeRequests = make(chan chan struct{}, 1)

func TestMain(m *testing.M) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		respond := make(chan struct{})
		probeRequests <- respond
		select {
		case <-respond:
			_, _ = w.Write([]byte(`{"publish_id":1}`))
		case <-req.Context().Done():
		}
	}))
	defer server.Close()
	client.InitApisixClient(&config.Config{EventReporter: config.EventReporter{ApisixHost: server.URL}})
	m.Run()
}

func TestProbeTimeoutIgnoresLateSuccess(t *testing.T) {
	var logs bytes.Buffer
	original := log.Writer()
	log.SetOutput(&logs)
	defer log.SetOutput(original)
	previous := reporter
	defer func() { reporter = previous }()
	reporter = &Reporter{
		eventChain:   make(chan reportEvent, 2),
		versionProbe: versionProbe{chain: make(chan struct{}, 1), timeout: 100 * time.Millisecond},
	}
	release := &entity.ReleaseInfo{
		PublishId: 1,
		ResourceMetadata: entity.ResourceMetadata{
			Labels: &entity.LabelInfo{Gateway: "gateway", Stage: "stage", PublishId: "1"},
		},
	}
	stage := make(chan struct{}, 1)
	stage <- struct{}{}
	ReportLoadConfigurationResultEvent(t.Context(), release, stage)
	var respond chan struct{}
	select {
	case respond = <-probeRequests:
	case <-time.After(3 * time.Second):
		t.Fatal("probe did not start")
	}
	select {
	case event := <-reporter.eventChain:
		close(respond)
		require.Equal(t, constant.EventStatusFailure, event.status)
		require.Equal(t, "version publish probe timeout", event.detail["err_msg"])
	case <-time.After(3 * time.Second):
		close(respond)
		t.Fatal("missing timeout event")
	}
	// Reacquire the token to synchronize with the reporter's deferred cleanup.
	select {
	case stage <- struct{}{}:
	case <-time.After(time.Second):
		t.Fatal("probe did not release stage token")
	}
	select {
	case <-reporter.eventChain:
		t.Fatal("unexpected second probe event")
	case <-time.After(100 * time.Millisecond):
	}
	log.SetOutput(original)
	require.NotContains(t, logs.String(), "reportRecoveredPanic")
}
