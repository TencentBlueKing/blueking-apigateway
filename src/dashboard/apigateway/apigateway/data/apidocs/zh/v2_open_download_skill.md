### 描述

下载 Skill 的 zip 包，解压后可安装到 Agent 的 Skills 目录。不传 `version` 时下载线上版本。

包内容与 Skill 市场页面下载的相同：解压后只有一个顶层目录，名字为 Skill 的 `name`，目录下有 `SKILL.md`（含 frontmatter）、该版本的其他文件，以及按当前部署环境填好地址的 `references/`。

可下载的范围同「搜索 Skill」：使用中的内置 Skill，以及网关已启用、且对调用应用所在租户可见的网关 Skill。下载成功后 Skill 的下载数加 1。

### 输入参数

#### 路径参数

| 参数名称 | 参数类型 | 必选 | 描述                                                                                     |
|----------|----------|------|------------------------------------------------------------------------------------------|
| skill_id | string   | 是   | Skill 对外 ID，取自「搜索 Skill」的 `skill_id`，如 `p_bk-apigateway-skill-creator` |

#### 请求参数

| 参数名称 | 参数类型 | 必选 | 描述                                |
|----------|----------|------|-------------------------------------|
| version  | string   | 否   | 版本号，如 `1.0.0`；不传时下载线上版本 |

### 请求参数示例

```text
GET /api/v2/open/skills/p_bk-apigateway-skill-creator/download/?version=1.0.0
```

### 响应示例

下载成功（HTTP 200）时响应体是 zip 文件，`Content-Type` 为 `application/octet-stream`，文件名在 `Content-Disposition` 中：

```text
Content-Type: application/octet-stream
Content-Disposition: attachment;filename="p_bk-apigateway-skill-creator-1.0.0.zip"
```

解压后的目录结构示例：

```text
bk-apigateway-skill-creator/
├── SKILL.md
├── assets/declaration.yaml
└── references/
    ├── how-to-call-apis.md
    └── permissions.md
```

下载失败时返回 JSON，如 Skill 不存在、已归档或所属网关已停用（HTTP 404）：

```json
{
    "error": {
        "code": "NOT_FOUND",
        "message": "Skill p_not-exist 不存在",
        "details": [],
        "data": {}
    }
}
```

### 响应参数说明

下载成功时响应体是 zip 文件，没有 JSON 字段。

下载失败时：

| 字段  | 类型   | 描述                           |
|-------|--------|--------------------------------|
| error | object | 错误信息，详细信息请见下面说明 |

#### error

| 名称    | 类型   | 说明                                                                                     |
|---------|--------|------------------------------------------------------------------------------------------|
| code    | string | 错误码：`NOT_FOUND` 为 Skill 或版本不存在，`NO_PERMISSION` 为网关 Skill 不属于调用应用所在租户 |
| message | string | 错误说明                                                                                 |
