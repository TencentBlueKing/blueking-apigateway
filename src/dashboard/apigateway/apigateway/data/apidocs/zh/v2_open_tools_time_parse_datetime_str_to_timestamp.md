### 描述

将时间字符串转换为秒级 Unix 时间戳。服务端按本地时区计算时间戳，请使用该时区的时间。时间字符串与格式不匹配时返回 HTTP 400。

### 输入参数

#### 请求参数

| 参数名称 | 参数类型 | 必选 | 描述 |
| --- | --- | --- | --- |
| datetime | string | 是 | 非空时间字符串 |
| datetime_format | string | 否 | Python `strptime` 时间格式，省略时使用 `%Y-%m-%d %H:%M:%S` |

### 请求参数示例

```json
{
    "datetime": "2026-01-05 12:00:00"
}
```

### 响应示例

以下示例假设服务端时区为 UTC+8。

```json
{
    "data": {
        "timestamp": 1767585600
    }
}
```

### 响应参数说明

| 字段 | 类型 | 描述 |
| --- | --- | --- |
| data | object | 转换结果 |
| data.timestamp | integer | Unix 时间戳，单位为秒 |
