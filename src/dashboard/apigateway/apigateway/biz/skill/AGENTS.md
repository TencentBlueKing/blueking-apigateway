# Skill Generation and Injection

Paths below start at `apigateway/apigateway/`. Shared terms (declaration, resource
definition) live in the DDD glossary. Callers outside `biz/` use
only the names exported from `biz/skill/__init__.py`.

Flow: `declaration.parse_declaration` → `validator.validate_declaration` →
`renderer.render_skill_body` → `writer.save_skill_version`. `syncer` runs that
flow for built-in declarations in `data/skill/declarations/`, and loads
directory-type built-in Skills from `data/skill/bundles/` through `bundle`. The
`sync_platform_skill_declarations` and `sync_platform_skill_bundles` commands
(`apps/skill/management/commands/`) wrap one source each and both run from
`bin/post_migrate`. Injection has two steps: `check_platform_*` reads the database
and repository files and returns each Skill's expected status plus the content to
write; `save_platform_skills` writes those results. `--dry-run` belongs to the
commands, which stop after the check step; `syncer` takes no dry-run flag.
Gateway Skill upload (`uploader`) runs the same
flow on the `declaration.yaml` of an uploaded package; downloads and file
previews rebuild the package from the stored version (`package`).
`uploader.check_declaration_yaml` is the YAML and field step of that flow on its
own; the v2 open API `POST /api/v2/open/skills/declaration/check/` exposes it as
the light check, with no gateway, resource or version checks and no database reads.
The v2 open APIs `GET /api/v2/open/skills/` and
`GET /api/v2/open/skills/{skill_id}/download/` serve bk-cli with app
authentication only. They use the same market visibility and ZIP as the Web
marketplace, scoped by the calling app's tenant. The download filters by tenant
in the query (`get_app_market_skill`), like the other v2 open APIs: another
tenant's gateway Skill is `NOT_FOUND`, while the Web market's `get_market_skill`
returns `NO_PERMISSION` for it.

| Module | Owns |
| --- | --- |
| `declaration.py` | pydantic models of the declaration YAML (`SkillBasicInfo` is shared with `skill.yaml`); field rules and error messages |
| `refs.py` | reference syntax: a whole-string `${{ inputs.<name> }}` or `${{ steps.<id>.outputs.<path> }}`; any other value is fixed |
| `schema_converter.py` | OpenAPI schema converted to parameters and response fields |
| `resource_loader.py` | `SkillResource`, `ResourceProvider`, availability rules, and loading the current release |
| `validator.py` | cross-checks between the orchestration and resource definitions |
| `renderer.py` | template context and the per-step OpenAPI snippet |
| `frontmatter.py` | SKILL.md frontmatter rendering for download packages |
| `bundle.py` | directory-type built-in Skill: `skill.yaml` basic info, collected files, file checks |
| `writer.py` | one transactional publish: metadata, tags, config, version, relations; version rules for both Skill types |
| `syncer.py` | built-in injection: `check_platform_declarations` / `check_platform_bundles` (no writes), then `save_platform_skills`; one status per Skill |
| `package.py` | download package: SKILL.md (frontmatter, H1 replaced by the display name, body), the other artifact files as stored, filled `references/`; optionally a `declaration.yaml` regenerated from the database |
| `archive.py` | in-memory zip reading: path, symlink, layout, declaration size and UTF-8 checks; lists ignored files |
| `uploader.py` | gateway Skill precheck and publish: package checks, ignored-file warning, caller-supplied overrides of top-level fields, gateway-only `uses`; `check_declaration_yaml` for the light check |
| `manager.py` | basic info, current version, archive/restore and delete of an existing Skill |
| `skill.py` | `SkillHandler`: one complete query per use case (market list/count/tags/get/versions, app market get, gateway list/get, public get) sharing only private `Q`/lookup fragments; versions, detail context, download URLs, download count |

## Where to change what

- SKILL.md body wording or section order: `data/skill/templates/SKILL.md.j2`.
  The template uses `trim_blocks`/`lstrip_blocks`; keep the whitespace notes at
  its top. Context fields come from `renderer._SkillBodyContext`.
- `references/*.md`: `data/skill/references/`. The body links to these files;
  wording changes belong in the file itself. Each rule has one full definition:
  the `x-*` value syntax and step semantics (conditions, polling, per-item calls)
  in the template; sending a call, authentication, reading responses
  and error codes in `how-to-call-apis.md`; applying for permissions in
  `permissions.md`. Every package, including Skill Creator, ships the same
  references, so they must not depend on the `x-*` syntax.
- New declaration field or rule: `declaration.py`; reference checks against
  resources go in `validator._RefChecker`. Field rules reach the light check and
  upload together; a rule that needs resources belongs in the validator and is
  checked only on upload.
- Skill Creator guidance and declaration template:
  `data/skill/bundles/bk-apigateway-skill-creator/`. It ships no scripts: the
  agent reads resource definitions through bk-cli, the Context MCP or a resource
  version export, self-checks against them, calls the light check through bk-cli
  or the Context MCP tool `check_skill_declaration`, and packages only `declaration.yaml`;
  upload precheck is authoritative. Its download package gets the filled
  `references/` like every Skill; do not copy them into the bundle. `SKILL.md` is
  not placeholder-filled, so its Context MCP client config tells the agent to build
  the URL from the gateway URL template in `references/how-to-call-apis.md`.
  Bump the bundle `version` when a guidance change should reach installed creators as a new version;
  otherwise the next deploy overwrites the current version.

## Docstrings

Every function and method in this package has a docstring that accurately
describes its behavior, relevant input/output contracts, validation rules and
side effects. Trivial properties and lookups can use one line; `__init__`
needs none.

Choose examples according to complexity and what the reader needs to understand;
a `例如：` block is not required for every conversion, predicate, validator or
workflow. Use examples where they clarify:

- Complex declaration or reference syntax, such as nested types and array paths.
- Input/output boundaries or non-obvious validation rules: show representative
  `输入 -> 输出` cases, or accepted and rejected values, as needed.
- Business side effects or lifecycle decisions, such as transactional writes,
  version overwrite/skip rules and when a workflow runs.

Simple lookups, field conversions and routine flows need no example when the
description is sufficient. Keep existing useful comments and examples; this
rule does not call for removing them.

pytest runs with `-p no:doctest`, so examples are not executed; keep any examples
accurate and update them together with the code.

## Constraints

- A directory-type built-in Skill has no orchestration and no relations; its
  detail `apis` is `[]`. `skill.yaml` is `declaration.SkillBasicInfo`: basic
  info, `version` and `changelog` with the declaration rules, nothing else; a
  sub-directory without it is not a bundle. Every other file in the directory is
  stored as is and must be UTF-8 text; do not put `references/` in a bundle, the
  download adds it. `SKILL.md` has no frontmatter and starts with an H1. These
  are repository files: the loader checks only these rules, and an unexpected
  error skips that Skill through the syncer's per-Skill exception handling. When
  a file changes without a version bump, injection overwrites the current version
  like a declaration.
- Built-in injection must not break deployment: one bad declaration only affects
  its own result, and the command exits 0. Missing resources skip the declaration
  until the next deploy; do not partially write it. A resource is unavailable
  when its gateway or Stage is inactive, the Stage has no release, the released
  version does not contain that standard resource, the resource is disabled in
  that Stage, or its versioned OpenAPI schema, after merging the declaration
  supplement, does not define both request parameters and a response (JSON
  response fields or a file response). `none_schema` (the "无请求参数" flag)
  counts as defined request parameters; an imported `responses`
  without fields, or with only `*/*`, does not count as a response definition.
  Log the skip so the gateway owner can fix the source schema.
- The released version is authoritative for parameters and responses. The
  declaration's `orchestration.resources` (keyed by a step's `uses`, written as
  OpenAPI `parameters`/`requestBody`/`responses`) may only fill what the
  gateway does not define; `resource_loader.merge_supplement` merges it into the
  raw schema before conversion, so every later rule applies unchanged. Parts
  the gateway already defines are ignored with a warning; a request body with
  no content or a JSON object body without properties, like a response without
  fields or a non-JSON response without any `schema`, is not a definition. A
  replaced request body keeps the gateway's `requestBody.required` when it is
  set. `declaration.SkillResourceSupplement` checks the structure conversion
  reads (`content`, media objects, schema `type`/`required`/`description`/
  `properties`/`items`; no boolean schemas) so a bad supplement is a field
  error in the light check and upload, never an exception. `none_schema` is only
  a flag (often "no schema written") and does not block supplemented parameters
  or a request body. Applied parts add a
  warning, and a supplemented response is labelled in the step snippet. A
  supplement cannot make an unreleased, non-standard or disabled resource
  available; `SkillResourceUnavailableError.supplementable` marks the reasons it
  can fix, and only those upload errors suggest it. Built-in declarations and gateway Skills both may use it; the
  edition gateway-name mapping rewrites `uses`, `tags` and `resources` keys.
  Never put credentials into supplemented parameters; the validator does not
  guess credentials from parameter names.
  Parameter locations and types come only from the merged definition; nothing is
  guessed from the HTTP method. The step snippet copies `ResourceParam.schema`
  minus its top-level `description` and `x-` keys, and the parameter's
  `style`/`explode`/`allowReserved` (`ResourceParam.serialization`; drops the
  invalid query `style: simple` that Swagger 2.0 import writes);
  `responses` copies `SkillResource.response_schema` (the published first 2xx
  `application/json` schema) unchanged; `SkillResource.responses` is the
  flattened field list used only to look up reference paths and their types.
  `ResourceParam.type` and `ResponseField.type` are only for type comparisons,
  never for rebuilding a schema.
  Types are `schema_converter.SchemaType`: `from_schema` reads a schema,
  `SchemaType.parse` is the only parser of the declared text, `str()` prints it
  (union names sorted, `null` last) and `==` is the only comparison, so union
  order does not matter. Inputs and outputs declare a required `type` in that
  text (`string`, `array<object>`, `integer|string`, `array<string>|null`);
  `example` and `default` must match it. Every typed parameter an input is bound
  to in `with` must accept the input's `type` (`validator._param_accepts`):
  equal types; `integer` into `number` anywhere; `integer`/`number` into
  `string` only for path, query and header (a JSON body keeps `123` and
  `"123"` distinct); `null` only into a nullable parameter; arrays, objects and
  booleans strictly. Its interface description comes from those
  parameters, so every input must be bound at least once.
  Request bodies and JSON responses are read only from `application/json`
  (`charset` and other parameters ignored); neither falls back to another
  content type. A first 2xx response with content but no `application/json` is
  a file response (`schema_converter.get_file_response`): the snippet copies its
  `content`, and its fields cannot be referenced. Only `*/*` is the imported
  default, not a file, and makes the resource unavailable. An output's `type`
  must equal the type derived from its source: an input's `type`, or the
  response field's type wrapped in one `array<…>` per `[]` in the path and one
  more when the source step is a per-item call (`failed_host_logs` is
  `array<object>` while one call's `data` is `object`). An element of an array
  field (`data.tags[0]`, `data.tags[]`) is a response field typed as the array's
  item type. A response field without a type is not compared. A parameter
  bound to `${{ steps.* }}` must accept its source type by the same rule;
  per-item compares one element. An input's `description` is an optional orchestration
  hint (drafting rules, value strategy) and must not restate the OpenAPI
  description. `outputs` must have at least one entry: a Skill always reports a
  result, taken from inputs or from response fields of steps that do not
  return files.
  Every required or path parameter must appear in `with`. A per-item call binds
  a non-array parameter to a step reference containing `[]`
  (`task_id: ${{ steps.list-tasks.outputs.data[].id }}`): one call per element of
  the array before the last `[]`, rendered with `x-each: true`. Which elements to
  call stays in the step `description`. All per-item parameters of one step must
  come from the same array. An array parameter bound to `[]` still receives the
  collected array. `refs.each_array` owns this rule for the validator and the
  renderer.
  `requestBody.required` comes from the definition and is independent of its
  properties: a required body is rendered even when no property is bound, and
  the caller sends `{}`. An `application/json` body whose schema type is set
  and is not `object` or `object|null` (such as an array), or a map with no
  `properties` and a non-`false` `additionalProperties` (such as a variable
  name to value map), becomes one body parameter named `$body` (`schema_converter.WHOLE_BODY_PARAM`) with
  `ResourceParam.whole_body` set; `with` binds the whole body to it and the
  snippet writes it as the `requestBody` schema. Only that flag marks the whole
  body: an object property named `$body` is an ordinary body parameter. A body
  without a type is still read as an object.
  The declaration is rejected when a referenced resource's request body is not
  `application/json` (`charset` is ignored; multipart and forms are rejected),
  when a `${{ steps.* }}` reference names a step that returns a file, when a resource has
  parameters of the same name in different locations (`with` binds by name), when
  its method is `ANY`, when a `{name}` in its path has no path parameter of that
  name in the definition, when a required or
  path parameter is missing from `with`, when a step maps a parameter missing
  from the definition, when a `${{ steps.* }}` reference names a response field
  missing from the definition, when the bound parameter does not accept an
  input's `type` or a step reference's source type, when a required or path parameter is mapped from an
  optional input without a default, when a step's per-item parameters come
  from different arrays, or when an output's `type` differs from its source. Resource-level problems go
  in `SkillResource.errors`; the validator reports them as errors and skips
  field checks for that resource.
  Warnings are only for non-blocking resource facts, such as a non-public
  resource or an applied or ignored declaration supplement.
- Versions are plain `major.minor.patch` (`apps/skill/constants.SKILL_VERSION_PATTERN`):
  no pre-release or build suffix, no leading zeros, so they compare strictly as
  integer triples.
- The same declaration version as the current version is
  overwritten in place: changelog, orchestration, SKILL.md body, relations,
  metadata, tags and config. The version row and its `created_time` stay, so
  the download package datetime does not change. A version that already exists
  but is not current is still skipped. A new version must be higher than the
  current one, otherwise it is rejected: a lower version made current would leave
  the higher one skipped as "already exists" on every later deploy.
  `writer.check_version` owns the overwrite/skip/reject rule; `syncer` calls it
  before rendering and `save_skill_version_content` calls it again under the metadata
  row lock. Platform injection passes `overwrite_existing=True`; other callers
  still reject a duplicate version.
- Gateway Skills use `writer.check_gateway_version` instead: any existing
  version (not only the current one) may be overwritten when the uploader
  confirms `overwrite`, and that version becomes current; a new version must
  be higher than the highest existing version. Writing to an archived Skill
  raises `SkillArchivedError`.
- `SkillConfig` is the orchestration draft reserved for page editing (save
  writes only the draft, publish copies it into a version). Until that entry
  exists nothing reads it: every injection or upload overwrites it with the
  published orchestration, and switching the current version leaves it alone.
- Injection skips and upload rejects. Built-in injection records a reason and
  leaves the declaration for the next deploy; a gateway upload returns every
  error to the uploader and writes nothing. Upload warnings do not block; the
  gateway rendering is always the stored body. An upload package and its
  uncompressed `declaration.yaml` are each at most
  `constants.SKILL_PACKAGE_MAX_SIZE`, the package has at most
  `constants.SKILL_PACKAGE_MAX_ENTRIES` entries, and it must contain `declaration.yaml`;
  other files, including `SKILL.md` and `references/`,
  pass the path checks but are never read or stored, and one warning lists
  them (the first few, then the total). A top-level `__MACOSX/` is ignored.
  `references/` always comes from `data/skill/references/`. The directory name must equal the package
  declaration's `name`. `publish_gateway_skill` replaces the top-level fields
  given in `overrides` and does not know which page fields those are; the Web
  upload view (`apis/web/skill/views._FORM_FIELDS`) passes `display_name`,
  `display_name_en`, `description`, `tags` and `version` from the form, so
  `name`, `changelog` and `orchestration` come only from the declaration.
- `changelog` is one `{date, content}` mapping describing the declaration
  `version`; history lives in git. `date` is `YYYY-MM-DD` or
  `YYYY-MM-DD HH:MM:SS` without a time zone or fractional seconds; unquoted
  YAML dates/timestamps are accepted and a `T` separator is stored as a space.
  `SkillVersion.changelog` stores `{version, date, content}` as JSON.
- A written version snapshots the resource definitions at injection time.
  Gateway releases do not re-render built-in Skills. The next injection
  overwrites the current version, including a refreshed snapshot of those
  definitions. Bump `version` only when the change should be published as a
  new version. Do not auto-generate versions on release: they would collide
  with versions bumped in the repository, and hand-written step text would
  not be reviewed.
- Update `SkillMetadata` with `save(update_fields=...)` so concurrent
  `download_count` increments are kept.
- Injection reads only the database and repository files; it never calls
  gateways or external systems.
- Built-in declarations may use either edition's gateway name; the
  `sync_platform_skill_declarations` command builds the name mapping for `settings.EDITION`
  and passes it as `gateway_names`; `syncer` maps `uses` and `tags` with it.
- Rendering is deterministic: no timestamps or environment URLs in the body.
- The stored artifact is the body only; `SKILL.md.j2` does not render frontmatter.
  A download package's frontmatter is built from the Agent Skills spec and
  contains, in order, only `name`, `description`, `display_name`,
  `display_name_en` (`""` when empty) and `metadata`. `metadata` contains only
  `type`, `version`, `author`, `datetime`, and `source`. `datetime` is
  `SkillVersion.created_time`. Basic info is read from `SkillMetadata` at
  download time, so editing it changes the frontmatter and the H1 without a new
  version. Do not write `SkillMetadata.code` or the `SkillMetadata.metadata`
  extension JSON into `SKILL.md`. Only the gateway Skill management download
  and file list (`with_declaration=True`, file name suffix
  `constants.SKILL_DECLARATION_PACKAGE_SUFFIX`) include `declaration.yaml`;
  market and public downloads do not. The declaration is not stored: it is
  regenerated from current basic info plus the version's `version`,
  `changelog` and `orchestration`, without YAML anchors or aliases, so the
  package can be uploaded again as is.
- Steps follow the GitHub Actions composite-action shape (`id`, `name`, `uses`,
  `description`, `with`) without `if`, at most `constants.SKILL_STEPS_MAX_COUNT`
  per declaration. Run conditions, polling and which
  elements a per-item call covers are natural language in `description`; do not
  add machine-checked condition, poll, loop or filter fields.
- Authentication methods are gateway-specific and must not be inferred from a
  fixed list of credential parameter names. The body tells the AI not to ask
  users for credentials; callers inject them using the target gateway's
  supported authentication method.
- `references/*.md` placeholders (`{{ name }}`) are filled by plain string
  replacement in `package.load_references`; do not render these files with Jinja.

## Tests

`tests/biz/skill/` holds one golden fixture, `fixtures/declarations/job-plan-run-and-log.yaml`,
plus `fixtures/resources.json` and `fixtures/expected/job-plan-run-and-log.md`. That
declaration covers a run condition and polling described in text, a per-item `[]`
binding, fixed values and write calls; rule tests
mutate this one declaration. `fixtures/resources.json` is not a copy of the live
OpenAPI document. A fixture
parameter normally gives `type`; it gives `schema` instead when the golden must
show a nested published schema (`global_var_list` of `execute_job_plan`).

`fixtures/shipped_resources.json` is the resource contract for every file in
`data/skill/declarations/`: it uses the same compact `params`/`response`/`request_body`
format as `resources.json` for the live published fields those declarations bind
and reference, and keeps explicit `"schema": {}` or `{"none_schema": true}` where
the gateway still lacks a schema. It lists exactly the resources the
shipped declarations use. `test_shipped_declarations.py` publishes them, then
validates and renders each shipped declaration: `errors` must be empty, every
`orchestration.resources` entry must either fill a definition the te fixture
lacks or be listed in `EE_ONLY_SUPPLEMENTS` (kept for ee gateways that lack the
schema, ignored under te), and no other warnings are allowed. When a
gateway publishes a missing definition, refresh its entry and drop the
supplement. `test_sync_platform_skill_declarations.py` syncs the default directory
against these resources under both te and ee gateway names. After an
intentional template change, regenerate `expected/` from the renderer and review
the diff; the rendered snippet must stay valid OpenAPI 3.1. Command output is
covered by `test_sync_platform_skill_declarations.py` and
`test_sync_platform_skill_bundles.py` in `tests/apps/skill/management/commands/`.
