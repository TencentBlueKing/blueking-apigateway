### 描述

搜索 Skill 市场。

只返回使用中的 Skill：内置 Skill，以及网关已启用、且对调用应用所在租户可见（全租户网关或本租户网关）的网关 Skill。keyword 非空时不区分大小写，模糊匹配名称、展示名、描述、标签名，以及线上版本调用的网关名和接口名，任意一项命中即返回。

返回的 `skill_id` 用于调用「下载 Skill」接口。

### 输入参数

#### 请求参数

| 参数名称 | 参数类型 | 必选 | 描述                                                                                         |
|----------|----------|------|----------------------------------------------------------------------------------------------|
| keyword  | string   | 否   | 搜索关键字；为空时返回全部                                                                   |
| tag      | string   | 否   | 标签名，不区分大小写，精确匹配                                                               |
| type     | string   | 否   | 类型：`platform` 内置 Skill，`gateway` 网关 Skill；不传为全部                                |
| order_by | string   | 否   | 排序：`-published_time` 最近发布在前（默认），`-download_count` 下载数多的在前，`name` 按名称 |
| limit    | int      | 否   | 最大返回条目数量，默认为 10                                                                  |
| offset   | int      | 否   | 相对于完整未分页数据的起始位置，默认为 0                                                     |

### 响应示例

```json
{
  "data": {
    "count": 1,
    "results": [
      {
        "skill_id": "p_bk-apigateway-skill-creator",
        "type": "platform",
        "name": "bk-apigateway-skill-creator",
        "display_name": "网关 Skill 创建助手",
        "description": "把经蓝鲸 API 网关调用接口的工作流做成网关 Skill ...",
        "tags": ["apigateway", "skill-creator"],
        "gateway": null,
        "version": "1.0.0",
        "published_time": "2026-12-04 12:00:00 +0800",
        "related_gateways": [],
        "download_count": 12
      }
    ]
  }
}
```

### 响应参数说明

| 字段 | 类型   | 描述                           |
|------|--------|--------------------------------|
| data | object | 结果数据，详细信息请见下面说明 |

#### data

| 参数名称 | 参数类型 | 描述               |
|----------|----------|--------------------|
| count    | int      | 总数               |
| results  | array    | 当前页的 Skill 列表 |

#### data.results[]

| 参数名称         | 参数类型 | 描述                                                                           |
|------------------|----------|--------------------------------------------------------------------------------|
| skill_id         | string   | Skill 对外 ID，内置 Skill 为 `p_{name}`，网关 Skill 为 `g_{gateway_name}_{name}` |
| type             | string   | 类型：`platform` 内置 Skill，`gateway` 网关 Skill                              |
| name             | string   | 规范名，也是下载包的顶层目录名                                                 |
| display_name     | string   | 展示名                                                                         |
| description      | string   | 描述                                                                           |
| tags             | array    | 标签                                                                           |
| gateway          | object   | 所属网关，内置 Skill 为 `null`                                                 |
| version          | string   | 线上版本号                                                                     |
| published_time   | string   | 线上版本的发布时间                                                             |
| related_gateways | array    | 线上版本调用到的网关，每项格式同 `gateway`                                     |
| download_count   | int      | 下载数                                                                         |

#### data.results[].gateway

| 参数名称     | 参数类型 | 描述                     |
|--------------|----------|--------------------------|
| name         | string   | 网关名                   |
| display_name | string   | 网关展示名，没填时为网关名 |
