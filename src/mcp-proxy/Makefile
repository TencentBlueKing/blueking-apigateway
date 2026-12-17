VERSION = `git describe --tags --abbrev=0`
COMMIT=`git rev-parse HEAD`
GOLANGCI_LINT_VERSION ?= v2.15.0
GINKGO_VERSION = $(shell go list -m -f '{{.Version}}' github.com/onsi/ginkgo/v2)

# 检测 Docker Compose 命令（兼容 V1 和 V2）
DOCKER_COMPOSE := $(shell if docker compose version >/dev/null 2>&1; then echo "docker compose"; elif command -v docker-compose >/dev/null 2>&1; then echo "docker-compose"; else echo ""; fi)

.PHONY: init
init: install-ginkgo install-golangci-lint
	# for make mock
	GOBIN=$(LOCALBIN) go install github.com/golang/mock/mockgen@v1.6.0
	# for gofumpt
	GOBIN=$(LOCALBIN) go install mvdan.cc/gofumpt@latest
	# for golines
	GOBIN=$(LOCALBIN) go install github.com/segmentio/golines@latest
	# for goimports
	GOBIN=$(LOCALBIN) go install -v github.com/incu6us/goimports-reviser/v3@latest
	# for swag
	GOBIN=$(LOCALBIN) go install github.com/swaggo/swag/cmd/swag@latest

.PHONY: install-golangci-lint
install-golangci-lint: | $(LOCALBIN)
	curl -sSfL https://raw.githubusercontent.com/golangci/golangci-lint/$(GOLANGCI_LINT_VERSION)/install.sh | sh -s -- -b $(LOCALBIN) $(GOLANGCI_LINT_VERSION)

.PHONY: install-ginkgo
install-ginkgo: | $(LOCALBIN)
	GOBIN=$(LOCALBIN) go install github.com/onsi/ginkgo/v2/ginkgo@$(GINKGO_VERSION)

.PHONY: dep
dep:
	go mod tidy
	go mod vendor

doc:
	$(SWAG) init

.PHONY: mock
mock:
	go generate ./...

.PHONY: lint
lint:
	export GOFLAGS=-mod=vendor
	$(GOLINTER) run
	find . -name "*.go" -not -path "./vendor/*" | xargs -n 1 grep -L 'TencentBlueKing is pleased to ' | grep -v '/mock/' | wc -l | xargs -I {} bash -c '[[ {} -eq 0 ]] && exit 0 || exit 1'

.PHONY: check-license
check-license:
	find . -name "*.go" -not -path "./vendor/*" | xargs -n 1 grep -L 'TencentBlueKing is pleased to ' | grep -v '/mock/'



.PHONY: fmt
fmt:
	$(GOLINTER) fmt


.PHONY: test test-unit
test: TEST_FLAGS :=
test-unit: TEST_FLAGS := --skip-package=tests/integration
test test-unit: install-ginkgo
	$(GINKGO) -r -mod=vendor $(TEST_FLAGS) --output-dir=$(CURDIR) --cover --coverprofile=.coverage.cov ./...

ifeq ($(INTEGRATION_PREBUILT),1)
export MCP_PROXY_DOCKERFILE := tests/integration/Dockerfile.ci
INTEGRATION_TEST := cd tests/integration && ../../integration.test -test.v
else
integration: install-ginkgo
INTEGRATION_TEST = $(GINKGO) -r -mod=vendor ./tests/integration/...
endif

.PHONY: integration
integration:
	@if [ -z "$(DOCKER_COMPOSE)" ]; then \
		echo "Neither 'docker compose' nor 'docker-compose' found. Please install Docker Compose."; \
		exit 1; \
	fi
	cd tests/integration && $(DOCKER_COMPOSE) down -v || true
	cd tests/integration && $(DOCKER_COMPOSE) up -d --build
	@echo "Checking mcp-proxy container status..."
	@cd tests/integration && $(DOCKER_COMPOSE) ps
	@echo "Waiting for mcp-proxy to be healthy..."
	@for i in 1 2 3 4 5 6 7 8 9 10 11 12; do \
		if curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8889/ping | grep -q "200"; then \
			echo "mcp-proxy is ready!"; \
			break; \
		fi; \
		echo "Waiting for mcp-proxy... ($$i/12)"; \
		sleep 5; \
		if [ $$i -eq 12 ]; then \
			echo "mcp-proxy failed to start, showing logs:"; \
			cd tests/integration && $(DOCKER_COMPOSE) logs mcp-proxy; \
			exit 1; \
		fi; \
	done
	($(INTEGRATION_TEST)) || (cd tests/integration && $(DOCKER_COMPOSE) logs mcp-proxy && exit 1)
	cd tests/integration && $(DOCKER_COMPOSE) down -v

.PHONY: integration-down
integration-down:
	@if [ -z "$(DOCKER_COMPOSE)" ]; then \
		echo "Neither 'docker compose' nor 'docker-compose' found. Please install Docker Compose."; \
		exit 1; \
	fi
	cd tests/integration && $(DOCKER_COMPOSE) down -v

.PHONY: cov
cov:
	go tool cover -html=.coverage.cov

GO_BUILD_FLAGS ?=

.PHONY: build
build:
	go build $(GO_BUILD_FLAGS) -ldflags "-X mcp_proxy/pkg/version.Version=$(VERSION) -X mcp_proxy/pkg/version.Commit=$(COMMIT) -X mcp_proxy/pkg/version.BuildTime=`date +%Y-%m-%d_%I:%M:%S` -X 'mcp_proxy/pkg/version.GoVersion=`go version`'" -o bk-apigateway-mcp-proxy

.PHONY: serve
serve: build
	./bk-apigateway-mcp-proxy -c config.yaml

.PHONY: dev-image
dev-image:
	docker build --build-arg VERSION=`git describe --tags --abbrev=0` --build-arg COMMIT=`git rev-parse HEAD`  -f  Dockerfile . -t bk-apigateway-mcp-proxy:development



LOCALBIN ?= $(shell pwd)/bin
$(LOCALBIN):
	mkdir -p $(LOCALBIN)

## Tool Binaries
GOLINES ?= $(LOCALBIN)/golines
GOFUMPT ?= $(LOCALBIN)/gofumpt
SWAG ?= $(LOCALBIN)/swag
GOLINTER ?=$(LOCALBIN)/golangci-lint
GOIMPORTS ?=$(LOCALBIN)/goimports-reviser
GINKGO ?=$(LOCALBIN)/ginkgo
