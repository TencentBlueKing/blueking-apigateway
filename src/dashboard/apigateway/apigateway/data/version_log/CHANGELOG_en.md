<!-- 2026-12-25 -->
# V1.26.0 Release Log

### Features

- Support OAuth2 application authentication with delegated user tokens and app-only tokens while retaining existing authentication methods
- AI Gateway: support multiple instances, load balancing, primary/standby failover, and connectivity tests for model services
- Skill Market: combine APIs across gateways and search, browse, preview, download, and install Skills
- Skill Management: create Skills with Skill Creator, upload and validate files, manage versions, view files from previous versions, and archive Skills
- Plugins: add the User Rate Limit plugin to set default and user-specific rate limits per resource
- Resource Management: mark resources as deprecated and add deprecation notes that appear in the API documentation after publication
- Gateway Management: support Chinese and English display names and improve gateway search and display
- Online Debugging: authenticate with the current login session, a custom ticket, an access token, or a personal token

### Enhancements

- Resource Management: support path conflict detection
- Resource List: filter resources by authentication method
- Resource Import: inherit shared path-level parameters when importing OpenAPI files and improve conflict messages
- Resource Editing: support `default` as a response status code and improve editing for complex schemas
- Plugin Management: update plugin icons and improve the layout
- Resource Management: check for linked MCP tools and show the impact before deleting a resource
- MCP Server: support keyword searches in the public server list and Context
- MCP Client: support retrieving the latest server description
- Personal Workbench: show a red dot and the total number of pending tasks
- MCP Permission Management and Permission Approval: show pending approval counts in the menus
- Access Logs: add fields for the authentication flow, request size, and response size
- Statistical Reports: support searching for applications
- Improve masking of sensitive information in access logs, MCP pipeline logs, and online debugging history
- Programmable Gateway: reduce duplicate queries to speed up the release page
- Stage Overview: improve data loading and deployment status polling
- Reduce the frontend bundle size and improve initial page loading and on-demand component loading

### Bug Fixes

- Fix: online debugging drafts and responses are not isolated by gateway, stage, and resource
- Fix: MCP pipeline log tables, charts, and exports use inconsistent filters
- Fix: stale results overwrite newer data and polling requests overlap on the MCP metrics dashboard
- Fix: users cannot retry disabling a stage after a failed attempt
- Fix: edits to an AI model service can be submitted to a different service than the one shown in the form
- Fix: switching resources in the API documentation triggers duplicate requests and allows old content to overwrite new content
- Fix: incomplete file validation and unclear error messages when importing resources and documentation

### Other

- ESB: remove the component management pages and management APIs. Existing ESB services, component documentation, SDKs, and background synchronization and publishing remain available
- Gateway SDK: add a single setting to show or hide SDK entry points, which are hidden by default
- Dashboard: support shared Redis caching and deployment with Redis Sentinel or Redis Cluster
- Monitoring: limit each gateway or MCP metrics query to a maximum time range of 180 days

---

<!-- 2026-10-30 -->
# V1.25.0 Release Log

### Features

- Integrate with BlueKing IAM V4
- Deployment: add KMS support to the underlying deployment
- Resource Management: support duplicate route detection

### Enhancements

- Resource Editing: improve the request parameter editor
- Resource Import: distinguish APIs with unchanged configurations when importing configuration files
- Documentation Center: support applying for API permissions directly, with a searchable dropdown of my applications
- Documentation Center: improve page styling
- MCP Market: improve the homepage and add an icon indicating whether personal tokens are enabled
- BK-CLI: improve presentation
- MCP Server: add instructions for OAuth2 public clients and personal tokens to the usage guide
- Personal Workbench: support canceling/deleting pending applications and viewing approved/rejected applications in My Applications

### Bug Fixes

- Fix: the "This resource has no request parameters" option is selected by default when request parameters are not configured
- Fix: detailed Git failure reasons are not displayed when creating a programmable gateway
- Fix: the Generate Version button remains disabled after a successful batch resource update
- Fix: tenant and permission isolation issues in MCP Server APIs
- Fix: permission error messages on the log sharing page, and make it a standalone page
- Fix: high CPU usage caused by Prometheus metrics collection in APISIX

### Other

- Resource Details: align columns in the plugin configuration table
- bk-esb: prepare for retirement; bk-esb will be removed in the next major release
- Upgrade the Django dependency
- Use the `is_official` field consistently to identify official gateways
- Align homepage content in the top navigation
- Standardize icons and styling across the site

---

<!-- 2026-08-21 -->
# V1.24.0 Release Log

### Features

- Support AI Gateway
- Support personal token

### Enhancements

- ITSM application form optimization
- ITSM application form adds application reason
- ITSM permission approval / MCP approval: backfill approver
- MCP Market: add [Official] category tag
- MCP Market: permission application page optimization
- MCP Permission: sync MCP Server tool permissions on publish
- MCP Server: performance improvement
- MCP Server: remind users to configure tool aliases when name + tool name exceeds 64 characters
- MCP Server: optimize OAuth2 public client and personal token risk warnings

### Bug Fixes

- Fix: permission application/approval APIs for PaaS Developer Center, cross-tenant applicant/approver display issue
- Fix: incorrect URL after logout and re-login in sub-path environment
- Fix: resources with authentication configured marked as not configured in resource list
- Fix: resource comparison diff UI display issue
- Fix: documentation center share URL does not auto-select filters
- Fix: online debugging API documentation showing one-click group chat
- Fix: dashboard ingress/egress cannot display properly
- Fix: gateway basic information page alignment
- Fix: resource list page size 50/100, pagination not visible when scrolled to bottom

### Other

- Upgrade to support APISIX 3.18

---

<!-- 2026-07-06 -->
# V1.23.0 Release Log

### Features

- Plugin: uri-blocker to block crawlers/security scanners
- Plugin: bk-query-string-rewrite
- Navigation: add BK-CLI / BlueKing micro-gateway / Developer Center
- MCP Server: permission support export
- Access data: support export

### Enhancements

- Version comparison: support ignoring only document update time differences
- API Gateway Homepage: scroll loading / idle application tag display
- Programmable Gateway: authorization repository detection
- ITSM Permission Application Form: optimize title display
- MCP Server related changes add audit
- MCP Market: shorten permission application entry
- Application Permission: add batch deletion
- Application Permission List: display operator
- Operation Audit: add clear audit description for gateway disable/enable
- Operation Audit: display operation before and after data
- Documentation List Page: loading slowly

### Bug Fixes

- Fix: resource list - search condition invalid / keyword case problem / tag + keyword search failure
- Fix: gateway list - super long gateway name display problem
- Fix: resource configuration display trigger system error not displayed
- Fix: resource version list - display quantity template not rendered
- Fix: alarm detail cannot be displayed
- Fix: multi-tenant environment - notification center announcement interface error
- Fix: multi-tenant environment - single tenant user cannot see full tenant mcp server
- Fix: MCP-query string type is list conversion error
- Fix: MCP-body large integer precision issue
- Fix: MCP-large response body causes OOM
- Fix: MCP single MCP exception causes full MCP synchronization failure
- Fix: MCP list page - application state risk causes name not visible
- Fix: MCP Market - search does not reset conditions

### Other

- Upgrade to support apisix 3.16
- Upgrade Python to 3.14
- Upgrade Django to 5.2

---

<!-- 2026-07-03 -->
# V1.22.2 Release Log

### Bug Fixes

- Fix: programming gateway synchronization verification failure
- Fix: mcp-proxy openapi schema problem causing synchronization failure
- Fix: home page display personal center

---

<!-- 2026-06-25 -->
# V1.22.1 Release Log

### Bug Fixes

- Fix: personal workbench todo table loading hidden when search conditions exist
- Fix: optimize MCP Server display and search on personal workbench, support previous selection data display
- Fix: fix alarm detail data not displayed issue
- Fix: fix resource version internationalization issue
- Fix: fix resource configuration table tag column filter error
- Fix: mcp-proxy support querystring array parameter conversion error
- Fix: mcp-proxy request body large integer precision issue

### Other

- Validate web MCPServer belongs to gateway
- Validate resource ID when applying for permission to belong to released resources

---

<!-- 2026-05-15 -->
# V1.22.0 Release Log

### Features

- Gateway data plane split, support unified control plane management of multiple data planes
- Add bk-cli
- MCP Server: add observability page (logs and dashboards)
- MCP Server authentication adds bkoauth2 support
- Email push: gateways with no access in the past year are offline
- Resource version: support delete/batch delete
- Online debugging: support debugging multiple interfaces at the same time
- Plugin: support traffic coloring
- Alarm policy supports keyword filtering

### Enhancements

- Permission approval: refresh list after approval operation
- Import resource document file limit increased to 10M and added reminder
- Documentation center: support hiding go sdk
- Version comparison: performance optimization for large-scale resource comparison
- Plugin: frequency control configuration supports cloning
- Optimization: programming gateway deployment adds version verification to avoid user non-standard process error operation
- MCP Server supports batch copy configuration

### Bug Fixes

- Fix: resource editing - verify and view address rendering error
- Fix: [frontend] icon file not cached causing new icons to not display properly
- Fix: [frontend] alarm record details cannot be displayed properly
- Fix: version resource comparison, slide disappeared and cannot be operated again
- Fix: [backend] mcp-proxy restart

### Other

- Security ticket processing, upgrade some dependency libraries
- Refactor: remove frontend plugin dynamic form interface and all components
- Upgrade: all go modules upgraded to go1.25
- Add frontend automated testing

---

<!-- 2026-03-10 -->
# V1.21.0 Release Log

### Features

- MCP Server supports OAuth2 authorization
- Backend service supports health check (active/passive)
- Resource parameter configuration supports JSON generation
- Navigation bar: add BlueKing micro-gateway bk-apisix entry
- Plugin configuration: add documentation for all plugins
- Plugins: support categorization
- Gateway list: display gateway operational status
- Gateway: support marking as deprecated

### Enhancements

- Plugin configuration: all plugins use native forms
- Gateway resources: path supports exclamation mark configuration
- Left navigation menu optimization
- Resource comparison: support Chinese/English document update time comparison
- Online debugging: support call history backfill retry
- Pipeline logs: add upstream 502 log recording
- Plugin: bk-access-token-source supports fallback
- MCP Server: tool configuration supports rename
- MCP Server: configuration guide distinguishes different clients with one-click installation entry
- MCP Server: MCP market adds categorization/search/sorting
- MCP Server: permission approval entry optimization and PaaS application adds approval URL

### Bug Fixes

- Online debugging: request query parameter invalidation issue
- Run data - dashboard: ingress/egress is empty
- Run data - statistical report: inaccurate statistics / slow queries
- Component API documentation: mouse cannot scroll down
- Left menu: switching gateway resource version page not refreshed
- Basic information: enable/disable gateway left dropdown menu status not updated
- Run data: unified style for all time selection components
- Pipeline logs: add loading effect when clicking download
- Documentation center: add tooltip for long interface names
- Programmable gateway: release history page display optimization
- New environment: form validation error not reset when re-entering
- Resource management: resource request/response parameter validation optimization
- Release records: jump to resource version not positioning to target version
- Create gateway: add duplicate name check
- Resource management: frontend/backend routes support exclamation mark configuration
- Gateway deletion did not fully clean associated data
- Gateway list: disabled gateway operation changed to delete gateway

---

<!-- 2025-12-02 -->
# V1.20.0 Release Log

### Features

- MCP Proxy calls pass two headers: X-Bkapi-Mcp-Server-Id and X-Bkapi-Mcp-Server-Name
- MCP Server supports configuring Chinese name, prompt, and custom documentation

### Enhancements

- Delete gateway button interaction
- Gateway enable/disable status detection

### Bug Fixes

- Fix dashboard ingress/egress empty issue

### Other

- Refactor release module, remove CRD to support more resource types

---

<!-- 2025-11-20 -->
# V1.19.1 Release Log

### Features

- Support multiple load balancing algorithms
- Support AI one-click translation of documents
- Add plugin: proxy-cache
- Add plugin: user access control bk-user-restriction
- Add plugin: request body size limit bk-request-body-limit
- Run data: support backend service dimension filtering
- Run data: dashboard supports selecting precision
- Run data: pipeline log shows request traceparent and backend_name
- Toolbox: add URL parsing and Base64 parsing

### Enhancements

- Support multi-environment csrftoken isolation
- API documentation: support filtering out plugin gateways
- Run data: split 90th chart into 3 charts
- Resource list: safety risk prompt for resources not authenticated
- Basic information: strengthen use of X-Bkapi-JWT
- List optimization: clearly show disabled gateways/programmable gateways
- Developer no gateway homepage optimization

### Bug Fixes

- Fix a batch of frontend experience and interaction issues
- Gateway list: pipeline log operation button click error
- Run data - dashboard: display exception in scenarios with many data points
- Run data - pipeline log: all duration is 0
- Backend service: click to jump resource list filter fails
- Login status: login_success load fails
- API documentation: public parameter description incorrect
- Permission management: active authorization selects all using search results
- Resource comparison: deleted resources in diff missing delete line
- Code block: use consistent light style style everywhere
- Online debugging: non-public interface cannot view documentation

### Other

- Frontend migrated all tables to new version components
- Base image switched to tencentos4-minimal
- Monitoring interface call switched to bk-monitor
- Multi-tenant: single tenant app application for full tenant gateway cannot correctly display approver

---

<!-- 2025-09-11 -->
# V1.18.0 Release Log

### Features

- Upgrade data plane apisix version to 3.13.0
- Optimize underlying model mapping relationships

---

<!-- 2025-09-05 -->
# V1.17.13 Release Log

### Bug Fixes

- Fix: Programmable gateway creation issues
- Fix: Dashboard cannot be displayed correctly
- Fix: Component API documentation issues
- Fix: MCP Server applicant display issues

---

<!-- 2025-09-01 -->
# V1.17.12 Release Log

### Bug Fixes

- Fix: Frontend experience issues

---

<!-- 2025-08-08 -->
# V1.17.10 Release Log

### Bug Fixes

- Fix: Frontend experience issues
- Fix: MCP Server related issues

---

<!-- 2025-07-06 -->
# V1.17.0 Release Log

### Features

- Support multi-tenant

### Bug Fixes

- Fix: Backend service resource query error
- Fix: Incorrect tooltips content in one-click group
- Fix: Incorrect number of resource changes displayed when generating versions

---

<!-- 2025-07-04 -->
# V1.16.1 Release Log

### Features

- Add resource version configuration export

### Enhancements

- Optimize MCP market display
- MCP market filtering supports labels filtering
- Optimize resource parameter configuration and comparison
- Add MCP Server related open api
- MCP Proxy supports application-side interface
- Optimize MCP tool documentation display
- Fix a batch of style issues

---

<!-- 2025-05-29 -->
# V1.16.0 Release Log

### Features

- Support programmable gateway
- Support MCP Server
- Support AI assistant for logs and online debugging
- Added: Statistical Report
- Added: Platform Tool

### Enhancements

- Basic Information: Support configuring document contact
- Monitoring Alarm: Alarm policy supports configuration effective environment
- Online Debugging: Optimize header filling interaction
- Online Debugging: Debug history displays more details
- Environment Overview supports statistical data display
- Approval history merged into permission approval page
- Plugin list displayed in order of priority
- Basic Information: Management staff has a secondary confirmation when deleting themselves

---

<!-- 2025-05-08 -->
# V1.15.8 Release Log

### Bug Fixes

- Fix: tls support check_hostname not taking effect

---

<!-- 2025-05-06 -->
# V1.15.7 Release Log

### Bug Fixes

- Fix: tls support check_hostname

---

<!-- 2025-04-23 -->
# V1.15.6 Release Log

### Bug Fixes

- Fix: esb unable to use tls to connect MySQL

---

<!-- 2025-04-18 -->
# V1.15.5 Release Log

### Features

- Support using tls to connect MySQL and Redis

---

<!-- 2025-04-08 -->
# V1.15.4 Release Log

### Bug Fixes

- Fix: Backend service resource query error
- Fix: Incorrect tooltips content in one-click group pull
- Fix: Incorrect number of resource changes displayed when generating versions
- Backport: Fix issues reported after 1.15上线
- Fix: celery stuck in some environments

### Features

- v2 sync api: list permissions

---

<!-- 2025-02-17 -->
# V1.15.3 Release Log

### Bug Fixes

- Fix: Some frontend issues

---

<!-- 2025-02-12 -->
# V1.15.2 Release Log

### Bug Fixes

- Fix: Unable to use the same key for filtering in transaction logs
- Fix: Comparison failure when creating resource versions
- Fix: Outdated resource versions could still be published
- Fix: Display issues in component API documentation
- Fix: API documentation links directly to the API
- Fix: Icon and logo display errors in the version release process
- Fix: Page height error when release notifications appear
- Fix: Bulk modification of resource documents in resource import table
- Fix: Add Golang option when viewing SDK
- Fix: Height of resource configuration drawer
- Fix: Issue with repeated clicking of the online debug button
- Fix: Unable to view entire value when environment management variable is too long
- Fix: Unit error in statistical charts
- Fix: Naming conflict caused by using both underscores and camel case in resource names, added pre-validation
- Fix: Added DASHBOARD_CSRF_TRUSTED_ORIGINS
- Fix: Incomplete display of the list when plugins exceed 10 items

---

<!-- 2024-11-29 -->
# V1.15.1 Release Log

### Bug Fixes

- Fix: Compatibility with MySQL 5.7

---

<!-- 2024-11-15 -->
# V1.15.0 Release Log

### Features

- Data Operation - Statistical Report: Complete page redesign.
- Permission Management - Application Permissions: Full page redesign, merging two permission dimensions into a single list page/export.
- Gateway/Component API Documentation and Gateway/Component SDK: Merged into a single page, API Documentation, with all functions needing testing.
- Optimized Log Query Page: Search history/icon selection to narrow scope.
- Optimized Online Debugging Page.
- Resource Version: Support for generating Java SDK.
- Resource Configuration: Support for enabling WebSocket.
- Added 4 new plugins to Resource Dimension: Mock, Circuit Breaker, Request Validation, and Fault Injection, with functionality needing testing.
- Upgraded the underlying Django framework and all dependency libraries to the latest version.

---

<!-- 2024-10-30 -->
# V1.14.5 Release Log

### Bug Fixes

- Fixed issues on the resource configuration page
  - Incorrect page number after search
  - Resource configuration table height issue
- Fixed issues in pipeline logs
  - Added search history for log queries
  - Syntax error in log queries
  - Data export issue resulting in empty logs
- Fixed issue with header reset when switching in online debugging
- Fixed the issue with resource documentation upload failure
- Fixed backend configuration issues for environment validation during publishing
- Updated bkui to fix XSS vulnerabilities
- Fixed online debugging: refined response status code color differentiation
- Fixed gateway basic information: tooltips for maintenance personnel text
- Optimized resource version comparison display

---

<!-- 2024-10-09 -->
# V1.14.4 Release Log

### Bug Fixes

- Fixed incorrect validation in online debugging

---

<!-- 2024-10-08 -->
# V1.14.3 Release Log

### Bug Fixes

- Fixed the issue where the description disappears when editing a plugin
- Error notification for failed ZIP uploads during document import
- XSS vulnerability fix

---

<!-- 2024-09-26 -->
# V1.14.2 Release Log

### Bug Fixes

- Fixed incorrect official documentation link for resource import
- Added support for delete operation in OpenAPI resource synchronization

---

<!-- 2024-09-25 -->
# V1.14.1 Release Log

### Bug Fixes

- Environment Overview: Resource plugin list merge takes too long
- Fixed issue where a prompt dialog still appears after leaving a page with an edited form

### Features

- Prohibit selecting and publishing schema v1 resource versions
- Standardize documentation center redirect links

---

<!-- 2024-09-13 -->
# V1.14.0 Release Log

### Bug Fixes

- Plugin: Header Rewrite - Validate duplicate headers
- Incorrect frontend request address after enabling the notification center
- Issue with maintenance personnel information not displaying
- After successful publishing, update the associated version number for the current environment to avoid functionality issues on the publish failure page
- Issue with negative time display during the publishing process
- Merge issue for plugin display on the environment overview resource list page
- Disable bk-opentelemetry

### Features

- Optimize import and export configurations to support OpenAPI 3.0
- Optimize log query page
- Optimize online debugging page
- Generate recommended version number when creating a new resource version
- Update the associated version number only after successful version release
- Support configuring associated apps in gateway basic information
- Enable controlled submission of personnel edits in gateway basic information
- Add `bp-` as one of the official built-in gateway prefixes
- Plugin: Add `bk_username` field in `file-logger`
- Plugin: Support `$` for variable retrieval in the "header rewrite" plugin key-value pairs

---

<!-- 2024-08-06 -->
# V1.13.13 Release Log

### Bug Fixes

- Updated title brand name

---

<!-- 2024-08-01 -->
# V1.13.12 Release Log

### Bug Fixes

- Fixed issues with sync_gateway command
- Updated `bk-apigateway` resource version

---

<!-- 2024-08-01 -->
# V1.13.11 Release Log

### Bug Fixes

- Fixed issues with version log internationalization
- Updated gateway API documentation

---

<!-- 2024-07-12 -->
# V1.13.10 Release Log

### Bug Fixes

- Supplemented version logs

---

<!-- 2024-07-12 -->
# V1.13.9 Release Log

### Bug Fixes

- Standardized logout messages
- Supplemented version logs

---

<!-- 2024-06-29 -->
# V1.13.8 Release Log

### Bug Fixes

- Maintenance staff information not displaying correctly in basic information for certain environments

---

<!-- 2024-06-28 -->
# V1.13.7 Release Log

### Bug Fixes

- Maintenance staff information not displaying correctly in basic information for certain environments

---

<!-- 2024-06-21 -->
# V1.13.6 Release Log

### Bug Fixes

- Incorrect frontend request URL when the notification center is activated
- Maintenance staff information not displaying correctly in basic information

### Features

- Online debugging apps are no longer displayed on the permission list page
- Global configuration support for BK_SHARED_RES_URL

---

<!-- 2024-06-12 -->
# V1.13.5 Release Log

### Features

- Changes in backend services to trigger deployment updated to asynchronous

---

<!-- 2024-06-11 -->
# V1.13.4 Release Log

### Bug Fixes

- Fixed issue where maintenance personnel were not displayed in the popup when editing basic information
- Fixed issue with resource list page search not supporting fuzzy search
- Fixed incorrect link in renewal email
- Fixed issue where gateway maximum resource whitelist was ineffective
- Fixed issue in Python SDK where package name contained an extra `-`
- Fixed frontend issues

### Features

- Increased retry attempts for distributed lock release
- Import now supports multiple backends
- Updated plugin descriptions
- Switched public_key retrieval interface to core-api

---

<!-- 2024-05-30 -->
# V1.13.3 Release Log

### Bug Fixes

- Fixed frontend issues
- Fixed eslint issues

### Features

- Added detection for releases before version 1.13, prompting users to upgrade to the new version
- Added environment variables BK_APP_CODE and BK_REPO_URL to dashboard-fe

---

<!-- 2024-05-27 -->
# V1.13.2 Release Log

### Bug Fixes

- Fixed frontend issues

### Features

- Added is_from_logout parameter to logout

---

<!-- 2024-05-22 -->
# V1.13.1 Release Log

### Bug Fixes

- fix: stage plugins can't be edited
- fix: menu i18n issue

### Features

- Stage resource list is too large to display

---

<!-- 2024-05-20 -->
# V1.13.0 Release Log

### Bug Fixes

### Features

- Refactored backend code for protocol standardization
- Brand new product page

---

<!-- 2024-01-24 -->
# V1.12.16 Release Log

### Bug Fixes

- Fixed a problem where the esb component could not synchronize successfully (upgraded esb to 2.14.65)
- Hidden bk-header-rewrite plugin configuration

### Features

- Upgraded bk-esb to 2.14.64, including monitoring and bklog changes
- Added validation: gateway_name/stage_name/resource_name cannot end with `-` or `_`

---

<!-- 2023-12-28 -->
# V1.12.14 Release Log

### Bug Fixes

- Fixed checking for resource_perm_required before checking verified_app_required = True
- Open API sync stage does not trigger release, allows environment variables to be absent in the gateway

### Features

- Upgraded esb to 2.14.61
- When querying existing permissions of an application, display the status of permissions being applied for
- Check the permissions of an application accessing gateway resources, and send notifications to the application owner if they are about to expire
- In the alarm information, removed the querystring
- Statistics: Support pulling request volume data by gateway

---

<!-- 2023-11-08 -->
# V1.12.9 Release Log

### Bug Fixes

- Fixed: PluginConfigManager missing method bulk_delete
- Fixed: operator diff not taking effect
- Fixed: an issue where apisix DNS resolution failure could not be recovered

### Features

- API documentation added bk_token description
- apisix supports graceful shutdown
- Optimization of apisix rebuild radixtree
- Gateway supports configuration for developers

---

<!-- 2023-09-25 -->
# V1.12.1 Release Log

> Official outgoing version

### Bug Fixes

- fix: operator remove duplicated items bug
- fix: operator full sync bug
- fix: apisix online issues
- fix: front-end interaction issues
- fix: when requesting an exception on the backend interface, the results will not be cached
