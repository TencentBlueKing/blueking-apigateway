## debug cli 工具
为控制面配置数据和数据面的网关配置数据提供资源查询及环境发布版本查询功能
## 功能介绍

```shell
micro-gateway-operator --help
```
output：
```shell
bk-gateway operator for apisix

Usage:
  bk-apigateway-operator [flags]
  bk-apigateway-operator [command]

Available Commands:
  completion  Generate the autocompletion script for the specified shell
  help        Help about any command
  list-apigw  list resources in apigw
  list-apisix list resources in apisix
  version     Print the version number of operator

Flags:
  -c, --config string   config file (default is config.yml;required)
  -h, --help            help for bk-apigateway-operator
      --viper           Use Viper for configuration (default true)
```

### 认证配置

- `httpServer.authPassword` 用于资源诊断接口和 `list-apigw`、`list-apisix`。为同一 Operator 部署的各副本配置同一个独立口令。未配置口令或仍使用旧版内置口令时，资源诊断接口关闭，同步、探针和指标继续运行。
- pprof 在 `debug: false` 时也启用，使用独立的 `httpServer.pprof.username` 和 `httpServer.pprof.password`。任意一项为空时，每次进程启动会随机生成一组新账密，并打印到该实例的启动日志。需要固定账密时，从部署的凭据配置同时提供两项。
- 资源查询保留证书、路由、服务和插件名称。响应省略证书私钥、上游 mTLS 客户端私钥和插件配置。

### list-apigw
提供控制面资源功能查询
```shell
list resources in apigw

Usage:
  bk-apigateway-operator list-apigw [flags]

Flags:
  -c, --config string          config file (default is config.yml;required)
      --count                  gateway resources count
      --current-version        gateway stage version
      --gateway_name string    gateway name for list apigw command
  -h, --help                   help for list-apigw
      --resource_id int        resource ID for list apigw command
      --resource_name string   resource name for list apigw command
      --stage_name string      stage name for list apigw command
      --viper                  Use Viper for configuration (default true)
  -w, --write-out string       response write out format (simple, json, yaml) (default "json")
```

### list-apisix
提供数据面的网关资源功能查询
```shell
list resources in apisix

Usage:
  bk-apigateway-operator list-apisix [flags]

Flags:
  -c, --config string          config file (default is config.yml;required)
      --count                  gateway resources count
      --current-version        gateway stage version
      --gateway_name string    gateway name for list apisix command
  -h, --help                   help for list-apisix
      --resource_id int        resource ID for list apisix command
      --resource_name string   resource name for list apisix command
      --stage_name string      stage name for list apisix command
      --viper                  Use Viper for configuration (default true)
  -w, --write-out string       response write out format (simple, json, yaml) (default "json")
```