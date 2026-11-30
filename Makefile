# BlueKing API Gateway - BDD Test Suite
#
# Usage:
#   1. Either pass runtime credentials on the make command line:
#      make test-bdd URL=https://example.com USER=admin PASSWORD='secret'
#      Or pre-create test-bdd/runtime/.test-env.json:
#      {"url": "https://example.com", "user": "admin", "password": "secret"}
#      Or with cookie: {"url": "https://example.com", "cookie": "bk_token=abc"}
#
#   2. Run:
#      make test-bdd

.PHONY: test-bdd test-bdd-init test-bdd-install

# Install runtime dependencies, skip if already ready
test-bdd-init:
	@cd test-bdd && \
	if [ -d node_modules ] && \
	   node -e "const p=require('@playwright/test').chromium.executablePath();require('fs').accessSync(p)" 2>/dev/null; then \
		echo "BDD runtime environment is ready, skipping init."; \
	else \
		echo "Setting up BDD runtime environment..."; \
		npm install --silent && \
		npx playwright install chromium --with-deps && \
		echo "BDD runtime environment setup complete."; \
	fi

# Run BDD tests — sync CLI/env credentials into test-bdd/runtime/.test-env.json first
test-bdd: private export TEST_BDD_MAKE_URL := $(if $(filter command line,$(origin URL)),$(value URL))
test-bdd: private export TEST_BDD_MAKE_USER := $(if $(filter command line,$(origin USER)),$(value USER))
test-bdd: private export TEST_BDD_MAKE_PASSWORD := $(if $(filter command line,$(origin PASSWORD)),$(value PASSWORD))
test-bdd: private export TEST_BDD_MAKE_COOKIE := $(if $(filter command line,$(origin COOKIE)),$(value COOKIE))
test-bdd: test-bdd-init
	@cd test-bdd/runtime && \
		node prepare-env.js && \
		npx playwright test --config=playwright.config.js
	@echo ""
	@echo "Reports: test-bdd/runtime/reports/"

# Alias for backward compatibility
test-bdd-install: test-bdd-init
