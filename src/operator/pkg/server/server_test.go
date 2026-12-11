package server

import (
	"context"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"

	"github.com/gin-gonic/gin"
	"github.com/prometheus/client_golang/prometheus"
	"github.com/stretchr/testify/require"

	"operator/pkg/config"
	"operator/pkg/constant"
)

func TestDiagnosticEndpointsUseSeparateCredentials(t *testing.T) {
	gin.SetMode(gin.TestMode)

	s := NewServer(nil, nil, nil, nil)
	require.NoError(t, s.Run(context.Background(), &config.Config{
		Debug: false,
		HttpServer: config.HttpServer{
			AuthPassword: "test-resource-password",
			Pprof: config.PprofAuth{
				Username: "test-profiler",
				Password: "test-pprof-password",
			},
		},
	}))

	for _, tc := range []struct {
		name     string
		path     string
		username string
		password string
		want     int
	}{
		{name: "pprof without credentials", path: "/debug/pprof/", want: http.StatusUnauthorized},
		{
			name: "pprof with resource credentials", path: "/debug/pprof/", username: constant.ApiAuthAccount,
			password: "test-resource-password", want: http.StatusUnauthorized,
		},
		{
			name: "pprof with its own credentials", path: "/debug/pprof/", username: "test-profiler",
			password: "test-pprof-password", want: http.StatusOK,
		},
		{
			name: "resources with pprof credentials", path: "/v1/open/leader/", username: "test-profiler",
			password: "test-pprof-password", want: http.StatusUnauthorized,
		},
		{
			name: "resources with their own credentials", path: "/v1/open/leader/", username: constant.ApiAuthAccount,
			password: "test-resource-password", want: http.StatusOK,
		},
	} {
		t.Run(tc.name, func(t *testing.T) {
			w := httptest.NewRecorder()
			req := httptest.NewRequest(http.MethodGet, tc.path, nil)
			if tc.username != "" {
				req.SetBasicAuth(tc.username, tc.password)
			}

			s.mux.ServeHTTP(w, req)
			require.Equal(t, tc.want, w.Code)
		})
	}
}

func TestResourceDiagnosticsDisabledWithoutPassword(t *testing.T) {
	gin.SetMode(gin.TestMode)

	s := NewServer(nil, nil, nil, nil)
	s.RegisterMetric(prometheus.NewRegistry())
	require.NoError(t, s.Run(context.Background(), &config.Config{}))

	for path, want := range map[string]int{
		"/v1/open/leader/": http.StatusNotFound,
		"/ping":            http.StatusOK,
		"/healthz":         http.StatusOK,
		"/metrics":         http.StatusOK,
		"/debug/pprof/":    http.StatusUnauthorized,
	} {
		recorder := httptest.NewRecorder()
		s.mux.ServeHTTP(recorder, httptest.NewRequest(http.MethodGet, path, nil))
		require.Equal(t, want, recorder.Code, "GET %s", path)
	}
}

func TestPprofGeneratesCredentialsForEachServer(t *testing.T) {
	gin.SetMode(gin.TestMode)

	first, firstAuth := startServerWithGeneratedPprofAuth(t)
	second, secondAuth := startServerWithGeneratedPprofAuth(t)
	if firstAuth.Username == secondAuth.Username || firstAuth.Password == secondAuth.Password {
		t.Fatal("pprof credentials must be generated for each server")
	}

	for _, tc := range []struct {
		server *Server
		want   int
	}{
		{server: first, want: http.StatusOK},
		{server: second, want: http.StatusUnauthorized},
	} {
		w := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodGet, "/debug/pprof/", nil)
		req.SetBasicAuth(firstAuth.Username, firstAuth.Password)
		tc.server.mux.ServeHTTP(w, req)
		require.Equal(t, tc.want, w.Code)
	}
}

func startServerWithGeneratedPprofAuth(t *testing.T) (*Server, config.PprofAuth) {
	t.Helper()

	logFile, err := os.CreateTemp(t.TempDir(), "startup-*.log")
	require.NoError(t, err)
	t.Cleanup(func() { require.NoError(t, logFile.Close()) })

	s := NewServer(nil, nil, nil, nil)
	func() {
		stdout := os.Stdout
		os.Stdout = logFile
		defer func() { os.Stdout = stdout }()
		require.NoError(t, s.Run(context.Background(), &config.Config{}))
	}()

	data, err := os.ReadFile(logFile.Name())
	require.NoError(t, err)
	line, ok := strings.CutPrefix(
		strings.TrimSpace(string(data)),
		"Generated pprof credentials for this process: username=",
	)
	if !ok {
		t.Fatal("generated pprof credentials missing from startup log")
	}
	username, password, found := strings.Cut(line, " password=")
	if !found || username == "" || password == "" {
		t.Fatal("startup log must contain both generated credentials")
	}
	return s, config.PprofAuth{Username: username, Password: password}
}
