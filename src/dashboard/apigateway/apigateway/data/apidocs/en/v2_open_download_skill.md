### Description

Downloads the zip package of a Skill, which can be extracted into the Skills directory of an Agent. The current version is downloaded when `version` is omitted.

The package is the same as the one downloaded from the Skill marketplace page: after extraction there is a single top-level directory named after the Skill `name`, containing `SKILL.md` (with frontmatter), the other files of the version, and `references/` filled in with the addresses of the current deployment.

The downloadable range is the same as "search Skills": built-in Skills in use, and gateway Skills in use whose gateway is active and visible to the tenant of the calling app. The download count of the Skill increases by 1 after a successful download.

### Input parameters

#### Path parameters

| Name     | Type   | Required | Description                                                                                         |
|----------|--------|----------|-----------------------------------------------------------------------------------------------------|
| skill_id | string | Yes      | External Skill ID, the `skill_id` returned by "search Skills", such as `p_bk-apigateway-skill-creator` |

#### Request parameters

| Name    | Type   | Required | Description                                                     |
|---------|--------|----------|-----------------------------------------------------------------|
| version | string | No       | Version, such as `1.0.0`; the current version when omitted      |

### Request example

```text
GET /api/v2/open/skills/p_bk-apigateway-skill-creator/download/?version=1.0.0
```

### Response example

On success (HTTP 200) the response body is a zip file with `Content-Type: application/octet-stream`; the file name is in `Content-Disposition`:

```text
Content-Type: application/octet-stream
Content-Disposition: attachment;filename="p_bk-apigateway-skill-creator-1.0.0.zip"
```

Example directory structure after extraction:

```text
bk-apigateway-skill-creator/
├── SKILL.md
├── assets/declaration.yaml
└── references/
    ├── how-to-call-apis.md
    └── permissions.md
```

On failure a JSON body is returned, for example when the Skill does not exist, is archived, or its gateway is inactive (HTTP 404):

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

### Response parameters

On success the response body is a zip file without JSON fields.

On failure:

| Field | Type   | Description                                  |
|-------|--------|----------------------------------------------|
| error | object | Error information, see the description below |

#### error

| Name    | Type   | Description                                                                                                                    |
|---------|--------|--------------------------------------------------------------------------------------------------------------------------------|
| code    | string | Error code: `NOT_FOUND` when the Skill or version does not exist, `NO_PERMISSION` when the gateway Skill belongs to another tenant |
| message | string | Error message                                                                                                                  |
