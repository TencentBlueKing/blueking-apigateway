# Dashboard 单元测试

以下命令均在 `src/dashboard` 执行。首次准备环境：

```bash
uv sync --locked --all-extras --dev
uv run make edition-ee
```

需要验证其他 edition 时，先激活对应 overlay。单独设置 `EDITION` 不会切换源文件。
Makefile 测试入口会加载 `apigateway/apigateway/conf/unittest_env` 并指定 Django settings，
不需要复制环境变量或手动进入 Django 项目目录。

## 选择测试范围

| 场景 | 命令 | 覆盖范围 |
| --- | --- | --- |
| 局部修改、回归开发 | `uv run make test-fast TEST_WORKERS=0 TEST_PATHS=apigateway/tests/path/to/test_file.py` | 指定路径的普通测试，不执行迁移 |
| 普通测试全集快跑 | `uv run make test-fast` | 全部未标记 `migration` 的测试，不执行迁移 |
| 迁移专项 | `uv run make test-migrations` | 标记 `migration` 的测试，启用迁移 |
| 广泛/共享改动、CI 完整门禁 | `uv run make test` | 包含迁移测试的完整集合，启用迁移 |
| 上轮失败项复查 | `uv run make test-lf` | pytest 缓存记录的失败项；没有记录时按 pytest 默认行为执行全部 |
| 覆盖率 | `uv run make test-cov` | 启用迁移并统计覆盖率 |
| 单进程调试 | `uv run make test-pdb TEST_PATHS=apigateway/tests/path/to/test_file.py` | 指定路径，失败时进入调试器 |

局部修改先运行受影响测试，再按调用关系扩展范围。Python 代码修改还需
`uv run make lint-check`。修改共享 fixture、测试配置、跨模块行为时运行完整门禁。
`test-fast` 和 `test-lf` 均不能代替完整门禁；迁移改动还需检查受影响的普通行为。
已有检查通过后，只有相关代码、输入、运行环境、命令或范围改变才需要重跑。

## 并发与筛选

并行入口使用 pytest-xdist 的 `worksteal`，避免耗时较长的模块被整组分给一个 worker。
除迁移专项外，默认 `TEST_WORKERS=auto`，由 xdist 自动探测 CPU 数，最多 8 个 worker。
安装了 psutil 时，`auto` 按物理核数计数；否则使用可用 CPU 数的回退探测。
迁移专项默认 2 个 worker，减少少量用例重复建库的开销。
通过命令行或环境变量设置 `TEST_WORKERS` 可覆盖目标默认值；显式数字不受自动上限限制，
`0` 表示不启用并行，适合少量测试。

```bash
uv run make test TEST_WORKERS=16
uv run make test-fast TEST_WORKERS=0 TEST_PATHS=apigateway/tests/utils/test_sensitive_cleaner.py
uv run make test-fast TEST_WORKERS=0 TEST_PATHS='apigateway/tests/path/to/test_file.py::TestClass::test_method'
uv run make test-fast TEST_PATHS='apigateway/tests/biz/resource apigateway/tests/apis/web/resource'
PYTEST_ADDOPTS='--durations=20 --tb=short' uv run make test
```

`TEST_PATHS` 相对 `src/dashboard/apigateway`，支持多个路径及 pytest nodeid。
`test` 默认执行全集；设置 `TEST_PATHS` 或其他筛选条件后只能报告为指定范围验证。
迁移测试在 `test-fast` 中会被排除，即使 `TEST_PATHS` 指定了该文件；请使用 `test-migrations`。

## 迁移测试与数据库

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

### Ruff 专项规则

Dashboard 在 `lint/ruff/` 中按规则存放配置。全项目规则放在 `lint/ruff/global/*.toml`，
由 `make lint`、`make lint-check` 和 Ruff pre-commit hook 自动发现并逐份运行。
前两个命令检查全项目，pre-commit 按变更的 Python 文件检查。
新规则按检查范围配置自己的 Ruff 选项，并通过 `extend = "../../../pyproject.toml"` 继承基础配置。

限定到类的规则和对应脚本放在 `lint/ruff/scoped/`。MCP 权限展示名规则由
`make lint-mcp-permission-display-names` 执行，并接入 `make lint-check`。
`.dockerignore` 将整个 `lint/` 目录排除出 Dashboard 镜像构建上下文。

### OpenAPI 一致性检查

`lint/openapi/` 存放检查脚本及其规则配置。用 `uv run make lint-openapi` 单独运行，
也可通过 `uv run make lint-check` 与其他 Dashboard 检查一起运行。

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
uv run make test-fast TEST_WORKERS=0 TEST_PATHS='apigateway/tests/utils/test_stage_publish_lock.py apigateway/tests/biz/release/test_stage_publish_lock.py'
```

工厂测试验证锁键兼容、配置按调用读取及不同网关或环境的隔离；互斥测试验证三个入口的
六种两两争用方向、等待期间不执行业务动作，以及持锁方释放后被阻塞入口能够继续执行。
这些测试使用 FakeRedis，不代表实际 Redis 或数据面部署的端到端验证。
