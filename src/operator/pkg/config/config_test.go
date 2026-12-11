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

package config

import (
	"testing"

	"github.com/spf13/viper"
	"github.com/stretchr/testify/require"
)

func TestLoadGatewaySyncConcurrency(t *testing.T) {
	t.Run("default", func(t *testing.T) {
		cfg, err := Load(viper.New())
		require.NoError(t, err)
		require.Equal(t, 5, cfg.Operator.GatewaySyncConcurrency)
	})

	t.Run("override", func(t *testing.T) {
		v := viper.New()
		v.Set("operator.gatewaySyncConcurrency", 3)

		cfg, err := Load(v)
		require.NoError(t, err)
		require.Equal(t, 3, cfg.Operator.GatewaySyncConcurrency)
	})

	t.Run("non-positive override uses default", func(t *testing.T) {
		v := viper.New()
		v.Set("operator.gatewaySyncConcurrency", 0)

		cfg, err := Load(v)
		require.NoError(t, err)
		require.Equal(t, 5, cfg.Operator.GatewaySyncConcurrency)
	})
}

func TestLoadDiagnosticCredentials(t *testing.T) {
	t.Setenv("ENABLE_KMS", "false")

	t.Run("no built-in credentials", func(t *testing.T) {
		cfg, err := Load(viper.New())
		require.NoError(t, err)
		require.Empty(t, cfg.HttpServer.AuthPassword)
		require.Empty(t, cfg.HttpServer.Pprof)
		require.False(t, ResourceAuthEnabled("  "))
		require.False(t, ResourceAuthEnabled("DebugModel@bk"))
	})

	t.Run("separate configured credentials", func(t *testing.T) {
		v := viper.New()
		v.Set("httpServer.authPassword", "test-resource-password")
		v.Set("httpServer.pprof.username", "test-profiler")
		v.Set("httpServer.pprof.password", "test-pprof-password")

		cfg, err := Load(v)
		require.NoError(t, err)
		require.True(t, ResourceAuthEnabled(cfg.HttpServer.AuthPassword))
		require.Equal(
			t,
			PprofAuth{Username: "test-profiler", Password: "test-pprof-password"},
			cfg.HttpServer.Pprof,
		)
	})

	for _, tc := range []struct {
		name     string
		username string
		password string
	}{
		{name: "username only", username: "test-profiler"},
		{name: "password only", password: "test-pprof-password"},
		{name: "blank password", username: "test-profiler", password: "  "},
		{name: "invalid username", username: "test:profiler", password: "test-pprof-password"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			v := viper.New()
			v.Set("httpServer.pprof.username", tc.username)
			v.Set("httpServer.pprof.password", tc.password)

			_, err := Load(v)
			require.ErrorContains(t, err, "httpServer.pprof.")
		})
	}
}
