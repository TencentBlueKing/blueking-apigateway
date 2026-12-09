# 网关 Skill 创建助手

把经蓝鲸 API 网关调用接口的工作流做成「网关 Skill」，常见的是对话里刚跑通的一串调用。一个网关 Skill 只调用一个网关、一个环境；流程跨网关时，按网关拆成多个 Skill。

产物是只含 `<name>/declaration.yaml` 的 ZIP 包，由该网关的管理员在「我的网关」→「MCP」→「Skill」上传。网关按当前发布的资源校验声明、渲染出 `SKILL.md`，发布到 Skill 市场。

你负责第 4 步对照资源定义自查、第 5 步调用轻校验接口检查写法；完整校验在上传预检，以它为准。

下文的 `<skill-dir>` 指本文件所在目录。按第 1 步到第 7 步顺序做，不要跳步。

## 工作目录

开始第 2 步前，在用户指定的目录（没指定就用当前目录）下新建 `build-apigw-skill/`，这次的文件都放在里面，下文的命令都在这里执行。已有这个目录时：接着做同一个 Skill 就直接用，否则另建 `build-apigw-skill-2/`，依次加大编号；不要删除或覆盖已有文件。

```text
build-apigw-skill/
├── g_<网关名>_<name>-<version>-with-declaration.zip   # 第 6 步打包
└── <name>/declaration.yaml                          # 第 3 步写；<name> 等于声明的 name
```

存下来对照的资源定义、导出文件放在其他子目录，不要放进 `<name>/`。

## 选择工具

bk-cli 和蓝鲸网关-Context MCP 都能做第 2 步读资源定义和第 5 步轻校验。开始前按下面的顺序确认，后面各步都按这个顺序选，不要让用户自己选：

1. **bk-cli**：`bk-cli auth status` 能执行、且输出的 `data.has_credentials` 为 `true` 就用它（没有凭据时 `ok` 也是 `true`）。
2. **蓝鲸网关-Context MCP**：工具列表里有 `list_gateways`、`list_gateway_resources`、`retrieve_gateway_api_details`（名字可能带前缀）就用它。没有时把下面的配置给用户，请他加到 Agent 的 MCP 配置里，已有 `mcpServers` 时只加这一项；Agent 能改自己的配置时，征得用户同意后直接加上。

   ```json
   {
       "mcpServers": {
           "bk-apigateway-prod-context": {
               "transportType": "streamable-http",
               "url": "<地址>"
           }
       }
   }
   ```

   - `<地址>`：取 `<skill-dir>/references/how-to-call-apis.md`「不使用 bk-cli」一节的地址模板，网关名填 `bk-apigateway`、环境填 `prod`、路径填 `/api/v2/mcp-servers/bk-apigateway-prod-context/mcp/`。如模板是 `https://{gateway_name}.example.com/<stage><path>` 时，地址是 `https://bk-apigateway.example.com/prod/api/v2/mcp-servers/bk-apigateway-prod-context/mcp/`。模板处没有具体地址（如只写着「网关访问地址」）时，请用户在「MCP 市场」打开「蓝鲸网关-Context」复制配置。
   - 上面是 CodeBuddy 的写法；Cursor 只写 `url`，Claude Code 和 VS Code 用 `"type": "http"`（VS Code 的顶层键是 `servers`）。不用填应用凭据，首次调用按提示授权。多租户部署另加 `headers`：`X-Bk-Tenant-Id` 填租户 ID（问用户），`X-Bkapi-Allowed-Headers` 填 `X-Bk-Tenant-Id`。加完可能要重新加载 Agent 才能看到工具。
3. **都没有**：第 2 步改用资源版本导出文件，第 5 步跳过。

某一步当前工具失败（如 403、404，或这个工具做不了这一步）时换下一个；都不行时按第 3 条。bk-cli 没装或没登录时可以提醒用户，但不要因此停下。

## 第 1 步：还原调用

用户通常只说一句“把刚才 xxx 的流程做成 Skill”。回看对话里的调用，自己推出下面这些，不要让用户重新描述：

- 网关名、环境名；
- 每次调用的方法、路径和调用顺序；
- 每个参数的来源：用户给的、固定值，还是取自前一次响应的哪个字段；
- 最后回复给用户的内容；
- 有没有 POST / PUT / PATCH / DELETE，有就是写操作。

按调用方式推出网关、环境、方法和路径：

- **HTTP 请求**（curl、代码里的 URL）：按 `<skill-dir>/references/how-to-call-apis.md`「不使用 bk-cli」一节的地址模板拆。如模板是 `https://{gateway_name}.example.com/<stage><path>` 时，`https://bk-sops.example.com/prod/get_task_list/2/` 是网关 `bk-sops`、环境 `prod`、路径 `/get_task_list/2/`。对不上模板时问用户。
- **`bk-cli api <网关> <方法> '<路径>'`**：直接取自命令；环境取 `--stage`，没写是 `prod`。
- **`bk-cli <系统> <命令>`**（如 `bk-cli devops ...`）：同样的参数加 `--dry-run` 再跑一次，只预览、不发请求；按 HTTP 请求拆输出里的 `request.method`、`request.url`，模板改用 `bk-cli context status` 输出的 `data.bk_api_url_tmpl`。
对话里没有调用（用户直接描述场景），或调用的是网关 MCP Server 的工具时，到第 2 步按关键词搜索。推不出、或跨了多个网关或环境时再问用户。

## 第 2 步：读取资源定义，拟定方案

声明里不写接口的方法、路径、参数和响应，这些都来自资源定义，即目标环境当前发布版本的 OpenAPI schema；schema 缺的部分才在声明里补写。

### 找到资源

列出网关的资源，按「方法 + 路径模板」匹配调用：模板里的 `{参数名}` 匹配一段实际值，如 `GET /tasks/{id}/` 匹配 `GET /tasks/101/`。没有方法和路径可匹配时，先按关键词找网关，再在网关的资源里搜（MCP Server 的工具按工具名搜），多个候选列给用户选。

### 读取资源定义

按「选择工具」的顺序用下面一种来源。bk-cli 和 Context MCP 只能读到公开资源。

**bk-cli**：

```bash
# 找网关
bk-cli apigateway list_gateways --keyword <关键词>

# 列出网关的公开资源，用方法和路径匹配资源名
bk-cli apigateway list_gateway_apis --gateway_name <网关名> --keyword <关键词> \
  --fields name,method,path,description

# 读资源详情：该环境当前发布的版本，含 OpenAPI schema；环境用 --stage_name，不是 --stage
bk-cli apigateway retrieve_gateway_api_details --gateway_name <网关名> --api_name <资源名> --stage_name <环境名>
```

**Context MCP**：

- `list_gateways`：`query_param` 传 `keyword`。
- `list_gateway_resources`：`path_param` 传 `gateway_name`，`query_param` 传 `keyword` 和 `fields: "name,method,path,description"`。
- `retrieve_gateway_api_details`：`path_param` 传 `gateway_name`、`resource_name`，`query_param` 传 `stage_name`。

**导出文件（含未公开资源）**：请用户在网关的「资源版本」页，导出目标环境当前发布的版本（YAML 或 JSON），资源在 `paths` 里按方法和路径找。不要用别的环境或旧版本的导出文件。

读详情返回「资源【x】不存在」时，可能是名字或环境写错、资源没发布到这个环境，或资源没公开，从返回里分不出来，请用户确认：写错就改了重读；没发布就请网关管理员发布；没公开就改用导出文件。

### 检查资源

逐个检查要用的资源：

- 没有定义请求参数（没有 `parameters`、`requestBody`，也没声明「无请求参数」），或第一个 2xx 响应既没有 `application/json` 的字段、也不是文件（只有 `*/*` 不算文件）：优先请网关管理员补上 schema 并重新发布；改不了网关时，按接口文档或对话里实际的调用和返回，在声明的 `orchestration.resources` 里补写缺的部分（见第 3 步「补写接口定义」），并在 `changelog` 里写明含声明补充。
- 方法是 `ANY`、请求体不是 `application/json`（如表单、文件上传）、路径里的 `{占位符}` 没有对应的 path 参数，或 `kind` 不是 `standard`：请网关管理员改资源并重新发布，声明绕不过。
- 请求参数里有认证凭据（如 `bk_token`）：凭据由调用方注入，不能写进 `inputs`、`with`，也不能补写成参数，请管理员从 schema 里去掉。

请求体是 JSON 数组等非对象类型、第一个 2xx 响应是文件（如 `application/octet-stream`、`text/plain`）时可以编排，写法见第 3 步。

资源未公开时，调用方无法申请它的权限，问用户是否接受。

### 拟定方案

按调用和资源定义自己拟出下面这些，一次列给用户确认，确认前不要写声明：

- 接口和调用顺序，前一次的结果怎么传给后一次；
- 输入：刚才用户给的值做输入，标出必填和默认值；每次都一样的值做固定值；
- 输出：最终回复里要有什么，至少一项；
- 只读还是写操作；
- `name`（上传后不能改）、`display_name`、可选的 `display_name_en`、`tags`、`version`：首次 `1.0.0`；改已上传的 Skill 时，请用户在「我的网关」→「MCP」→「Skill」的版本列表里看已有的最高版本，新版本号要大于它，只比线上版本大不够（线上可能切回过旧版本）；与已有版本号相同是覆盖那一版，上传时要确认覆盖。

记下几条用户原话，写 `description` 和 `guide.example` 时用。

## 第 3 步：写声明

复制 `<skill-dir>/assets/declaration.yaml` 到 `<name>/declaration.yaml`，逐项替换，删掉注释和用不到的可选项。字段的格式和长度见模板注释，写错了第 5 步会报出来；各层都不能有模板以外的键。

`description` 是 Agent 决定用不用这个 Skill 的唯一依据：写做什么、返回什么、是不是写操作；系统中英文名和别名；用户的常用说法，包括不提系统名的说法；容易误用时写清什么时候不要用。

### orchestration

结构参照 GitHub Actions 复合 Action，每步调用一个接口：

- `description`：步骤之间的关系。哪个响应字段贯穿哪些步骤、哪些参数必须一致、哪一步有条件执行。
- `inputs`：每项必填 `type`、`required`、`example`，可选 `default`、`description`。`description` 只写编排提示（取值策略、怎么从用户原话里拟定），参数本身的说明渲染时取自资源定义。
- `outputs`：至少一项，每项 `type`、`description`、`value`；`value` 是一个完整的 `${{ }}` 引用。
- `steps`：顺序即执行顺序，最多 50 步。每步 `id`（小写字母、数字、连字符，不重复）、可选的中文短名 `name`、`uses`、`description`、`with`：
  - `uses`：`<网关名>/<资源名>@<环境名>`，所有步骤是同一个网关（要上传到的网关）、同一个环境。
  - `description`：执行条件、转换、故意不传的参数；轮询写间隔、最多次数、结束条件和立即停止的条件；逐个调用写取哪些元素。没有 `if`，条件都用自然语言写在这里。
  - `with`：键是资源定义里的请求参数名。参数在 path、query、header 还是 body 不用写，渲染时按定义放。请求体是 JSON 数组等非对象类型时，整个请求体用参数名 `$body` 绑定，如 `$body: ${{ inputs.variable_names }}`。
  - 返回文件的步骤（第一个 2xx 响应不是 `application/json`）：后续步骤和 `outputs` 都不能引用它的字段，在步骤 `description` 里写怎么保存、告诉用户什么；`outputs` 取自输入或其他步骤。
- `resources`：可选，见下面「补写接口定义」。
- `guide`：四段 Markdown，没有内容写「无」：
  - `not_for`：不适用的场景，以及应该改用什么；
  - `constraints`：不能重试的调用及原因、参数一致性、回复里要裁掉的内容；
  - `errors`：各类错误怎么判断、怎么处理（停止、提示申请网关权限或业务权限）；
  - `example`：一次完整执行：用户原话 → 每次调用的关键返回 → 回复。

写操作的执行模式说明（用户说了执行就直接执行，要先确认时只确认一次）由渲染器加，不用写进 `guide`。

### 补写接口定义

只在第 2 步「检查资源」发现缺定义、又改不了网关时写。键与该步骤的 `uses` 相同，值用 OpenAPI Operation 的原字段名 `parameters`、`requestBody`、`responses`（声明里其他字段是 snake_case，这里保留 OpenAPI 原名，以后可以原样交给网关管理员粘进资源定义）：

```yaml
  resources:
    demo-gateway/get_task_status@prod:
      parameters:
      - {name: task_id, in: path, required: true, schema: {type: integer}, description: 任务 ID}
      responses:
        "200":
          content:
            application/json:
              schema:
                type: object
                properties:
                  data: {type: object, properties: {state: {type: string, description: 任务状态}}}
```

- 只补网关没定义的部分：网关已有的同名参数、请求体、响应以网关为准，补写的这部分被忽略，上传时有 warning。网关的 JSON 请求体没有任何属性（如只有 `type: object`）、响应没有字段时算没定义，补写的会生效。网关以后补上 schema，声明不用改。
- `parameters` 每项要有 `name`、`in`（`path`、`query`、`header`）和 `schema`，同一个参数只写一次；请求体字段写在 `requestBody`。没有请求参数写 `parameters: []`。
- 不要补写认证凭据（如 `bk_token`、`bk_app_secret`、`access_token`）。
- 依据只能是接口文档或实际调用的返回，不要猜字段；补写会冻结在发布的版本里，写错只能发新版本。
- 补写不能让未发布、未启用或不是 `standard` 的资源变得可用。

### 取值

`with` 的值和 `outputs.value`：

- `${{ inputs.<输入名> }}`：用户输入。
- `${{ steps.<之前步骤的 id>.outputs.<响应字段路径> }}`：之前某一步响应体里的字段，路径相对网关响应体，如 `data.job_instance_id`。
- 其他值都按固定值原样传，如 `return_ip_result: true`。
- `${{ }}` 必须占满整个值，不能和别的文字拼接，也不能写在对象或数组里。
- 路径里 `[n]` 取第 n 个元素，`[]` 取每个元素的该字段。

逐个调用：非数组参数取自带 `[]` 的引用时，这一步对数组的每个元素各调用一次（渲染为 `x-each: true`）。数组参数绑定 `[]` 引用时，收集成一个数组传一次。

### 类型

`type` 写成 `string`、`integer`、`number`、`boolean`、`object`、`null`、`array<string>`、`array<object>`，或用 `|` 组合，如 `integer|string`、`array<string>|null`。

`outputs` 的类型从来源推出：路径里每有一个 `[]` 包一层 `array<…>`；来源步骤是逐个调用的，再包一层。例如 `steps.list.outputs.data[].id` 的 `id` 是 `integer` 时，类型是 `array<integer>`。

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

轻校验不查网关和资源，下面这些对照第 2 步读到的资源定义检查，有不满足的回到第 3 步改：

- `uses`：同一个网关、同一个环境；每个资源都读到了定义，并通过了「检查资源」。
- `resources`：键都是某一步的 `uses`；只补了网关缺的部分；没有认证凭据。
- `with`：参数名都在资源定义（含补写）里；必填参数和 path 参数都写了；没有认证凭据。
- 引用：用到的输入都在 `inputs` 里，每个输入至少绑定到一个步骤的 `with`；`${{ steps.<id>.outputs.<路径> }}` 只引用之前的步骤，路径是该资源响应里有的字段，返回文件的步骤不能引用。
- 类型：输入的 `type` 能传给绑定参数在资源定义里的类型：相同；`integer` 可以传给 `number`；`integer`、`number` 只在 path、query、header 参数上可以传给 `string`，请求体里不行。`example`、`default` 符合 `type`；必填参数不取自选填又没有默认值的输入；`outputs` 的 `type` 按「类型」推出。
- 逐个调用：同一步里取自 `[]` 引用的非数组参数，都来自同一个数组。

## 第 5 步：轻校验

调用轻校验接口检查 YAML 和字段写法，规则和文案与上传预检相同，一次返回全部错误。按「选择工具」的顺序用下面一种。

**bk-cli**：在工作目录下执行

```bash
python -c "import json,sys; print(json.dumps({'declaration': open(sys.argv[1], encoding='utf-8').read()}))" \
  <name>/declaration.yaml \
  | bk-cli api bk-apigateway POST '/api/v2/open/skills/declaration/check/' --body -
```

没有 Python 时，用 `jq -Rs '{declaration: .}' < <name>/declaration.yaml` 生成请求体。输出里的 `status` 是 HTTP 状态码，`data` 是接口的响应体。

**Context MCP**：调用 `check_skill_declaration`，`body_param` 传 `{"declaration": "<declaration.yaml 的全文>"}`，全文原样传，不要改写。返回里的 `status_code` 是 HTTP 状态码，`response_body` 是接口的响应体；状态码不是 2xx 时工具调用报错，报错文本里同样有这两个字段。

按状态码和响应体判断：

- 200：通过。
- 400、响应体里 `error.details` 不为空：声明有错误，逐条看。`field` 是字段路径，下标从 0 开始，如 `orchestration.steps[1].uses`；`message` 说明问题。`field` 为 `null` 时是 YAML 解析失败，按 `message` 里的行号、列号找。一次改完全部错误，再重新校验。
- 400、没有 `error.details`：请求本身不合法，`declaration` 为空或超过 2097152 个字符。
- 两种工具都用不了（如 Context MCP 里没有 `check_skill_declaration`），或返回 403、404：跳过这一步，告诉用户没做轻校验。

每次改了声明，都重新做第 4、5 步。

## 第 6 步：打包

确认 `<name>/` 里只有 `declaration.yaml`，在工作目录下执行（已有同名 ZIP 先删掉）：

```bash
python -m zipfile -c g_<网关名>_<name>-<version>-with-declaration.zip <name>/
```

没有 Python 时用 `zip -r`，或用系统自带的压缩功能压缩 `<name>/` 再改名。网关只看 ZIP 里的内容：只能有一个顶层目录，名字等于声明的 `name`。文件名照网关下载的带声明包取，如 `g_bk-sops_demo-task-status-1.0.0-with-declaration.zip`。

## 第 7 步：上传

上传只能由网关管理员在浏览器里完成，没有代为上传的接口，不要自己去调接口或打开页面。最后回复用户：

- ZIP 的完整路径；
- 上传位置：网关 `<网关名>` 的「我的网关」→「MCP」→「Skill」；用户不是管理员时，请他把 ZIP 交给管理员；
- 第 5 步是否做了轻校验；
- 上传时以页面预检为准，发布后在 Skill 市场下载使用。

页面预检会列出 error、warning 和渲染后的正文预览；提交表单里的展示名、描述、标签、版本号会覆盖声明里的值。用户带着报错回来时：

| 页面提示 | 处理 |
| --- | --- |
| 声明字段、引用、类型的 error | 回到第 3 步改，重新做第 4、5 步 |
| 资源不可编排 | 缺请求参数或响应定义时，请管理员补 schema 并重新发布，或在 `resources` 里补写；其他资源本身的问题请管理员按「检查资源」改好并重新发布，再回到第 2 步重读 |
| 来自声明补充 / 声明补充的这部分被忽略（warning） | 不阻断上传；被忽略说明网关已有定义，可以删掉这部分补写 |
| 资源不在当前发布版本中，或参数、响应和读到的不同 | 读完后网关又发布过，或导出的不是当前版本；回到第 2 步重读 |
| `SKILL.md` 超过 500 行（warning） | 精简 `description` 和 `guide` |
| 其他（网关或环境未启用、Skill 已归档、版本号冲突等） | 按页面提示处理，需要时请管理员操作 |

## 改已上传的 Skill

在「我的网关」→「MCP」→「Skill」下载这个 Skill（带声明的包），解压到工作目录后只保留 `<name>/declaration.yaml`，在它上面改，`version` 改为大于已有的最高版本（如线上切回了 1.0.0、已有最高 2.0.0 时，要大于 2.0.0，不能写 1.1.0）、重写 `changelog`，再从第 2 步开始做。
