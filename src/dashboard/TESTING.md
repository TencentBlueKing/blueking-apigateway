# Dashboard 测试

以下命令均在 `src/dashboard` 执行。首次准备环境：

```bash
uv sync --locked --all-extras --dev
uv run make edition-ee
```

需要验证其他 edition 时，先激活对应 overlay。单独设置 `EDITION` 不会切换源文件。
Makefile 测试入口会加载 `apigateway/apigateway/conf/unittest_env` 并指定 Django settings，
不需要复制环境变量或手动进入 Django 项目目录。

## 测试分层

这里说明[项目测试分层](../../TESTING.md)中的 Dashboard L1–L3。跨组件发布和网关转发见
[项目级 L4、L5 测试](../../test/README.md)。

所有用例放在 `apigateway/apigateway/tests/` 的三层目录中。按**要证明的行为**选择目录。
同一个需求可以有多层证据。同一组边界输入只在能验证该规则的最低层完整枚举。

| 层级 | 归属与边界 | 环境健康检查示例 |
| --- | --- | --- |
| [L1 单元](apigateway/apigateway/tests/unit/) | 独立验证规则、转换、校验。禁用数据库、View 和请求客户端。可用 RequestFactory 组装单个函数的输入 | [状态码上下界和重复值](apigateway/apigateway/tests/unit/apis/test_health_check_serializers.py) |
| [L2 集成](apigateway/apigateway/tests/integration/) | 验证 API、ORM、事务、迁移或多模块契约。直接调用 View 用 `request_view`，需要中间件时用 `APIClient` | [Sync 拒绝错误配置且不写审计](apigateway/apigateway/tests/integration/apis/v2/sync/test_sync_contracts.py) |
| [L3 验收](apigateway/apigateway/tests/acceptance/) | 按用户目标组织。使用不同角色通过本机真实 HTTP 操作并回读结果 | [配置保存成功后错误更新保留旧配置](apigateway/apigateway/tests/acceptance/stage/test_health_check_update.py) |

- L1、L2 保留被测模块路径。一个源文件涉及两层时分开写。数据库唯一性校验归 L2，
  不访问数据库的字段规则归 L1。用替身模拟单个依赖的返回或异常来验证独立规则可以放在 L1。
  查询、过滤、事务语义应在 L2 使用真实测试库验证。路由注册、跨模块调用、网络协议和子进程
  契约也归 L2，无需访问数据库时标记 `no_meta_schema`。
  测试数据工具放在 [utils](apigateway/apigateway/tests/utils/)，
  只供一层使用的 Fixture 就近放置。禁止跨层导入。
- L3 每个场景用 `@pytest.mark.acceptance("业务域.稳定场景名")` 关联验收标准。
  也可以用 `scenario=` 指定场景名。不同测试函数不得共用同一个场景名，同一函数的参数化用例可共用。
  用例名写清操作和预期。复用 [身份客户端](apigateway/apigateway/tests/acceptance/conftest.py)。
  在用例体内通过该场景的客户端发起业务请求。登录初始化、进程内调用和无关的后台请求均不计入。
  前置数据可用 DDF，过程走接口，检查业务结果、拒绝路径及失败后的状态。
  不注入 request 身份、不替换内部业务逻辑。必要时只模拟外部依赖并说明验证边界。
- L3 使用 pytest-django 的 `live_server` 和 `httpx2`。每个 worker 在本机随机端口启动 Django，
  使用独立的内存 SQLite。不同 Agent 各用一个 worktree，避免共享 edition 链接和清理文件。
  Web 使用模拟登录服务、仅限本机的 Cookie 和 CSRF，应用调用使用测试密钥签发的 JWT。
  事务提交后正常触发回调，在 Celery 发送任务处停止。发布场景验证版本快照及投递的发布 ID 和数据面 ID。
  测试入口在 Django 启动前固定单租户默认值，多租户场景在用例中显式覆盖。
  真实数据库锁、网关转发、异步下发和浏览器操作
  仍需对应环境验证。现有 Bruno 和 BDD 要求不变。
- `lint-check` 检查文件位置、跨层导入和显式违规调用。pytest 收集时检查数据库 Fixture 依赖、
  迁移及验收标记。L1 禁止 Django 测试类和放开数据库访问的 fixture。
  [共享规则](apigateway/apigateway/tests/layer_fixtures.py)供 lint 和 pytest 收集检查使用。
  [L1 目录的 fixture](apigateway/apigateway/tests/unit/conftest.py) 拦截动态获取数据库和
  `live_server` 的请求，即使同一 worker 已在其他层启动服务或建库。
  L3 的测试函数执行期间必须有请求抵达当前 `live_server`。评审时仍需检查间接 Mock 和场景归属。
- [匿名访问矩阵](apigateway/apigateway/tests/integration/apis/test_anonymous_access.py) 覆盖 DRF 枚举器发现的
  Dashboard 路由，包含账户信息接口。普通 Django 视图不在范围内。区分 v1、Web/v2 的错误结构。公开接口和独立 token 回调须单列行为断言。
  该矩阵不代表已验证每个接口的正常业务、权限范围和写入副作用。

## 按业务选择 L3 验收

在 `src/dashboard` 下运行 `uv run make test-acceptance` 验证全部本机 HTTP 流程。
只改一个业务域时可先按目录运行，例如
`uv run make test-fast TEST_WORKERS=0 TEST_PATHS=apigateway/tests/acceptance/permission`。

| 目录 | 重点回读的结果 |
| --- | --- |
| [permission](apigateway/apigateway/tests/acceptance/permission/) | 申请、部分审批、MCP 免审批、撤销、续期、撤权及 ITSM 重复回调后的单据和实际授权 |
| [gateway](apigateway/apigateway/tests/acceptance/gateway/) | 管理员交接、原会话权限和停用删除后的可见性 |
| [resource](apigateway/apigateway/tests/acceptance/resource/) | 路由、插件、标签、文档、版本协议及 MCP 引用，检查失败后的原值和未选中资源 |
| [release](apigateway/apigateway/tests/acceptance/release/) | 双环境快照、OAuth2 范围、重复发布、私有文档、下架联动和版本删除 |
| [stage](apigateway/apigateway/tests/acceptance/stage/) | 环境变量和后端配置隔离、健康检查、AI 凭据掩码和引用保护 |
| [mcp_server](apigateway/apigateway/tests/acceptance/mcp_server/) | 管理端编辑后不同调用者看到的服务、别名、标签和安装信息，以及关联应用通过 Sync 读取已停用的私有服务配置 |
| [skill](apigateway/apigateway/tests/acceptance/skill/) | 安装包内容、版本覆盖确认及归档前后的下载权限 |

以下两项在 L2 跟踪，尚未确定的业务规则不计入 L3 验收。

- [旧版 MCP 批查](https://github.com/TencentBlueKing/blueking-apigateway/pull/3661) 已废弃。
  [回归测试](apigateway/apigateway/tests/integration/apis/v2/test_mcp_tenant_isolation.py)
  约束接口私有注册、应用授权和租户范围。已授权应用能否查询同租户私有服务仍需确认。
- [归档导入](https://github.com/TencentBlueKing/blueking-apigateway/pull/3680#issuecomment-7515273684)
  已处理 ConfigMap 隐藏目录。普通目录中同资源同语言的文档重复时，首次导入会返回 500。
  [同步接口测试](apigateway/apigateway/tests/integration/apis/v2/sync/test_views.py) 用严格 xfail 跟踪该错误。
  待明确拒绝或去重策略后，补齐新建与更新的结果断言。

## 选择测试范围

| 场景 | 命令 | 覆盖范围 |
| --- | --- | --- |
| L1 单元 | `uv run make test-unit` | 仅 unit，不建测试库 |
| L2 集成 | `uv run make test-integration` | 仅 integration，含迁移 |
| L3 验收 | `uv run make test-acceptance` | 仅 acceptance，按当前模型建表 |
| 局部修改、回归开发 | `uv run make test-fast TEST_WORKERS=0 TEST_PATHS=apigateway/tests/unit/path/to/test_file.py` | 指定路径的普通测试，不执行迁移 |
| 普通测试全集快跑 | `uv run make test-fast` | 全部未标记 `migration` 的测试，不执行迁移 |
| 迁移专项 | `uv run make test-migrations` | 标记 `migration` 的测试，启用迁移 |
| 广泛/共享改动、CI 完整门禁 | `uv run make test` | 包含迁移测试的完整集合，启用迁移 |
| 上轮失败项复查 | `uv run make test-lf` | pytest 缓存记录的失败项；没有记录时按 pytest 默认行为执行全部 |
| 覆盖率 | `uv run make test-cov` | 启用迁移并统计覆盖率 |
| 单进程调试 | `uv run make test-pdb TEST_PATHS=apigateway/tests/unit/path/to/test_file.py` | 指定路径，失败时进入调试器 |

局部修改先运行受影响测试，再按调用关系扩展范围。Python 代码修改还需
`uv run make lint-check`。修改共享 fixture、测试配置、跨模块行为时运行完整门禁。
`test-fast` 和 `test-lf` 均不能代替完整门禁；迁移改动还需检查受影响的普通行为。
已有检查通过后，只有相关代码、输入、运行环境、命令或范围改变才需要重跑。

## 并发与筛选

并行入口使用 pytest-xdist 的 `worksteal`，避免耗时较长的模块被整组分给一个 worker。
L1 默认 4 个 worker，L3 默认单进程。L2、全量和快跑默认 `TEST_WORKERS=auto`，由 xdist 自动探测 CPU 数，最多 8 个 worker。
安装了 psutil 时，`auto` 按物理核数计数；否则使用可用 CPU 数的回退探测。
迁移专项默认 2 个 worker，减少少量用例重复建库的开销。
通过命令行或环境变量设置 `TEST_WORKERS` 可覆盖目标默认值；显式数字不受自动上限限制，
`0` 表示不启用并行，适合少量测试。需要给其他开发任务留出 CPU 时，可设置
`TEST_WORKERS=4`。每个 worker 都要收集所选测试，局部开发优先缩小 `TEST_PATHS`。

完整的 `test-integration` 在至少 6 个 worker 时按数据库依赖并行分组。
例如 8 个 worker 中，2 个跑迁移专项，1 个跑需要额外数据库的测试，其余 5 个跑普通集成测试。
[分组入口](apigateway/apigateway/tests/integration_groups.py) 在建库前按 pytest 标记和 Django 类声明分配用例，
迁移标记优先。各组均启用真实迁移，独立建库。入口核对完整用例 ID 和各组并集，漏跑、重复或任一组失败都会返回非零。
各组实时输出进度。每个完成收集的 worker 独立写清单，允许崩溃后替补。
各组结束时将实际收到 teardown 报告的用例与该组清单核对，跳过和 setup 失败也计入。
如有差异，分别输出缺失和多出的执行次数，每类最多列出 5 个不同的用例 ID。
各组临时缓存分开写，完成后合并失败记录供 `test-lf` 使用。清单缺失或校验失败时保留旧记录和本次已知失败。

`TEST_WORKERS=0` 可单进程调试。少于 6 个 worker 或通过命令行、`PYTEST_ADDOPTS` 传入筛选、报告等参数时，
L2 沿用单次 pytest 调用。禁用缓存或使用 `--` 分隔路径时也沿用单次调用。
仅传 `--durations=…`、`--durations-min=…`、`--tb=…` 时仍支持分组。
`make test` 保留原有全量门禁，不启用该分组。

测试命令沿用 Python 的字节码缓存设置。默认情况下，后续运行可复用 `__pycache__`
中的编译结果，仍会重新执行测试并初始化所需的测试数据库。

```bash
uv run make test TEST_WORKERS=16
uv run make test-fast TEST_WORKERS=0 TEST_PATHS=apigateway/tests/unit/utils/test_sensitive_cleaner.py
uv run make test-fast TEST_WORKERS=0 TEST_PATHS='apigateway/tests/unit/path/to/test_file.py::TestClass::test_method'
uv run make test-fast TEST_PATHS='apigateway/tests/unit/biz/resource apigateway/tests/integration/biz/resource apigateway/tests/integration/apis/web/resource'
PYTEST_ADDOPTS='--durations=20 --tb=short' uv run make test
```

三个分层命令固定运行整层。选单个文件或场景时使用 `test-fast` 或 `test`。
`TEST_PATHS` 相对 `src/dashboard/apigateway`，支持多个路径及 pytest nodeid。
`test` 默认执行全集；设置 `TEST_PATHS` 或其他筛选条件后只能报告为指定范围验证。
迁移测试在 `test-fast` 中会被排除，即使 `TEST_PATHS` 指定了该文件；请使用 `test-migrations`。

## 测试数据准备

L1 自动跳过数据库和 Schema 初始化。其他层无须默认数据时可用 `pytest.mark.no_meta_schema` 跳过默认 schema 和隐式数据库访问。
仍需 ORM 时显式标记 `pytest.mark.django_db`。
`fake_gateway` 只创建本地网关、管理员和认证配置。验证 IAM 同步时，在测试中显式调用成员写入流程。

## 迁移测试与数据库

默认只启用 `default` 数据库。测试或其 fixture 读写 ESB 的 `bkcore` 时，必须在用例或测试类上显式声明。
pytest 用 `@pytest.mark.django_db(databases=["default", "bkcore"])`，已有事务参数须保留。
Django `TestCase` 和 `TransactionTestCase` 在类中设置 `databases = {"default", "bkcore"}`。
确认用例可单独运行，不能依赖其他测试顺带创建数据库。
示例见 [ESB 申请记录查询](apigateway/apigateway/tests/integration/apis/v2/inner/test_views_esb.py)。

`migration` 按测试语义分类，既包含历史 schema 的迁移执行测试，也包含直接调用
数据回填/反向函数的测试（例如 `test_migration_gateway_is_official.py`）。后者即使可以
在 `--nomigrations` 下运行，也归入迁移专项，由专项入口和完整门禁覆盖。

迁移专项文件使用 `test_migration*.py` 命名。collection 会在 `-m` 筛选前自动加上
`pytest.mark.migration`，避免新文件因漏写标记混入快跑集合。已有显式标记仍然有效；
其他命名的混合测试模块必须对迁移测试显式加标。事务测试仍需保留原有数据库隔离方式：

```python
pytestmark = [pytest.mark.migration, pytest.mark.django_db(transaction=True)]
```

完整门禁和迁移专项入口显式启用 `--migrations`。快跑入口使用 `--nomigrations`，
从当前模型创建测试表，因此不能证明历史迁移、数据回填或升级路径正确。
CI 继续运行 `make test`，覆盖普通测试与迁移测试。

默认测试数据库是各 worker 独立的内存 SQLite。`--reuse-db` 不会让内存库在下一次
命令中继续存在；每次运行仍会初始化数据库。若以后配置持久测试库，模型或迁移变化后
需要重建数据库，并保证不同工作树、edition 和 worker 不共享可变测试数据。

## 自定义检查

Ruff 专项规则、OpenAPI 一致性检查和执行入口见 [lint/AGENTS.md](lint/AGENTS.md)。

## 发布锁约束

Web 发布、业务发布和恢复命令共用
[`stage_publish_lock(gateway_id, stage_id)`](apigateway/apigateway/utils/stage_publish_lock.py)。
工厂保留 `lock_{gateway_id}_{stage_id}` 锁键，并在每次调用时读取现有超时和重试配置。
新增发布或恢复入口也应使用这个工厂。

`pyproject.toml` 中的 Ruff `TID251` 规则在 API 文件中限制直接读取
`settings.REDIS_PUBLISH_LOCK_RETRY_GET_TIMES`，唯一例外是工厂内带理由注释的读取行。
`lint/ruff/global/stage-publish-lock.toml` 继承基础配置，单独在所有层检查这个锁配置规则，
避免 API 环境变量规则对其他层的豁免同时屏蔽锁配置检查。
不要为工厂添加整文件豁免，以免屏蔽未来新增的同类规则。
该静态规则不能识别用字面量参数手工构造的 `Lock`；这类偏离由共用入口约定和互斥测试约束。

复验静态规则时，临时在
[`ReleaseCreateApi.create`](apigateway/apigateway/apis/web/release/views.py)
现有 `with stage_publish_lock(gateway_id, stage_id):` 之前添加违规探针，
并在该模块导入 `from django.conf import settings`：

```python
_ = settings.REDIS_PUBLISH_LOCK_RETRY_GET_TIMES
```

运行 `uv run make lint-check`，应在 Ruff 阶段报告 `TID251` 并以非零状态退出。
随后删除探针及其临时导入，保留调用锁工厂的通过样本，再运行以下检查：

```bash
uv run make lint-check
uv run make test-fast TEST_WORKERS=0 TEST_PATHS='apigateway/tests/unit/utils/test_stage_publish_lock.py apigateway/tests/integration/biz/release/test_stage_publish_lock.py'
```

工厂测试验证锁键兼容、配置按调用读取及不同网关或环境的隔离；互斥测试验证三个入口的
六种两两争用方向、等待期间不执行业务动作，以及持锁方释放后被阻塞入口能够继续执行。
这些测试使用 FakeRedis，不代表实际 Redis 或数据面部署的端到端验证。
