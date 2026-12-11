debug: false

operator:
  defaultGateway: "bk-default"
  defaultStage: "default"
  # Commit after 5s without resource events, or after 30s of continuous changes.
  # These windows reduce partial syncs; they do not guarantee publication completeness.
  agentEventsWaitingTimeWindow: "5s"
  agentForceUpdateTimeWindow: "30s"
  #write apisix etcd interval
  etcdPutInterval: "100ms"
  etcdDelInterval: "15s"
  # maximum number of gateways syncing to apisix etcd concurrently
  gatewaySyncConcurrency: 5

dashboard:
  etcd:
    endpoints: "bk-apigateway-etcd:2379"
    keyPrefix: "/bk-gateway-bkop-apigw"
    username: "root"
    password: "blueking"

apisix:
  etcd:
    endpoints: "bk-apigateway-etcd:2379"
    keyPrefix: "/bk-gateway-apisix"
    username: "root"
    password: "blueking"

  virtualStage:
    extraApisixResources: "/data/config/extra-resources.yaml"

eventReporter:
  coreAPIHost: "bk-apigateway-core-api:80"
  apisixHost: "bk-apigateway-apigateway"
  versionProbe:
    timout: "2m" # version probe timeout
    waitTime: "15s" # version probe wait time
    bufferSize: 300 # version probe chain size
    retry:
      count: 60
      interval: "500ms"
  eventBufferSize: 300 # reporter eventChain size
  reporterBufferSize: 100 # control currency fo report to core API

auth:
  # should configured same as the apisix:conf/config.yaml bk_gateway.instance.{id, secret}
  id: "faf44a48-59e9-f790-2412-e56c90551fb3"
  secret: "358627d8-d3e8-4522-8f16-b5530776bbb8"

httpServer:
  bindAddress: "127.0.0.1"
  bindAddressV6: "[::1]"
  bindPort: 6004
  # Set a deployment-specific password to enable resource diagnostics.
  authPassword: ""
  pprof:
    # Supply both values, or leave both empty to generate per-process credentials at startup.
    username: ""
    password: ""

logger:
  default:
    level: info
    writer: os
    settings: {name: stdout}
  controller:
    level: info
    writer: os
    settings: {name: stdout}
    # writer: file

sentry:
  dsn: ""
  ## zapcore.Level
  reportLevel: 3

tracing:
  enable: false
  endpoint: "127.0.0.1:4318"
  ## report type: grpc/http
  type: "http"
  ## support: "always_on"/"always_off"/"trace_id_ratio"/"parentbased_always_on",if not config,default: "trace_id_ratio"
  sampler: "trace_id_ratio"
  samplerRatio: 0.001
  token: "blueking"
  serviceName: "blueking-apigateway-operator"
