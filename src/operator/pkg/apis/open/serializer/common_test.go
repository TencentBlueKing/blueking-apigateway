package serializer

import (
	"encoding/json"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"

	"operator/pkg/entity"
)

func TestStageScopedApisixResourcesPreservesSSLsFromEntity(t *testing.T) {
	resources := map[string]*entity.ApisixStageResource{
		"bk.release.gateway.stage": {
			SSLs: map[string]*entity.SSL{
				"ssl-1": {
					Cert: "cert",
					Key:  "key",
					Snis: []string{"example.com"},
				},
			},
		},
	}

	raw, err := json.Marshal(ResourceList(resources))
	require.NoError(t, err)
	assert.Contains(t, string(raw), `"ssls"`)
	assert.NotContains(t, string(raw), `"ssl":`)

	var got map[string]*entity.ApisixStageResource
	require.NoError(t, json.Unmarshal(raw, &got))

	require.Contains(t, got, "bk.release.gateway.stage")
	assert.Contains(t, got["bk.release.gateway.stage"].SSLs, "ssl-1")
}

func TestResourceDiagnosticResponseOmitsSecrets(t *testing.T) {
	const secret = "synthetic-private-data"
	upstream := &entity.UpstreamDef{TLS: &entity.UpstreamTLS{ClientCert: "client-certificate", ClientKey: secret}}
	plugins := map[string]any{
		"example-plugin": map[string]any{"provider": []any{map[string]any{"credential": secret}}},
	}
	stage := &entity.ApisixStageResource{
		Routes: map[string]*entity.Route{
			"route-1": {URI: "/example", Plugins: plugins, Upstream: upstream},
		},
		Services: map[string]*entity.Service{
			"service-1": {Plugins: plugins, Upstream: upstream},
		},
		SSLs: map[string]*entity.SSL{
			"ssl-1": {
				Cert: "certificate",
				Key:  secret,
				Keys: []string{secret},
				Snis: []string{"example.com"},
			},
		},
	}
	resources := map[string]*entity.ApisixStageResource{"bk.release.gateway.stage": stage}

	raw, err := json.Marshal(ResourceList(resources))
	require.NoError(t, err)

	for _, field := range []string{secret, `"client_key":`, `"key":`, `"keys":`, `"credential":`} {
		assert.NotContains(t, string(raw), field)
	}
	for _, field := range []string{"example.com", "certificate", "client-certificate", "/example", "example-plugin"} {
		assert.Contains(t, string(raw), field)
	}

	assert.Equal(t, secret, stage.SSLs["ssl-1"].Key)
	assert.Equal(t, []string{secret}, stage.SSLs["ssl-1"].Keys)
	assert.Equal(t, secret, upstream.TLS.ClientKey)
	assert.Contains(t, plugins["example-plugin"], "provider")
}
