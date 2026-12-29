# dashboard

## 初始化开发环境

```shell
make init
```

## 多版本管理

```shell
# 查看当前版本
make edition

# 切换开源版
make edition-ee

# 进入开发模式
make edition-develop
```

## 类型检查

Dashboard 使用锁定的 ty、django-stubs 和 djangorestframework-stubs。先同步开发依赖并激活 EE，再运行与 CI 相同的类型检查。

```shell
uv sync --locked --all-extras --dev
uv run make edition-ee
uv run make type-check
```

类型检查覆盖业务代码和测试，排除 `conf/`、`migrations/` 和 `editions/` 目录。当前诊断基线为空。类型错误会使检查失败，测试代码中的部分诊断以警告形式报告。

```shell
# 查看原始诊断，包括基线内的条目
uv run ty check
# 修正现有诊断后重新生成基线并核对差异
uv run ty check --baseline ty-baseline.json --update-baseline
```

## 本地开发

准备数据库

```sql
# 新建数据库(在 MySQL 中操作)
CREATE DATABASE IF NOT EXISTS `bk_apigateway` DEFAULT CHARACTER SET utf8 COLLATE utf8_general_ci;
CREATE DATABASE IF NOT EXISTS `bk_esb` DEFAULT CHARACTER SET utf8 COLLATE utf8_general_ci;
```

```shell
# 进入项目根路径
cd src/dashboard

# 建议使用虚拟环境
# 安装依赖包
uv sync


# 修改配置文件
cd apigateway
cp apigateway/conf/.env.tpl apigateway/conf/.env
# 编辑 apigateway/conf/.env 文件，修改数据库连接信息/域名配置等

# migrate
python manage.py migrate
python manage.py migrate --database bkcore

# 启动进程
python manage.py runserver
```

根据 [dashboard-front/README.md](../dashboard-front/README.md) 拉起前端后, 可以配置`nginx`反向代理

一份示例的 Nginx 配置（只包含 server 部分）如下：

```nginx
    server {
        listen        80;
        server_name   dev-apigw.example.com;

        location / {
            proxy_pass http://127.0.0.1:8888;
        }
        location /backend/ {
            proxy_pass http://127.0.0.1:8000;
        }
    }
```

## 如何维护插件类型

1. 在本地环境中，执行 `make load_fixtures` 命令，保证数据库数据和线上一致；
2. 启动本地开发服务 `python manage.py runserver`，进入 /backend/admin42/plugin/ 修改相关模型；
   - 对于插件类型，code 确定后不可随便修改，会影响其他环境的数据迁移；
   - 对于插件表单，注意提供中文（`language=""`）和英文（`language="en"`）两个版本的记录；
3. 确认数据库数据正确之后，执行 `make dump_fixtures` 命令自动更新 apigateway/fixtures/plugins.yaml 文件，确认写入内容是否符合预期。

## 注意概念转换: API -> Gateway

最早网关的概念叫 `API`, 后来重构转换为 `Gateway`

希望整体代码统一逻辑, 所有地方出现网关都是 `Gateway`

后续新增代码, 必须使用统一的`Gateway`概念

例外:(当前)
1. 前端还在使用`api_id`等概念(出参/入参) => 需要统一修改
2. db以及orm的foreign key还是`api=`以及`api_id=`, 涉及managers.py以及所有 `X.objects.filter(api=gateway)`

## 清理已注销应用的权限

在 `src/dashboard/apigateway` 下执行。先从开发者中心获取已注销超过一年且编码未被复用的应用名单。
命令不查询开发者中心，也不判断注销时间。默认仅预览去重后的应用数及匹配的两类授权数量。

```shell
python manage.py cleanup_deleted_app_permissions --app-codes demo-app another-app
# 批量预览可改用 UTF-8 纯文本文件，每行一个 app_code，无表头
python manage.py cleanup_deleted_app_permissions --file deleted-apps.txt
# 核对目标数据库、名单和预览结果后，使用同一份文件执行删除
python manage.py cleanup_deleted_app_permissions --file deleted-apps.txt --apply
```

`--apply` 会删除名单内应用在所有网关的网关级和资源级授权，包括有效和永久授权。
申请单、审批历史和 MCP Server 授权保留。名单包含非法编码、OAuth2 内置应用或 MCP 虚拟应用时，整批拒绝执行。

删除时按主键分批，每批最多删除 500 条网关级授权和 500 条资源级授权，两张表在批内一起提交，批间暂停 100 毫秒。
执行中断时，已提交的批次会保留，同一应用的授权可能只清理了一部分。重新确认名单中的编码未被复用后，可先预览剩余数量，再重跑清理命令。
