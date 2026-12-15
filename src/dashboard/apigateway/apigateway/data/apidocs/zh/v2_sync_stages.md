### 描述

同步网关环境，如果环境不存在，创建环境，如果已存在，则更新。


### 输入参数

#### 路径参数

| 参数名称   | 参数类型 | 必选 | 描述   |
|--------| -------- | ---- | ------ |
| gateway_name | string   | 是   | 网关名 |

#### 请求参数

| 参数名称         | 参数类型       | 必选 | 描述                                                                 |
| ---------------- | -------------- | ---- | -------------------------------------------------------------------- |
| `name`           | string         | 是   | 环境名称（例如 `"stag"`）                                            |
| `description`    | string         | 否   | 中文描述（例如 `"预发布环境"`）                                      |
| `description_en`| string         | 否   | 英文描述（例如 `"Staging Env"`）                                     |
| `vars`           | object         | 否   | 环境变量（键值对均为字符串类型，示例：`{ "api_sub_path": "/test" }`）|
| `backends`       | array[object]  | 否   | 普通后端服务配置列表，参考下方 **backends 参数说明**                 |
| `ai_backends`    | array[object]  | 否   | 模型服务配置列表，仅 AI 网关支持                                    |
| `plugin_configs` | array[object]  | 否   | 插件配置列表，参考下方 **plugin_configs 参数说明**                   |


backends 参数说明
每个后端服务配置对象包含：

| 参数名称  | 参数类型       | 必选 | 描述                                       |
| --------- | -------------- | ---- | ------------------------------------------ |
| `name`    | string         | 是   | 后端服务名称（例如 `"default"`）           |
| `config`  | object         | 是   | 后端配置，参考下方 **config 参数说明**     |


config 参数说明（属于 backends）

| 参数名称        | 参数类型       | 必选 | 描述                                                                 |
| --------------- | -------------- | ---- | -------------------------------------------------------------------- |
| `timeout`       | integer        | 是   | 超时时间（单位：秒，例如 `60`）                                      |
| `loadbalance`   | string         | 是   | 负载均衡类型，可选值：`roundrobin`                                   |
| `hosts`         | array[object]  | 是   | 后端服务地址列表，参考下方 **hosts 参数说明**                        |

hosts 参数说明（属于 config）

| 参数名称  | 参数类型  | 必选 | 描述                                                               |
| --------- | --------- | ---- | ------------------------------------------------------------------ |
| `host`    | string    | 是   |以 http:// 或 https:// 开头的合法域名、service 地址或 ip:port |
| `weight`  | integer   | 否   | 权重，取值范围 `1 ~ 100`（未提供时默认均衡分配）                   |

ai_backends 参数说明

| 参数名称 | 参数类型 | 必选 | 描述 |
| -------- | -------- | ---- | ---- |
| `name` | string | 是 | 模型服务名称，必须对应 `kind=ai` 的 Backend |
| `config` | object | 是 | 模型服务在当前环境的配置 |

ai_backends.config 参数说明

| 参数名称 | 参数类型 | 必选 | 描述 |
| -------- | -------- | ---- | ---- |
| `timeout` | integer | 否 | 超时时间，单位秒，默认 `300`，范围 `1..300` |
| `instances` | array[object] | 是 | 模型实例列表；第一期必须且只能配置 1 个实例 |

instances 参数说明

| 参数名称 | 参数类型 | 必选 | 描述 |
| -------- | -------- | ---- | ---- |
| `name` | string | 是 | 实例名称 |
| `provider` | string | 是 | `openai`、`deepseek` 或 `openai-compatible` |
| `weight` | integer | 否 | 实例权重，默认 `0` |
| `auth.header` | object | 否 | 发往模型服务的认证 Header 映射，可包含多个 Header；凭证入库时加密 |
| `options` | object | 否 | 模型参数对象，除 `model` 外的 JSON 字段会完整保存并发布 |
| `options.model` | string | 否 | 固定模型名称；未配置时不强制覆盖请求中的 model |
| `override.endpoint` | string | 否 | 自定义模型服务地址；`provider=openai-compatible` 时必填 |
| `model_endpoint` | string | 否 | 自定义 Models API；连接测试使用，不下发到网关。未提供时从 `/chat/completions` 推导 `/models` |

plugin_configs 参数说明
每个插件配置对象包含：

| 参数名称  | 参数类型  | 必选 | 描述                                                                 |
| --------- | --------- | ---- | -------------------------------------------------------------------- |
| `type`    | string    | 是   | 插件类型（例如 `"bk-rate-limit"`）                                   |
| `yaml`    | string    | 是   | 内容为 YAML 对象的字符串。JSON 请求中使用 `\n` 表示换行，不要重复转义成 `\\n`。 |


### 请求参数示例

```json
{
  "name": "demo",
  "description": "预发布环境",
  "description_en": "Staging Env",
  "vars": {
    "api_sub_path": "/test"
  },
  "backends": [
    {
      "name": "default",
      "config": {
        "timeout": 60,
        "loadbalance": "roundrobin",
        "hosts": [
          {
            "host": "http://xxx.com"
          }
        ]
      }
    }
  ],
  "ai_backends": [
    {
      "name": "openai-primary",
      "config": {
        "timeout": 300,
        "instances": [
          {
            "name": "primary",
            "provider": "openai",
            "auth": {
              "header": {
                "Authorization": "Bearer <token>"
              }
            }
          }
        ]
      }
    },
    {
      "name": "custom-models",
      "config": {
        "instances": [
          {
            "name": "primary",
            "provider": "openai-compatible",
            "auth": {
              "header": {
                "X-Api-Key": "<token>",
                "X-Tenant": "tenant-a"
              }
            },
            "override": {
              "endpoint": "https://llm.example.com/v1/chat/completions"
            },
            "model_endpoint": "https://llm.example.com/v1/models"
          }
        ]
      }
    }
  ],
  "plugin_configs": [
    {
      "type": "bk-rate-limit",
      "yaml": "rates:\n  __default:\n  - period: 60\n    tokens: 1000\n  demo3:\n  - period: 3600\n    tokens: 1000"
    }
  ]
}
```



### 响应示例

```json
{
    "data": {
        "id": 1,
        "name": "demo"
    }
}
```


#### 响应参数说明


| 字段    | 类型   | 描述                               |
| ------- | ------ | ---------------------------------- |
| data    | object | 结果数据，详细信息请见下面说明     |

data

| 参数名称 | 参数类型 | 描述     |
| -------- | -------- | -------- |
| id       | integer  | 环境ID   |
| name     | string   | 环境名称 |
