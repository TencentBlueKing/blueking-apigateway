### 描述

根据 tar/zip 归档文件，导入资源文档

归档文件最大为 10MB（10,485,760 字节），允许恰好达到上限。超过上限时返回 HTTP 400，错误码为 `INVALID_ARGUMENT`，不会解析或导入归档文件。

资源文档 tar/zip 归档文件的准备，请参考网关使用指南：网关 API -> 操作指南 -> 导入网关 API 文档。

归档内支持以下文档路径，其中语言目录为 `zh` 或 `en`，分类目录和归档根目录均为可选的一层目录：

```text
zh/get_user.md
docs/zh/get_user.md
zh/user/get_user.md
docs/zh/user/get_user.md
```

分类目录中的 Jinja2 模板优先引用同目录的公共片段；同目录不存在时，查找上一级语言目录。

以 `.` 开头的目录及其中的文件会被忽略，例如 Kubernetes ConfigMap 挂载生成的 `zh/..data/`、`zh/..2026_12_08_08_08_00.123/`。

同一资源的同一种语言只能有一份文档。归档中有多个文件对应同一资源和语言时（如 `zh/a/get_user.md` 与 `zh/b/get_user.md`，或 `zh/get_user.md` 与 `zh/get_user.md.j2`），返回 HTTP 400，错误码为 `INVALID_ARGUMENT`，错误信息列出冲突的文件，不会导入任何文档。

### 输入参数

#### 路径参数

| 参数名称         | 参数类型 | 必选 | 描述   |
|--------------| -------- | ---- | ------ |
| gateway_name | string   | 是   | 网关名 |

#### 请求参数

| 参数名称 | 参数类型 | 必选 | 描述                                                                |
| -------- | -------- | ---- | ------------------------------------------------------------------- |
| file     | object   | 是   | 资源文档的归档文件对象，最大 10MB，请使用 multipart/form-data 类型传递文件内容 |

### 请求参数示例

`multipart/form-data` 类型，使用 python requests 示例：

```python
import requests

url = ""

files = {
    "file": open("resource_doc.tar.gz", "rb")
}
response = requests.post(url, files=files)
```

### 响应示例

status 201
No Content |
