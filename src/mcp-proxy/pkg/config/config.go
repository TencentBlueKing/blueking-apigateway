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

// Package config is the config for the whole project
package config

import (
	"errors"
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/spf13/viper"
)

// G ...
var G *Config

// Server is the config for http server
type Server struct {
	Host string
	Port int

	GraceTimeout int64

	ReadTimeout       int // Retained for configuration compatibility; not applied to streaming requests.
	WriteTimeout      int // Retained for configuration compatibility; not applied to streaming responses.
	ReadHeaderTimeout int // Seconds allowed to read request headers; defaults to 10.
	IdleTimeout       int // Seconds to wait between keep-alive requests; defaults to 180.
}

// GetReadHeaderTimeout returns the header read timeout with its default.
func (s Server) GetReadHeaderTimeout() time.Duration {
	if s.ReadHeaderTimeout <= 0 {
		return 10 * time.Second
	}
	return time.Duration(s.ReadHeaderTimeout) * time.Second
}

// GetIdleTimeout returns the keep-alive idle timeout with its default.
func (s Server) GetIdleTimeout() time.Duration {
	if s.IdleTimeout <= 0 {
		return 180 * time.Second
	}
	return time.Duration(s.IdleTimeout) * time.Second
}

// LogConfig is the detail config for a logger
type LogConfig struct {
	Level    string
	Writer   string
	Settings map[string]string
	Buffered bool
	// 日志脱敏
	Desensitization DesensitizationConfig
}

// DesensitizationConfig ...
type DesensitizationConfig struct {
	// 脱敏日志开关
	Enabled bool
	// 敏感字段列表
	Fields []DesensitizationFiled
}

// DesensitizationFiled ...
type DesensitizationFiled struct {
	// 敏感字段所属的 filed key
	Key string
	// 敏感字段 JsonPath
	JsonPath []string
}

// Logger is the config for all logger, including default logger and api
type Logger struct {
	Default  LogConfig
	API      LogConfig
	Audit    LogConfig
	Database LogConfig
}

// TLS is the config for tls
type TLS struct {
	Enabled     bool
	CertCaFile  string
	CertFile    string
	CertKeyFile string
	// for testing only, default false is secure;
	// if set true will skip hostname verification, don't enable it in production
	InsecureSkipVerify bool
}

// Database is the config for database connection
type Database struct {
	ID       string
	Host     string
	Port     int
	User     string
	Password string
	Name     string

	MaxOpenConns          int
	MaxIdleConns          int
	ConnMaxLifetimeSecond int
	// tls
	TLS TLS
}

// DSN ...
func (d *Database) DSN() string {
	dsn := fmt.Sprintf(
		"%s:%s@tcp(%s:%d)/%s?parseTime=true",
		d.User,
		d.Password,
		d.Host,
		d.Port,
		d.Name,
	)
	// 添加TLS配置参数
	if d.TLS.Enabled {
		dsn = fmt.Sprintf("%s&tls=%s", dsn, d.TLSCfgName())
	}

	return dsn
}

// MaskedDSN identifies the database without credentials or connection options.
func (d *Database) MaskedDSN() string {
	return fmt.Sprintf("%s:%d/%s", d.Host, d.Port, d.Name)
}

// TLSCfgName mysql tls 配置名称
func (d *Database) TLSCfgName() string {
	return "custom"
}

// Sentry is the config for sentry
type Sentry struct {
	DSN            string
	ReportLogLevel int
}

// Tracing is the config for trace
type Tracing struct {
	Enable       bool
	Endpoint     string
	Type         string
	Token        string
	Sampler      string
	SamplerRatio float64
	ServiceName  string
	Instrument   Instrument
}

// Instrument  is the config for trace
type Instrument struct {
	GinAPI bool
	DbAPI  bool
	McpAPI bool
}

// BkAIDevTrace is the config for BKAIDev agent trace reporting.
// It uses an independent OTLP/HTTP endpoint, fully isolated from the project's own tracing.
type BkAIDevTrace struct {
	Enable      bool
	Endpoint    string
	ServiceName string
	Token       string
}

// Transport is the config for the shared HTTP transport used by tool calls.
type Transport struct {
	InsecureSkipVerify    bool
	MaxIdleConns          int
	MaxIdleConnsPerHost   int
	IdleConnTimeoutSecond int
}

// LogTruncate default values.
const (
	defaultAuditLogMaxBodySize          = 4096
	defaultAuditLogMaxResponseSize      = 4096
	defaultAuditLogMaxErrorResponseSize = 16384
	defaultAPILogRequestSize            = 2048
	defaultAPILogResponseSize           = 1024
	defaultAPILogErrorRespSize          = 4096
)

// LogTruncate is the config for log truncation limits.
// NOTE: All size limits are measured in string length (number of characters), not bytes.
// For ASCII content this equals the byte count, but for multi-byte characters (e.g. CJK)
// the actual byte size may be larger.
type LogTruncate struct {
	// AuditLogMaxBodySize limits the audit log body size for tool call requests and body params (string length).
	// Defaults to 4096 if not set.
	AuditLogMaxBodySize int
	// AuditLogMaxResponseSize limits the audit log response size for successful (2xx) tool call responses
	// (string length). Defaults to 4096 if not set.
	AuditLogMaxResponseSize int
	// AuditLogMaxErrorResponseSize limits the audit log response size for failed (non-2xx) tool call
	// responses (string length). Failure responses get a larger budget so troubleshooting info such as
	// upstream error bodies is not truncated. Defaults to 16384 if not set.
	AuditLogMaxErrorResponseSize int
	// APILogRequestSize limits the MCP API log request params size (string length).
	// Defaults to 2048 if not set.
	APILogRequestSize int
	// APILogResponseSize limits the MCP API log response size for normal responses (string length).
	// Defaults to 1024 if not set.
	APILogResponseSize int
	// APILogErrorResponseSize limits the MCP API log response size for error responses (string length).
	// Defaults to 4096 if not set.
	APILogErrorResponseSize int
}

// GetAuditLogMaxBodySize returns AuditLogMaxBodySize with a safe default fallback.
func (l LogTruncate) GetAuditLogMaxBodySize() int {
	if l.AuditLogMaxBodySize <= 0 {
		return defaultAuditLogMaxBodySize
	}
	return l.AuditLogMaxBodySize
}

// GetAuditLogMaxResponseSize returns AuditLogMaxResponseSize with a safe default fallback.
func (l LogTruncate) GetAuditLogMaxResponseSize() int {
	if l.AuditLogMaxResponseSize <= 0 {
		return defaultAuditLogMaxResponseSize
	}
	return l.AuditLogMaxResponseSize
}

// GetAuditLogMaxErrorResponseSize returns AuditLogMaxErrorResponseSize with a safe default fallback.
func (l LogTruncate) GetAuditLogMaxErrorResponseSize() int {
	if l.AuditLogMaxErrorResponseSize <= 0 {
		return defaultAuditLogMaxErrorResponseSize
	}
	return l.AuditLogMaxErrorResponseSize
}

// GetAPILogRequestSize returns APILogRequestSize with a safe default fallback.
func (l LogTruncate) GetAPILogRequestSize() int {
	if l.APILogRequestSize <= 0 {
		return defaultAPILogRequestSize
	}
	return l.APILogRequestSize
}

// GetAPILogResponseSize returns APILogResponseSize with a safe default fallback.
func (l LogTruncate) GetAPILogResponseSize() int {
	if l.APILogResponseSize <= 0 {
		return defaultAPILogResponseSize
	}
	return l.APILogResponseSize
}

// GetAPILogErrorResponseSize returns APILogErrorResponseSize with a safe default fallback.
func (l LogTruncate) GetAPILogErrorResponseSize() int {
	if l.APILogErrorResponseSize <= 0 {
		return defaultAPILogErrorRespSize
	}
	return l.APILogErrorResponseSize
}

// McpServer ...
type McpServer struct {
	// the interval of mcp server reload
	Interval                    time.Duration
	BkApiUrlTmpl                string
	MessageUrlFormat            string
	MessageApplicationUrlFormat string
	InnerJwtExpireTime          time.Duration
	EncryptKey                  string
	CryptoNonce                 string
	// EnableProtocol20260728 enables MCP protocol 2026-07-28 for Streamable HTTP by default.
	EnableProtocol20260728 bool
	// MaxConcurrentPrefetch limits the number of concurrent goroutines when prefetching server configs.
	// Defaults to 20 if not set.
	MaxConcurrentPrefetch int
	// Transport is the config for the shared HTTP transport used by upstream tool calls.
	Transport Transport
	// LogTruncate configures log truncation limits for audit and API logs.
	LogTruncate LogTruncate
}

// Metric is the config for metric/prometheus
type Metric struct {
	// NamePrefix is the prefix for all metric names.
	// This should be aligned with the dashboard's PROMETHEUS_METRIC_NAME_PREFIX
	// so that PromQL queries from the dashboard can match these metrics.
	// Can be overridden by the PROMETHEUS_METRIC_NAME_PREFIX environment variable.
	// Default: "bk_apigateway_"
	NamePrefix string
}

// DerivePublicPathPrefix extracts the client-visible path prefix from a message URL format string
// by taking the segment before the first "%" placeholder and trimming the trailing slash.
//
// Examples:
//
//	"/prod/api/v2/mcp-servers/%s/sse/message"             → "/prod/api/v2/mcp-servers"
//	"/prod/api/v2/mcp-servers/%s/application/sse/message" → "/prod/api/v2/mcp-servers"
//	"/%s/sse"                                             → "" (no meaningful prefix)
func DerivePublicPathPrefix(messageURLFormat string) string {
	messageURLFormat = strings.TrimSpace(messageURLFormat)
	if messageURLFormat == "" {
		return ""
	}
	i := strings.Index(messageURLFormat, "%")
	if i <= 0 {
		return ""
	}
	prefix := strings.TrimSuffix(messageURLFormat[:i], "/")
	if prefix == "" {
		return ""
	}
	if !strings.HasPrefix(prefix, "/") {
		prefix = "/" + prefix
	}
	return prefix
}

// Pprof is the config for pprof
type Pprof struct {
	Username string
	Password string
}

// Config is the config for the whole project
type Config struct {
	Debug bool

	Server Server
	Sentry Sentry

	Databases   []Database
	DatabaseMap map[string]Database

	Logger       Logger
	Tracing      Tracing
	Metric       Metric
	BkAIDevTrace BkAIDevTrace

	McpServer McpServer
	PProf     Pprof
}

// Load will load config from viper
func Load(v *viper.Viper) (*Config, error) {
	// Set the default before decoding so an explicit false still disables the protocol.
	v.SetDefault("mcpServer.enableProtocol20260728", true)

	var cfg *Config
	// 将配置信息绑定到结构体上
	if err := v.Unmarshal(&cfg); err != nil {
		return nil, err
	}

	applyMcpServerDefaults(cfg)
	if err := cfg.applyKMS(); err != nil {
		return nil, err
	}
	if err := initAndValidateDatabases(cfg); err != nil {
		return nil, err
	}
	if len(cfg.McpServer.CryptoNonce) != 12 {
		return nil, errors.New("mcpServer.cryptoNonce must be 12 bytes")
	}

	applyBkAIDevTraceDefaults(v, cfg)
	applyMetricDefaults(cfg)
	applyPProfDefaults(cfg)

	G = cfg
	return cfg, nil
}

func initAndValidateDatabases(cfg *Config) error {
	cfg.DatabaseMap = make(map[string]Database)
	for _, db := range cfg.Databases {
		cfg.DatabaseMap[db.ID] = db
	}

	if len(cfg.DatabaseMap) == 0 {
		return errors.New("database cannot be empty")
	}

	for _, db := range cfg.Databases {
		if err := db.ValidateDatabase(); err != nil {
			return err
		}
	}
	return nil
}

func applyMcpServerDefaults(cfg *Config) {
	if cfg.McpServer.Interval == 0 {
		cfg.McpServer.Interval = 60 * time.Second
	}
	if env := os.Getenv("BK_API_URL_TMPL"); env != "" {
		cfg.McpServer.BkApiUrlTmpl = env
	}
	if cfg.McpServer.MessageUrlFormat == "" {
		cfg.McpServer.MessageUrlFormat = "/api/bk-apigateway/prod/api/v2/mcp-servers/%s/sse/message"
	}
	// mcp 应用态的url消息地址
	if cfg.McpServer.MessageApplicationUrlFormat == "" {
		cfg.McpServer.MessageApplicationUrlFormat = "/api/bk-apigateway/prod/api/v2/mcp-servers/%s/application/sse/message"
	}
	if cfg.McpServer.InnerJwtExpireTime == 0 {
		cfg.McpServer.InnerJwtExpireTime = time.Minute * 5
	}
	if env := os.Getenv("ENCRYPT_KEY"); env != "" {
		cfg.McpServer.EncryptKey = env
	}
	if env := os.Getenv("BK_APIGW_CRYPTO_NONCE"); env != "" {
		cfg.McpServer.CryptoNonce = env
	}
	// Transport defaults for upstream tool calls
	if cfg.McpServer.Transport.MaxIdleConns == 0 {
		cfg.McpServer.Transport.MaxIdleConns = 200
	}
	if cfg.McpServer.Transport.MaxIdleConnsPerHost == 0 {
		cfg.McpServer.Transport.MaxIdleConnsPerHost = 20
	}
	if cfg.McpServer.Transport.IdleConnTimeoutSecond == 0 {
		cfg.McpServer.Transport.IdleConnTimeoutSecond = 90
	}
	// MaxConcurrentPrefetch defaults to 20, capped at 100
	if cfg.McpServer.MaxConcurrentPrefetch == 0 {
		cfg.McpServer.MaxConcurrentPrefetch = 20
	}
	if cfg.McpServer.MaxConcurrentPrefetch > 100 {
		cfg.McpServer.MaxConcurrentPrefetch = 100
	}
	// LogTruncate defaults
	if cfg.McpServer.LogTruncate.AuditLogMaxBodySize == 0 {
		cfg.McpServer.LogTruncate.AuditLogMaxBodySize = defaultAuditLogMaxBodySize
	}
	if cfg.McpServer.LogTruncate.AuditLogMaxResponseSize == 0 {
		cfg.McpServer.LogTruncate.AuditLogMaxResponseSize = defaultAuditLogMaxResponseSize
	}
	if cfg.McpServer.LogTruncate.AuditLogMaxErrorResponseSize == 0 {
		cfg.McpServer.LogTruncate.AuditLogMaxErrorResponseSize = defaultAuditLogMaxErrorResponseSize
	}
	if cfg.McpServer.LogTruncate.APILogRequestSize == 0 {
		cfg.McpServer.LogTruncate.APILogRequestSize = defaultAPILogRequestSize
	}
	if cfg.McpServer.LogTruncate.APILogResponseSize == 0 {
		cfg.McpServer.LogTruncate.APILogResponseSize = defaultAPILogResponseSize
	}
	if cfg.McpServer.LogTruncate.APILogErrorResponseSize == 0 {
		cfg.McpServer.LogTruncate.APILogErrorResponseSize = defaultAPILogErrorRespSize
	}
}

func applyBkAIDevTraceDefaults(_ *viper.Viper, cfg *Config) {
	if env := os.Getenv("BKAI_DEV_TRACE_ENABLE"); env != "" {
		if enabled, err := strconv.ParseBool(env); err == nil {
			cfg.BkAIDevTrace.Enable = enabled
		}
	}
	if env := os.Getenv("BKAI_DEV_TRACE_ENDPOINT"); env != "" {
		cfg.BkAIDevTrace.Endpoint = env
	}
	if env := os.Getenv("BKAI_DEV_TRACE_SERVICE_NAME"); env != "" {
		cfg.BkAIDevTrace.ServiceName = env
	}
	if env := os.Getenv("BKAI_DEV_TRACE_TOKEN"); env != "" {
		cfg.BkAIDevTrace.Token = env
	}
}

func applyMetricDefaults(cfg *Config) {
	if env := os.Getenv("PROMETHEUS_METRIC_NAME_PREFIX"); env != "" {
		cfg.Metric.NamePrefix = env
	}
	if cfg.Metric.NamePrefix == "" {
		cfg.Metric.NamePrefix = "bk_apigateway_"
	}
}

func applyPProfDefaults(cfg *Config) {
	if env := os.Getenv("PPROF_USERNAME"); env != "" {
		cfg.PProf.Username = env
	}
	if env := os.Getenv("PPROF_PASSWORD"); env != "" {
		cfg.PProf.Password = env
	}
}

// GinAPIEnabled get gin api trace switch
func (t Tracing) GinAPIEnabled() bool {
	return t.Enable && t.Instrument.GinAPI
}

// DBAPIEnabled get db api trace switch
func (t Tracing) DBAPIEnabled() bool {
	return t.Enable && t.Instrument.DbAPI
}

// McpAPIEnabled get mcp api trace switch
func (t Tracing) McpAPIEnabled() bool {
	return t.Enable && t.Instrument.McpAPI
}

// ValidateTLS 验证TLS配置
func (t TLS) ValidateTLS() error {
	if !t.Enabled {
		return nil
	}

	// 如果启用了TLS，检查证书文件是否存在
	if t.CertCaFile != "" {
		if _, err := os.Stat(t.CertCaFile); os.IsNotExist(err) {
			return fmt.Errorf("TLS CA certificate file not found: %s", t.CertCaFile)
		}
	}

	if t.CertFile != "" {
		if _, err := os.Stat(t.CertFile); os.IsNotExist(err) {
			return fmt.Errorf("TLS certificate file not found: %s", t.CertFile)
		}
	}

	if t.CertKeyFile != "" {
		if _, err := os.Stat(t.CertKeyFile); os.IsNotExist(err) {
			return fmt.Errorf("TLS private key file not found: %s", t.CertKeyFile)
		}
	}

	return nil
}

// ValidateDatabase 验证数据库配置
func (d Database) ValidateDatabase() error {
	// 验证TLS配置
	if err := d.TLS.ValidateTLS(); err != nil {
		return fmt.Errorf("database %s TLS config validation failed: %w", d.ID, err)
	}

	return nil
}
