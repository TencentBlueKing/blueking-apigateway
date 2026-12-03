# 网关 Skill 创建助手

把经蓝鲸 API 网关调用接口的工作流做成「网关 Skill」，常见的是对话里刚跑通的一串调用。一个网关 Skill 只调用一个网关、一个环境；流程跨网关时，按网关拆成多个 Skill。

产物是一个只含 `<name>/declaration.yaml` 的 ZIP 包。由该网关的管理员在「我的网关」→「MCP」→「Skill」上传：网关按当前发布的资源校验声明、渲染出 `SKILL.md` 后发布到 Skill 市场，之后在市场下载使用。

校验分三层：第 4 步按资源定义自查，第 5 步调用网关的轻校验接口检查 YAML 和字段写法，上传时网关再做完整校验。以上传预检为准。

下文的 `<skill-dir>` 指本文件所在目录（里面有 `assets/`）。按第 1 步到第 7 步顺序做，不要跳步。

## 工作目录

开始第 2 步前，在用户指定的目录下（没指定就用当前目录）新建工作目录 `build-apigw-skill/`，这次的文件都放在里面，不要散落在用户的目录里。下文的命令都在工作目录下执行，相对路径都相对它。

已有 `build-apigw-skill/` 时：是在接着做同一个 Skill（如改上传报错）就直接用；是别的 Skill 就另建 `build-apigw-skill-2/`，依次加大编号。不要删除或覆盖已有目录里的文件。

```text
<用户指定的目录>/
└── build-apigw-skill/       # 工作目录
    ├── g_<网关名>_<name>-<version>-with-declaration.zip   # 最终产物，第 6 步打包 <name>/
    └── <name>/              # 目录名等于声明的 name
        └── declaration.yaml # 第 3 步写；包里只放它
```

第 2 步读到的资源定义、导出文件需要存下来对照时，放在工作目录下的其他目录里，不要放进 `<name>/`。

## 选择工具

第 1 步查 MCP Server、第 2 步读资源定义、第 5 步轻校验都要调网关的接口。开始第 1 步前先按下面的顺序确认能用哪个，后面各步都按这个顺序选，不要让用户自己选：

1. **bk-cli**：执行 `bk-cli auth status`。命令存在、且输出的 `data.has_credentials` 为 `true` 就用它；没有凭据时 `ok` 也是 `true`，要看 `has_credentials`。它的输出是原样的 JSON，能做的事也最全。
2. **蓝鲸网关-Context MCP**：bk-cli 用不了时，看 Agent 是否接入了这个 MCP Server，即工具列表里有没有 `list_gateways`、`list_gateway_resources`、`retrieve_gateway_api_details`（显示的名字可能带前缀）。
3. **都没有**：第 2 步改用资源版本导出文件，第 5 步跳过，以上传预检为准。

某一步用当前工具失败时（如返回 403 没有权限、404 接口不存在，或 MCP 里没有这一步要的工具），这一步换下一个工具；都不行时按第 3 条处理。bk-cli 没装或没登录时，可以提醒用户装好、登录后效果更好，但不要因此停下。

## 第 1 步：还原调用

用户通常只说一句“把刚才 xxx 的流程做成 Skill”。先回看对话里刚才的调用，自己推出下面这些，不要让用户重新描述：

| 要推出的 | 用在哪 |
| --- | --- |
| 网关名、环境名 | `steps[].uses`；网关 Skill 只能调用一个网关、一个环境 |
| 每次调用的方法和路径、调用顺序 | 第 2 步确认资源名；`steps` |
| 每个参数的来源：用户给的、固定值，还是取自前一次调用响应的哪个字段 | `inputs`、`with` |
| 最后回复给用户的内容 | `outputs` |
| 有没有 POST / PUT / PATCH / DELETE | 写操作：`description`、`tags`、`guide` |

按调用方式推出网关、环境、方法和路径：

- **HTTP 请求**（curl、代码里的 URL）：地址是 `<skill-dir>/assets/references/how-to-call-apis.md`「不使用 bk-cli」一节的模板套上网关名，再接 `/<环境>` 和资源路径。例如模板是 `https://{gateway_name}.example.com/<stage><path>` 时，`https://bk-sops.example.com/prod/get_task_list/2/` 是网关 `bk-sops`、环境 `prod`、路径 `/get_task_list/2/`。地址对不上模板时（网关可能用了别的访问地址），问用户网关名和环境。
- **`bk-cli api <网关> <方法> '<路径>'`**：网关、方法、路径直接取自命令；环境取 `--stage`，没写是 `prod`。
- **`bk-cli <系统> <命令>`**（如 `bk-cli devops ...`）：用同样的参数加 `--dry-run` 再跑一次，只预览、不发请求；按 HTTP 请求拆输出里的 `request.method`、`request.url`。
- **网关 MCP Server 的工具调用**：MCP Server 名是 `<网关>-<环境>-<名称>`，但网关名本身可能带连字符，不要按连字符拆；工具名也可能是资源名的别名。按「选择工具」的顺序查：
  - bk-cli：查这个 MCP Server：

    ```bash
    bk-cli api bk-apigateway GET '/api/v2/open/mcp-servers/' --query '{"keyword": "<MCP Server 名>"}'
    ```

    响应体 `data.results` 里 `name` 等于这个 MCP Server 的那一项：`gateway.name`、`stage.name` 是网关和环境；`tool_names` 和 `resource_names` 按位置一一对应，取工具名对应的资源名。返回 403 且 `X-Bkapi-Error-Code` 为 `1640301` 是当前应用没有这个接口的权限，换下一种。
  - Context MCP：没有查 MCP Server 的工具。问用户网关名和环境，再用 `list_gateway_resources` 找和工具名同名的资源；找不到（工具名是别名）时问用户资源名。
  - 都没有：问用户网关名、环境和资源名。

对话里没有可回看的调用（用户直接描述场景）时，到第 2 步按场景搜索。推不出、或者调用跨了多个网关或环境时，再问用户；跨网关的流程要拆成多个 Skill。

## 第 2 步：读取资源定义，拟定方案

声明里不写接口的方法、路径、参数和响应，这些来自资源定义。先确认资源名，再读要用的每个资源的定义；第 3 步写声明、第 4 步自查都按读到的定义来。

### 确认资源名

URL 里没有资源名。列出网关的资源，按「方法 + 路径模板」匹配：模板里的 `{参数名}` 匹配一段实际值，如资源 `GET /tasks/{id}/` 匹配调用 `GET /tasks/101/`。从 MCP Server 查到资源名的，不用再匹配。

对话里没有调用时，用场景里的关键词搜索：先找网关，再在网关的资源里搜；有多个候选时列给用户选。

### 读取资源定义

资源列表只用来确认资源名。资源是否公开，以下面读资源详情的结果为准。有三种来源，按「选择工具」的顺序用：bk-cli、Context MCP、导出文件；读的都必须是目标环境当前发布的版本。资源没公开时，前两种都读不到，直接用导出文件。

**bk-cli（只能读到公开资源）**：

```bash
# 找网关
bk-cli apigateway list_gateways --keyword <关键词>

# 列出网关的公开资源，带上方法和路径，用来匹配资源名
bk-cli api bk-apigateway GET '/api/v2/open/gateways/<网关名>/resources/' \
  --query '{"keyword": "<关键词>", "fields": "name,method,path,description"}'

# 读资源详情：该环境当前发布的版本，含 OpenAPI schema
bk-cli api bk-apigateway GET '/api/v2/open/gateways/<网关名>/resources/<资源名>/' \
  --query '{"stage_name": "<环境名>"}'
```

**蓝鲸网关-Context MCP（只能读到公开资源）**：Agent 接入了这个 MCP Server 时，用它的三个工具，Agent 里显示的工具名可能带前缀：

- `list_gateways`：`query_param` 传 `keyword`，找网关。
- `list_gateway_resources`：`path_param` 传 `gateway_name`，`query_param` 传 `keyword` 和 `fields: "name,method,path,description"`，用来匹配资源名。
- `retrieve_gateway_api_details`：`path_param` 传 `gateway_name`、`resource_name`，`query_param` 传 `stage_name`，读资源详情。

**导出文件（含未公开的资源）**：请用户在网关的「资源版本」页，找到目标环境当前发布的版本，导出资源（YAML 或 JSON），把文件给你。导出文件里有这个版本的全部资源，资源名在 `paths` 里按方法和路径匹配。不要用别的环境或旧版本的导出文件。bk-cli 和 MCP 都用不了时用这种。

读资源详情返回「资源【x】不存在」（bk-cli 的 `ok: false`、MCP 工具报错）时，可能是资源名写错、资源没发布到这个环境，或资源没公开，从返回里分不出来。不要自己猜，请用户确认：

- 名字或环境不对：改了重新读；
- 没发布到这个环境：请网关管理员发布后重新读；
- 资源没公开：改用导出文件。

### 检查资源

读完后逐个检查要用的资源，有下面的情况先请用户在网关里处理并重新发布，不要靠声明绕过：

- 资源没有定义请求参数（OpenAPI schema 里没有 `parameters`、`requestBody`，也没有声明「无请求参数」）；
- 第一个 2xx 响应没有 `application/json` 的响应字段；
- 方法是 `ANY`，请求体不是 JSON 对象，或者路径里的 `{占位符}` 没有对应的 path 参数；
- 资源不是普通资源（`kind` 不是 `standard`，如模型代理资源的 `ai`）；
- 请求参数里有认证凭据（如 query 里的 `bk_token`）：请网关管理员从资源的 OpenAPI schema 中去掉这些参数。凭据由调用方按网关的认证方式注入，不要写进 `inputs`，也不要在 `with` 里写成固定值。

### 拟定方案

按第 1 步还原的调用和资源定义，自己拟出下面这些，一次列给用户确认。用户确认前不要开始写声明：

| 拟定的 | 用在哪 | 说明 |
| --- | --- | --- |
| 接口和调用顺序 | `steps` | 用资源名；前一次调用的结果怎么传给后一次 |
| 输入：哪些必填、默认值 | `inputs` | 刚才由用户给的值做输入；每次都一样的值做固定值 |
| 输出：最终回复里要有什么 | `outputs` | 至少一项 |
| 只读还是写操作 | `description`、`tags`、`guide` | 有 POST / PUT / PATCH / DELETE 就是写操作 |
| Skill 名称 `name` | `name`、目录名 | 小写字母、数字、单个连字符，1–64，如 `release-check`；上传后不能改 |
| 中文展示名，可选的英文展示名 | `display_name`、`display_name_en` | 1–64，不含换行 |
| 标签 | `tags` | 1–10 个，如系统名、`只读` / `写操作`、场景 |
| 版本号 | `version` | 首次 `1.0.0`；改已上传的 Skill 时问用户线上版本，新版本号要更大 |

用户原话也记下几条，后面写 `description` 和 `guide.example` 都用得上。

## 第 3 步：写声明

复制 `<skill-dir>/assets/declaration.yaml` 到 `<name>/declaration.yaml`，逐项替换，删掉注释和用不到的可选项。

### 顶层字段

| 字段 | 必填 | 规则 |
| --- | --- | --- |
| `name` | 是 | 小写字母、数字、单个连字符，1–64，不以连字符开头或结尾；等于目录名 |
| `display_name` | 是 | 中文展示名，1–64，不含换行；也是 `SKILL.md` 的一级标题 |
| `display_name_en` | 否 | 英文展示名，规则同上 |
| `description` | 是 | 1–1024 字。写做什么、返回什么、是不是写操作；系统中英文名和别名；用户的常用说法（包括不提系统名的说法）；容易误用时写清什么时候不要用。Agent 只凭它决定要不要用这个 Skill |
| `tags` | 是 | 1–10 个；去首尾空格、转小写后 1–64 且不重复 |
| `version` | 是 | `major.minor.patch`，如 `1.2.0`，不带前导零和后缀 |
| `changelog` | 是 | `date`（`YYYY-MM-DD` 或 `YYYY-MM-DD HH:MM:SS`）和 `content`（本版本做了什么） |
| `orchestration` | 是 | 见下文，键 `description`、`inputs`、`outputs`、`steps`、`guide` 都必填 |

顶层和下文各层都不能有表里以外的键，出现即报「未知字段」。

### orchestration

结构参照 GitHub Actions 复合 Action：`inputs` / `outputs` / `steps`，每步调用一个接口。

- `description`：步骤之间的关系。哪个响应字段贯穿哪些步骤、哪些参数必须一致、哪一步有条件执行。
- `inputs`：键是输入名（字母或下划线开头，字母、数字、下划线、连字符）。每项必填 `type`、`required`、`example`，可选 `description`、`default`。
  - `type` 必须和 `with` 绑定的参数在资源定义里的类型一致。
  - `example`、`default` 要符合 `type`。
  - 每个输入至少绑定到一个步骤的 `with`。
  - `description` 只写资源定义里没有的编排提示（取值策略、怎么从用户原话里拟定），参数本身的说明渲染时取自资源定义。
  - 资源定义里必填的参数，不能取自选填又没有默认值的输入。
- `outputs`：至少一项，键是输出名。每项 `type`、`description`、`value`。`value` 必须是一个完整的 `${{ }}` 引用；`type` 必须等于来源推出的类型（见下文「类型」）。
- `steps`：顺序就是执行顺序。每步只允许 `id`、`name`、`uses`、`description`、`with`：
  - `id`：必填，小写字母、数字、连字符，不重复。
  - `name`：可选，中文短名。
  - `uses`：必填，`<网关名>/<资源名>@<环境名>`。所有步骤必须是同一个网关、同一个环境，也就是要上传到的网关。
  - `description`：必填，Markdown。写执行条件、转换、故意不传的参数；要轮询时写间隔、最多次数、结束条件和立即停止的条件；对数组逐个调用时写取哪些元素。没有 `if`，条件都用自然语言写在这里。
  - `with`：键是该接口的请求参数名，必须在资源定义里；必填参数和 path 参数都必须写。参数在 path、query、header 还是 body 不用写，渲染时按资源定义放。
- `guide`：四段 Markdown，都不能为空，没有内容写「无」：
  - `not_for`：不适用的场景，以及应该改用什么；
  - `constraints`：不能重试的调用及原因、参数一致性、回复里要裁掉的内容；
  - `errors`：各类错误怎么判断、怎么处理（停止、提示申请网关权限或业务权限）；
  - `example`：一次完整执行：用户原话 → 每次调用的关键返回 → 回复。

写操作时，渲染器会在「运行约束」开头加固定的执行模式说明（用户说了执行就直接执行，要先确认时只确认一次），不用写进 `guide`。

### 取值

`with` 的值和 `outputs.value`：

- `${{ inputs.<输入名> }}`：用户输入。
- `${{ steps.<之前步骤的 id>.outputs.<响应字段路径> }}`：之前某一步的响应体里的字段。路径相对网关响应体，如 `data.job_instance_id`，必须是资源定义响应里有的字段。
- 其他值都按固定值原样传，如 `return_ip_result: true`。
- `${{ }}` 必须占满整个值，不能和别的文字拼接，也不能写在对象或数组里。
- 路径里 `[n]` 取第 n 个元素，`[]` 取每个元素的该字段。

逐个调用：非数组参数取自带 `[]` 的引用时，这一步对数组的每个元素各调用一次（渲染为 `x-each: true`）。同一步里逐个调用的参数必须来自同一个数组。数组参数绑定 `[]` 引用时，收集成一个数组传一次。

### 类型

`type` 写成 `string`、`integer`、`number`、`boolean`、`object`、`null`、`array<string>`、`array<object>`，或用 `|` 组合，如 `integer|string`、`array<string>|null`。

`outputs` 和来源的类型：路径里每有一个 `[]` 包一层 `array<…>`；来源步骤是逐个调用的，再包一层。例如 `steps.list.outputs.data[].id` 的 `id` 是 `integer` 时，类型是 `array<integer>`。

### 例子

下面的网关名、资源名、字段都是占位，按第 2 步读到的资源定义写，不要照抄：

```yaml
name: demo-task-status
display_name: 查询任务状态
description: 只读。按项目列出任务，再逐个查询执行状态，返回任务名、ID 和状态。用户问“项目 3 的任务跑完了没”“列出没结束的任务”时使用。要新建或启动任务时不要使用。
tags:
- 只读
- 任务状态
version: 1.0.0
changelog:
  date: 2026-11-30
  content: 首个版本。
orchestration:
  description: list-tasks 返回的 `data[].id` 是 check-status 的路径参数 `task_id`；两步的 `project_id` 必须相同。
  inputs:
    project_id:
      type: integer
      required: true
      example: 3
    limit:
      type: integer
      required: false
      description: 默认 5，用户要多看时再加大，不超过 20
      example: 5
      default: 5
  outputs:
    tasks:
      type: array<object>
      description: 本次列出的任务，元素含 id、name
      value: ${{ steps.list-tasks.outputs.data }}
    states:
      type: array<string>
      description: 与 tasks 顺序对应的状态
      value: ${{ steps.check-status.outputs.data.state }}
  steps:
  - id: list-tasks
    name: 列出任务
    uses: demo-gateway/list_tasks@prod
    description: 按项目列出任务。`data` 为空时停止，告诉用户没有任务，不要调用 get_task_status。
    with:
      project_id: ${{ inputs.project_id }}
      limit: ${{ inputs.limit }}
  - id: check-status
    name: 逐个查状态
    uses: demo-gateway/get_task_status@prod
    description: 对 list-tasks 返回的每条任务各查一次，第 i 次调用对应列表第 i 条。
    with:
      project_id: ${{ inputs.project_id }}
      task_id: ${{ steps.list-tasks.outputs.data[].id }}
  guide:
    not_for: |-
      - 新建或启动任务：本 Skill 只查询。
    constraints: |-
      - 两个接口都只读，不需要向用户确认。两步的 project_id 必须与输入一致。
    errors: |-
      - `result=false`：把 `message` 原样告诉用户并停止，不要换参数重试。
      - 外壳 `status` 为 403 且 `headers` 里的 `X-Bkapi-Error-Code` 为 `1640301`：应用没有网关接口权限，按 references/permissions.md 申请。
    example: |-
      用户：项目 3 的任务跑完了没？

      1. list_tasks → `data` 有 2 条：101 build、102 deploy。
      2. get_task_status（task_id 101）→ `data.state = FINISHED`。
      3. get_task_status（task_id 102）→ `data.state = RUNNING`。
      4. 回复：项目 3 有 2 个任务。101 build 已完成，102 deploy 执行中。
```

这里 `states` 是 `array<string>`：`state` 本身是 `string`，check-status 对 `data[]` 逐个调用，包一层 `array<…>`。

## 第 4 步：自查

第 5 步的轻校验接口只查 YAML 和字段写法，不查网关和资源；下面这些靠你对照第 2 步读到的资源定义逐项检查，漏掉的要到上传预检才会报出来。有不满足的回到第 3 步改声明；资源本身有问题的，按第 2 步「检查资源」请网关管理员处理。

- 网关和环境：所有步骤的 `uses` 是同一个网关、同一个环境，就是要上传到的网关，且网关、环境存在。
- 资源：每个 `uses` 的资源都读到了目标环境当前发布版本的详情，没有第 2 步「检查资源」列出的情况。资源未公开时，调用方无法申请它的权限，问用户是否接受。
- `with`：参数名都在资源定义里；必填参数和 path 参数都写了；没有认证凭据。
- 引用：`${{ inputs.<输入名> }}` 的输入都在 `inputs` 里；每个输入至少绑定到一个步骤的 `with`；`${{ steps.<id>.outputs.<路径> }}` 只引用之前的步骤，路径是该资源响应里有的字段。
- 类型：`inputs` 的 `type` 和绑定参数在资源定义里的类型一致，`example`、`default` 符合 `type`；资源定义里必填的参数，不取自选填又没有默认值的输入；`outputs` 的 `type` 按第 3 步「类型」从来源推出。
- 逐个调用：同一步里取自 `[]` 引用的非数组参数，都来自同一个数组。

## 第 5 步：轻校验

调用网关的轻校验接口，检查 YAML 和字段写法：YAML 语法、未知字段、必填字段、各字段的格式和长度、`uses` 格式、`${{ }}` 写法、`type` 写法。规则和文案与上传预检相同，一次返回全部错误。按「选择工具」的顺序，先用 bk-cli，不行再用 Context MCP。

**bk-cli**：在工作目录下执行

```bash
jq -Rs '{declaration: .}' < <name>/declaration.yaml \
  | bk-cli api bk-apigateway POST '/api/v2/open/skills/declaration/check/' --body -
```

没有 `jq` 时：

```bash
python -c "import json,sys; print(json.dumps({'declaration': open(sys.argv[1], encoding='utf-8').read()}))" \
  <name>/declaration.yaml \
  | bk-cli api bk-apigateway POST '/api/v2/open/skills/declaration/check/' --body -
```

都没有时，自己写一个 JSON 文件，内容是 `{"declaration": "<declaration.yaml 的全文>"}`（换行、引号要转义），再用 `--body @<文件名>` 传。结果在输出的 `data.data.errors`：bk-cli 输出里的 `data` 是接口的响应体。

**蓝鲸网关-Context MCP**：bk-cli 用不了、或调用返回 403、404 时用。工具列表里有轻校验工具时（工具名含 `check_skill_declaration`，可能带前缀），把 `declaration.yaml` 的全文原样填进请求体的 `declaration`，结果在返回的 `data.errors`。没有这个工具就算用不了。

按结果处理：

- `errors` 为空：通过，进入第 6 步。
- 有 `errors`：每条的 `field` 是字段路径，数组下标从 0 开始，如 `orchestration.steps[1].uses` 是第二个步骤的 `uses`；`message` 说明问题，自定义规则会带上错误的值。`field` 为 `null` 时是 YAML 解析失败或顶层不是键值对，按 `message` 里的行号（line）、列号（column）找。一次改完全部错误，再重新校验，直到 `errors` 为空。
- 返回 HTTP 400：请求本身不合法，如 `declaration` 为空或超过 262144 个字符，按返回的信息处理。
- 都用不了（没有 bk-cli，也没有 MCP 工具；或接口返回 403、404 等）：跳过这一步，告诉用户没有做轻校验，以上传预检为准。

每次改了声明，都要重新做第 4、5 步。

## 第 6 步：打包

确认 `<name>/` 里只有 `declaration.yaml`，其他文件不要放进去。在工作目录下执行：

```bash
python -m zipfile -c g_<网关名>_<name>-<version>-with-declaration.zip <name>/
```

这条命令在 Windows、macOS、Linux 上都能用，不依赖 `zip`。没有 Python 时用 `zip -r g_<网关名>_<name>-<version>-with-declaration.zip <name>/`；都没有时，用系统自带的压缩功能压缩 `<name>/` 这个目录（macOS 带上的 `__MACOSX/` 网关会忽略），再改成这个文件名。

文件名同网关下载的带声明的 Skill 包：`<网关名>` 是要上传到的网关，`<name>`、`<version>` 取声明，如 `g_bk-sops_demo-task-status-1.0.0-with-declaration.zip`。网关不看 ZIP 的文件名，只看里面的内容：只能有一个顶层目录，名字等于声明的 `name`。已有同名 ZIP 时先删掉再打包。

## 第 7 步：上传

上传只能由网关管理员在浏览器里完成，没有可以代为上传或发布的接口，不要自己去调接口或打开页面上传。最后回复用户时写明：

- ZIP 的完整路径，如 `/home/me/skills/build-apigw-skill/g_bk-sops_demo-task-status-1.0.0-with-declaration.zip`；
- 上传位置：网关 `<网关名>` 的「我的网关」→「MCP」→「Skill」；
- 只有这个网关的管理员能上传；用户不是管理员时，请他把 ZIP 交给管理员；
- 第 5 步是否做了轻校验；没做时提醒用户以页面预检为准；
- 上传发布后，在 Skill 市场下载使用。

页面会先预检，展示 error、warning、渲染后的正文预览，以页面预检为准。预检通过后提交，成功即发布为新的当前版本，所属网关启用时在 Skill 市场可见。版本号在提交时才检查；提交表单里的展示名、描述、标签、版本号会覆盖声明里的值。

warning 逐条看：资源未公开时，调用方无法申请这个资源的权限，问用户是否接受；`SKILL.md` 超过 500 行时，精简 `description` 和 `guide`。

自查、轻校验都通过，上传仍报错的常见情况：

| 页面提示 | 原因 | 处理 |
| --- | --- | --- |
| 声明字段、引用、类型的 error | 改过声明没重新轻校验，或第 4 步漏查（引用的字段不存在、类型和资源定义不一致） | 回到第 3 步改声明，重新做第 4、5 步 |
| 只能调用当前网关，或所有步骤要用同一个环境 | `uses` 里的网关不是要上传的网关，或环境不一致 | 改 `uses`；跨网关的流程拆成多个 Skill |
| 资源不可编排（没有请求参数、方法是 `ANY`、不是普通资源等） | 资源本身不满足要求，声明改不了 | 请网关管理员按第 2 步「检查资源」处理并重新发布，再回到第 2 步重新读取 |
| 网关、环境未启用，或资源在环境里已禁用 | 资源详情里没有这些信息 | 请网关管理员启用后重新上传 |
| 资源不在当前发布版本中，或参数、响应和读到的不同 | 读完资源定义后网关又发布过，或导出的不是目标环境当前的版本 | 回到第 2 步重新读取，按新定义改声明 |
| Skill 已归档 | 同名 Skill 被归档了 | 请管理员先在页面恢复，再上传 |
| 顶层目录名与声明的 name 不一致 | ZIP 里的目录名不对 | 按第 6 步在工作目录下打包 |
| 版本已存在（提交时） | 同名 Skill 已有这个版本号 | 页面会确认是否覆盖；不覆盖就在表单里改大版本号再提交 |
| 版本号需大于已有的最高版本（提交时） | 新版本号不够大 | 在表单里改成更大的版本号再提交 |

## 改已上传的 Skill

在「我的网关」→「MCP」→「Skill」下载这个 Skill（带声明的包），解压到工作目录后只保留 `<name>/declaration.yaml`，在它上面改，改大 `version`、重写 `changelog`，再从第 2 步开始做。
