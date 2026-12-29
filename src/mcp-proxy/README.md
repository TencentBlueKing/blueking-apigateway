# mcp-proxy

This project is a proxy for mcp

[Go SDK v1.9.1 第一阶段升级说明和调用方兼容性检查](docs/go_sdk_v1_9_1_upgrade.md)

用户态和应用态 Streamable HTTP 默认支持 `2026-07-28` 和原四版 MCP 协议。要恢复为仅支持原四版，在 `config.yaml` 中设置 `mcpServer.enableProtocol20260728: false` 并重启。旧式 SSE 始终保留四版。切换前请阅读[开关与回滚说明](docs/go_sdk_v1_9_1_upgrade.md#协议开关与回滚)。

## develop

- `go >= 1.27.3` required

build and run

```bash
# install tools
make init

# download vendor
make dep

# build
make build

# build and serve
make serve

```

develop and test

```bash
# unit tests with coverage (no running proxy required)
make test-unit

# all tests, including integration specs when the proxy is available
make test

# generate mock files
make mock


# do format
make fmt

# check lint
make lint

# build image
make dev-image
```

## Integration tests

Run `make integration` locally to build the proxy from source and run the
integration suite with Docker Compose. This uses the main [Dockerfile](Dockerfile).

[CI](../../.github/workflows/mcp-proxy.yml) runs `make integration INTEGRATION_PREBUILT=1`
with two executable files from the same build in `src/mcp-proxy/`:

- `bk-apigateway-mcp-proxy` is a Linux binary built with `CGO_ENABLED=0` for
  the target container architecture. [Dockerfile.ci](tests/integration/Dockerfile.ci)
  copies it into the test image.
- `integration.test` is compiled with `go test -c` for the runner and runs
  outside the container.

The [image workflow](../../.github/workflows/mcp-proxy-image.yml) builds the
main Dockerfile separately when the Dockerfile, .dockerignore, Makefile, Go
module files or the workflow itself change. It does not publish the image.
