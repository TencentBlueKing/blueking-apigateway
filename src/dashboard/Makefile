FORCE:

.PHONY: init
init:
	pip install -U pip setuptools
	pip install uv==0.12.14
	uv sync
	pip install pre-commit
	pre-commit install

.PHONY: lint
lint:
	ruff format --config=pyproject.toml --force-exclude .
	ruff check --config=pyproject.toml --force-exclude --fix .
	sh lint/check.sh .
	$(MAKE) type-check
	cd apigateway && lint-imports --config=../pyproject.toml && cd ..
	python3 $(OPENAPI_LINT_SCRIPT)

.PHONY: lint-check
lint-check:
	ruff check --config=pyproject.toml --force-exclude . || (echo "ruff check fail"; exit 1)
	sh lint/check.sh .
	$(MAKE) lint-mcp-permission-display-names
	$(MAKE) type-check
	cd apigateway && lint-imports --config=../pyproject.toml || (echo "importlinter check fail"; exit 1) && cd ..
	python3 $(OPENAPI_LINT_SCRIPT) || (echo "openapi check fail"; exit 1)

.PHONY: type-check
type-check:
	ty check --python "$$(command -v python)" --baseline ty-baseline.json --exclude 'apigateway/apigateway/tests/**'
	ty check --python "$$(command -v python)" --baseline ty-baseline.json --exit-zero-on-warning apigateway/apigateway/tests

.PHONY: lint-mcp-permission-display-names
lint-mcp-permission-display-names:
	python3 lint/ruff/scoped/check_mcp_permission_display_names.py



# ====== dependencies ======

uv.lock: pyproject.toml
	uv lock

VERSION: pyproject.toml
	uvx --from=toml-cli toml get --toml-path=pyproject.toml project.version > apigateway/VERSION

.PHONY: update
update: VERSION

# ====== test ======

TEST_PATHS ?= apigateway/tests
DEFAULT_TEST_WORKERS = auto
TEST_WORKERS ?= $(DEFAULT_TEST_WORKERS)
PYTEST_RUN = cd apigateway && . apigateway/conf/unittest_env && python -m pytest
TEST_CLEAN = rm apigateway/*.sqlite3 apigateway/dashboard-*.log > /dev/null 2>&1 || true
PYTEST_COMMON_ARGS = --ds apigateway.settings --reuse-db \
	-n $(TEST_WORKERS) $(if $(filter auto logical,$(TEST_WORKERS)),--maxprocesses 8) \
	--dist worksteal

.PHONY: test
test:
	$(PYTEST_RUN) \
		$(PYTEST_COMMON_ARGS) --migrations $(TEST_PATHS)
	$(TEST_CLEAN)

# Layer targets select a fixed directory. Use test-fast TEST_PATHS=... for individual cases.
.PHONY: test-unit test-integration test-acceptance
test-unit: DEFAULT_TEST_WORKERS = 4
test-acceptance: DEFAULT_TEST_WORKERS = 0
test-unit test-acceptance:
	$(PYTEST_RUN) $(PYTEST_COMMON_ARGS) --nomigrations apigateway/tests/$(@:test-%=%)
	$(TEST_CLEAN)

test-integration:
	$(PYTEST_RUN) $(PYTEST_COMMON_ARGS) --migrations -p apigateway.tests.integration_groups apigateway/tests/integration
	$(TEST_CLEAN)

.PHONY: test-fast
test-fast:
	$(PYTEST_RUN) \
		$(PYTEST_COMMON_ARGS) --nomigrations -m 'not migration' $(TEST_PATHS)
	$(TEST_CLEAN)

.PHONY: test-migrations
test-migrations: DEFAULT_TEST_WORKERS = 2
test-migrations:
	$(PYTEST_RUN) \
		$(PYTEST_COMMON_ARGS) --migrations -m migration $(TEST_PATHS)
	$(TEST_CLEAN)

.PHONY: test-lf
test-lf:
	$(PYTEST_RUN) \
		$(PYTEST_COMMON_ARGS) --migrations --lf $(TEST_PATHS)
	$(TEST_CLEAN)

.PHONY: test-cov
test-cov:
	$(PYTEST_RUN) \
		$(PYTEST_COMMON_ARGS) --migrations --cov=. --maxfail 1 $(TEST_PATHS)
	$(TEST_CLEAN)

.PHONY: test-pdb
test-pdb:
	$(PYTEST_RUN) \
		-vv \
		--ds apigateway.settings \
		--reuse-db \
		--migrations \
		--pdb \
		--maxfail 1 \
		$(TEST_PATHS)

# ====== edition ======

.PHONY: edition
edition:
	editionctl info

.PHONY: edition-te
edition-te:
	editionctl activate TE

.PHONY: edition-ee
edition-ee:
	editionctl activate EE

.PHONY: edition-develop
edition-develop:
	editionctl develop

.PHONY: edition-reset
edition-reset:
	editionctl reset

# ====== image ======
#
.PHONY: _build_dir
_build_dir:
	rm -rf ./build || true
	mkdir build build/bin
	make clean
	cp -r apigateway/* ./build/
	cp uv.lock ./build/
	cp pyproject.toml ./build/
	cp -r bin/* ./build/bin/
	rm -rf ./build/apigateway/editions
	rm -rf ./build/apigateway/tests
	rm -rf ./build/apigateway/conf/unittest_env
	rm -rf ./build/apigateway/edition-metadata.json
	rm -rf ./build/apigateway/.gitignore

.PHONY: _clean_build_dir
_clean_build_dir:
	rm -rf ./build || true

.PHONY: _build_image
_build_image:
	$(eval name ?= apigateway-dashboard)
	docker build \
		--no-cache \
		-t "${name}" \
		--build-arg PYPI="${pypi}" \
		.

.PHONY: image-ee
image-ee:
	editionctl activate --linker-type copy EE
	make _build_dir
	make _build_image
	make _clean_build_dir

.PHONY: image-te
image-te:
	editionctl activate --linker-type copy TE
	make _build_dir
	make _build_image
	make _clean_build_dir

.PHONY: dev-ee-image
dev-ee-image:
	editionctl activate --linker-type copy EE
	make _build_dir
	docker build \
		-t "apigateway-dashboard:development" \
		--build-arg PYPI="${pypi}" \
		.
	make _clean_build_dir
	# docker tag apigateway-dashboard:development mirrors.tencent.com/build/blueking/apigateway-dashboard:v1.17.10-alpha.2
	# kubectl get pods | grep bk-apigateway-dashboard | grep -v 'Completed' | grep -v 'fe' | awk '{print $$1}' | xargs -n 1 kubectl delete pod


# ====== plugins ======

apigateway/fixtures/plugins.yaml: FORCE
	cd apigateway && python manage.py dump_plugin_data -f apigateway/fixtures/plugins.yaml

.PHONY: dump_fixtures
dump_fixtures: apigateway/fixtures/plugins.yaml

.PHONY: load_fixtures
load_fixtures:
	cd apigateway && python manage.py loaddata -i apigateway/fixtures/*.yaml

# ====== OpenAPI Consistency Lint ======
#
# Usage:
#   make lint-openapi                     # Check all APIs
#   make lint-openapi SCOPE=v2_sync       # Check only v2 sync APIs
#   make lint-openapi API=v2_sync_stages  # Check a single API
#   make lint-openapi JSON=1              # JSON output
#   make lint-openapi FIX=1               # Generate missing doc templates
#   make lint-openapi-help                # Show detailed help
#   make check-openapi                    # Backward-compatible alias

OPENAPI_LINT_SCRIPT := lint/openapi/check_api_consistency.py
SCOPE ?= all

.PHONY: lint-openapi lint-openapi-help check-openapi check-openapi-help
lint-openapi check-openapi: ## Lint API code/YAML/docs consistency (SCOPE=all|v2_open|v2_inner|v2_sync, API=<operationId>, JSON=1, FIX=1)
	@python3 $(OPENAPI_LINT_SCRIPT) \
		$(if $(API),--api $(API),--scope $(SCOPE)) \
		$(if $(JSON),--json) \
		$(if $(FIX),--fix)

lint-openapi-help check-openapi-help: ## Show detailed help for OpenAPI consistency lint
	@python3 $(OPENAPI_LINT_SCRIPT) --help

# ====== others ======

# make messages of python file and django template file to django.po
# python manage.py makemessages -d django -l zh-cn -e html,part -e py
i18n_tpl:
	cd apigateway && python manage.py makemessages -d django -l en -e py

# compile django.po and djangojs.po to django.mo and djangojs.mo
i18n_mo:
	cd apigateway && python manage.py compilemessages

.PHONY: collectstatic
collectstatic:
	cd apigateway && env DJANGO_SETTINGS_MODULE=apigateway.conf.default python manage.py collectstatic

.PHONY: clean
clean:
	find apigateway -name '.mypy_cache' -exec rm -rf {} \; || true
	find apigateway -name '__pycache__' -exec rm -rf {} \; || true
	find apigateway -name '.pytest_cache' -exec rm -rf {} \; || true
	find apigateway -name '*.pyc' -delete || true
	find apigateway -name '*_unittest.sqlite3' -delete || true
	find apigateway -name 'dashboard-*.log' -delete || true
