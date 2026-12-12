### Description

Lightly checks `declaration.yaml`, the declaration file of a gateway Skill, so that tools such as Skill Creator can check it before packaging and uploading.

Only the YAML and the declaration fields are checked, with the same rules and messages as the "declaration fields" step of the upload precheck on the web page:
- YAML syntax; anchors and aliases are not allowed; the top level must be a mapping;
- unknown fields, required fields, and the format and length of each field; at most 50 steps;
- the format of `uses`, the syntax of `${{ }}` references, and the syntax of `type`.

It does not check whether the gateway, stage and resources exist and can be orchestrated, nor whether the version is higher than the current version; the upload precheck remains authoritative for these.

### Input parameters

#### Request parameters

| Name        | Type   | Required | Description                                                  |
|-------------|--------|----------|--------------------------------------------------------------|
| declaration | string | Yes      | Raw text of `declaration.yaml`, at most 2097152 characters    |

### Request example

```json
{
    "declaration": "name: demo-check\ndisplay_name: Demo\n..."
}
```

### Response example

Check passed (HTTP 200):

```json
{
    "data": {}
}
```

Multiple field errors in the declaration (HTTP 400):

```json
{
    "error": {
        "code": "INVALID_ARGUMENT",
        "message": "Skill declaration check failed",
        "details": [
            {
                "code": "INVALID_DECLARATION",
                "message": "version should be major.minor.patch (e.g. 1.0.0), got: 1.0",
                "file": "declaration.yaml",
                "field": "version"
            },
            {
                "code": "INVALID_DECLARATION",
                "message": "unknown field",
                "file": "declaration.yaml",
                "field": "orchestration.steps[0].if"
            },
            {
                "code": "INVALID_DECLARATION",
                "message": "should be <gateway>/<resource>@<stage>, got: bk-sops-get_task_status",
                "file": "declaration.yaml",
                "field": "orchestration.steps[1].uses"
            }
        ],
        "data": {}
    }
}
```

YAML parsing failed (HTTP 400):

```json
{
    "error": {
        "code": "INVALID_ARGUMENT",
        "message": "Skill declaration check failed",
        "details": [
            {
                "code": "INVALID_DECLARATION",
                "message": "failed to parse YAML: mapping values are not allowed here in \"<unicode string>\", line 2, column 4: b: [1 ^",
                "file": "declaration.yaml",
                "field": null
            }
        ],
        "data": {}
    }
}
```

### Response parameters

When the check passes:

| Field | Type   | Description  |
|-------|--------|--------------|
| data  | object | Empty object |

When the check fails:

| Field | Type   | Description                                   |
|-------|--------|-----------------------------------------------|
| error | object | Error information, see the description below  |

#### error

| Name    | Type   | Description                              |
|---------|--------|------------------------------------------|
| code    | string | Error code, always `INVALID_ARGUMENT`    |
| message | string | Error message                            |
| details | array  | All errors in the declaration            |
| data    | object | Empty object                             |

#### error.details[]

| Name    | Type   | Description                                                                                                         |
|---------|--------|---------------------------------------------------------------------------------------------------------------------|
| code    | string | Error code, always `INVALID_DECLARATION`                                                                            |
| message | string | Error message; messages of custom rules include the invalid value                                                   |
| file    | string | File name, always `declaration.yaml`                                                                                |
| field   | string | Field path, with array indexes written as `[n]`, such as `orchestration.steps[1].uses`; `null` when the error does not belong to a field |
