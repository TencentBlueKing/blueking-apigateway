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

package server

import (
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/DATA-DOG/go-sqlmock"
	"github.com/gin-gonic/gin"
	"github.com/jmoiron/sqlx"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"

	"core/pkg/config"
	"core/pkg/database"
	"core/pkg/logging"
	"core/pkg/middleware"
)

func TestNewRouter(t *testing.T) {
	cfg := &config.Config{}
	router := NewRouter(cfg)
	assert.NotNil(t, router)
}

type countingBody struct {
	io.Reader
	read int
}

func (b *countingBody) Read(p []byte) (int, error) {
	n, err := b.Reader.Read(p)
	b.read += n
	return n, err
}

func TestNewRouterRequestBodyLimit(t *testing.T) {
	logging.InitLogger(&config.Config{})
	const limit = 10 * 1024 * 1024
	for _, unknownLength := range []bool{false, true} {
		for _, size := range []int{0, limit - 1, limit, limit + 1, 2 * limit} {
			t.Run(fmt.Sprintf("size=%d/unknown=%t", size, unknownLength), func(t *testing.T) {
				router := NewRouter(&config.Config{})
				body := &countingBody{Reader: strings.NewReader(strings.Repeat("a", size))}
				req := httptest.NewRequest(http.MethodGet,
					"/api/v1/micro-gateway/test/public_keys/", body)
				if !unknownLength {
					req.ContentLength = int64(size)
				}
				w := httptest.NewRecorder()
				router.ServeHTTP(w, req)
				if size > limit {
					assert.Equal(t, http.StatusRequestEntityTooLarge, w.Code)
					assert.LessOrEqual(t, body.read, limit+1)
					if !unknownLength {
						assert.Zero(t, body.read)
					}
				} else {
					assert.Equal(t, http.StatusUnauthorized, w.Code)
				}
			})
		}
	}
}

func TestNewRouterRestoresRequestBody(t *testing.T) {
	logging.InitLogger(&config.Config{})
	router := NewRouter(&config.Config{})
	called := false
	router.POST("/body", middleware.APILogger(), func(c *gin.Context) {
		called = true
		body, err := io.ReadAll(c.Request.Body)
		require.NoError(t, err)
		assert.Equal(t, strings.Repeat("a", 10*1024*1024), string(body))
		c.Status(http.StatusNoContent)
	})
	req := httptest.NewRequest(http.MethodPost, "/body", strings.NewReader(strings.Repeat("a", 10*1024*1024)))
	w := httptest.NewRecorder()
	router.ServeHTTP(w, req)
	assert.True(t, called)
	assert.Equal(t, http.StatusNoContent, w.Code)
}

func TestNewRouterOversizedBodyAbortsHandler(t *testing.T) {
	logging.InitLogger(&config.Config{})
	router := NewRouter(&config.Config{})
	called := false
	router.POST("/body", middleware.APILogger(), func(c *gin.Context) {
		called = true
		c.Status(http.StatusOK)
	})
	body := &countingBody{Reader: strings.NewReader(strings.Repeat("a", 20*1024*1024))}
	req := httptest.NewRequest(http.MethodPost, "/body", body)
	req.ContentLength = -1
	req.TransferEncoding = []string{"chunked"}
	w := httptest.NewRecorder()
	router.ServeHTTP(w, req)
	assert.Equal(t, http.StatusRequestEntityTooLarge, w.Code)
	assert.False(t, called)
	assert.LessOrEqual(t, body.read, 10*1024*1024+1)
}

func TestHealthz(t *testing.T) {
	logging.InitLogger(&config.Config{})
	db, mock, err := sqlmock.New(sqlmock.MonitorPingsOption(true))
	require.NoError(t, err)
	previous := database.DefaultDBClient
	database.DefaultDBClient = &database.DBClient{DB: sqlx.NewDb(db, "mysql")}
	t.Cleanup(func() {
		database.DefaultDBClient = previous
		mock.ExpectClose()
		assert.NoError(t, db.Close())
	})
	router := NewRouter(&config.Config{})
	check := func(code int, body string) {
		t.Helper()
		w := httptest.NewRecorder()
		router.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/healthz", nil))
		assert.Equal(t, code, w.Code)
		assert.JSONEq(t, body, w.Body.String())
		require.NoError(t, mock.ExpectationsWereMet())
	}

	mock.ExpectPing()
	check(http.StatusOK, `{"status":"ok"}`)

	mock.ExpectPing().WillReturnError(fmt.Errorf("internal database error"))
	check(http.StatusInternalServerError, `{"status":"unhealthy"}`)

	mock.ExpectPing().WillDelayFor(5 * time.Second)
	start := time.Now()
	check(http.StatusInternalServerError, `{"status":"unhealthy"}`)
	assert.Less(t, time.Since(start), 4*time.Second)
}
