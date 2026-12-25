/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
 * Licensed under the MIT License (the "License"); you may not use this file except
 * in compliance with the License. You may obtain a copy of the License at
 *
 *     http://opensource.org/licenses/MIT
 *
 * Unless required by applicable law or agreed to in writing, software distributed under
 * the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
 * either express or implied. See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * We undertake not to change the open source license (MIT license) applicable
 * to the current version of the project delivered to anyone in the future.
 */

import { describe, expect, it } from 'vitest';
import {
  type ISchemaFieldRow,
  SCHEMA_MIN_NAME_CONTENT_WIDTH,
  SCHEMA_NAME_BASE_INDENT,
  SCHEMA_NAME_INDENT_STEP,
  canonicalizeSnapshotValue,
  flattenSchemaFields,
  getSchemaFieldIndent,
  getSchemaNameColumnMinWidth,
  getSchemaOptions,
  getSchemaType,
  isRecord,
  normalizeSchema,
  resetSchemaFieldForType,
} from '../schema-fields';
import type { IOpenApiOperationSchema as IRequestOpenApiOperationSchema } from '../request-params/types';
import {
  jsonExampleToBody,
  openApiJsonToState,
} from '../request-params/import-utils';
import {
  createRequestBody,
  createRequestField,
  createRequestParameter,
  fieldRowToSchema,
  flattenRequestFields,
  openApiSchemaToState,
  requestParamsStateToEditorJson,
  requestParamsStateToSnapshot,
  requestParamsStateToValue,
  resetFieldForType,
  schemaToFieldRow,
} from '../request-params/utils';
import type { IOpenApiOperationSchema as IResponseOpenApiOperationSchema } from '../response-params/types';
import {
  createResponseField,
  createResponseState,
  flattenResponseFields,
  openApiSchemaToResponses,
  parseResponseJson,
  resetResponseFieldForType,
  responseFieldToSchema,
  responseJsonToField,
  responseStatesToSnapshot,
  responseStatesToValue,
  schemaToResponseField,
} from '../response-params/utils';

interface ITestRow extends ISchemaFieldRow<ITestRow> {
  id: string
}

describe('components/resource-protocol/schema-fields', () => {
  describe('共享工具函数', () => {
    it('isRecord 与 normalizeSchema 准确收窄普通对象并隔离引用', () => {
      expect(isRecord({})).toBe(true);
      expect(isRecord({ a: 1 })).toBe(true);
      expect(isRecord(null)).toBe(false);
      expect(isRecord([])).toBe(false);
      expect(isRecord('text')).toBe(false);
      expect(isRecord(42)).toBe(false);

      const original = {
        type: 'object',
        properties: { name: { type: 'string' } },
      };
      const normalized = normalizeSchema(original);
      expect(normalized).toEqual(original);
      expect(normalized).not.toBe(original);
      expect(normalized.properties).not.toBe(original.properties);

      expect(normalizeSchema(null)).toEqual({});
      expect(normalizeSchema(['a'])).toEqual({});
      expect(normalizeSchema(true)).toEqual({});
    });

    it('getSchemaType 正确解析基础类型、integer、null 联合类型及结构兜底', () => {
      expect(getSchemaType({ type: 'integer' })).toBe('integer');
      expect(getSchemaType({ type: 'number' })).toBe('number');
      expect(getSchemaType({ type: 'boolean' })).toBe('boolean');
      expect(getSchemaType({ type: 'object' })).toBe('object');
      expect(getSchemaType({ type: 'array' })).toBe('array');

      // 联合类型保留 Schema 原文
      expect(getSchemaType({ type: ['integer', 'null'] })).toBe('schema');
      expect(getSchemaType({ type: ['null', 'integer'] })).toBe('schema');
      expect(getSchemaType({ type: ['null', 'string'] })).toBe('schema');
      expect(getSchemaType({ type: ['null', 'array'] })).toBe('schema');
      expect(getSchemaType({ type: ['null'] })).toBe('schema');
      expect(getSchemaType({ type: 'null' })).toBe('schema');

      // 无显式 type 时保留 Schema 原文，避免添加约束
      expect(getSchemaType({ properties: { id: { type: 'string' } } })).toBe('schema');
      expect(getSchemaType({ items: { type: 'number' } })).toBe('schema');
      expect(getSchemaType({})).toBe('schema');
    });

    it('getSchemaOptions 剥离结构性字段并深拷贝其余配置', () => {
      const schema = {
        type: 'string' as const,
        description: '用户名',
        properties: {},
        items: { type: 'string' as const },
        required: ['id'],
        title: '姓名',
        format: 'email',
        enum: ['a@example.com'],
        nullable: true,
      };
      const options = getSchemaOptions(schema);

      expect(options).toEqual({
        title: '姓名',
        format: 'email',
        enum: ['a@example.com'],
        nullable: true,
      });
      expect(options.enum).not.toBe(schema.enum);
    });

    it('flattenSchemaFields 按深度优先顺序展开嵌套对象与数组元素并生成路径', () => {
      const idRow: ITestRow = {
        id: 'id',
        name: 'id',
        options: {},
        type: 'number',
      };
      const itemRow: ITestRow = {
        id: 'item',
        name: '',
        options: {},
        type: 'object',
        children: [idRow],
      };
      const usersRow: ITestRow = {
        id: 'users',
        name: 'users',
        options: {},
        type: 'array',
        children: [itemRow],
      };
      const root: ITestRow = {
        id: 'root',
        name: '',
        options: {},
        type: 'object',
        children: [usersRow],
      };

      const flat = flattenSchemaFields(root);
      expect(flat.map(item => ({
        id: item.row.id,
        depth: item.depth,
        isRoot: item.isRoot,
        isArrayItem: item.isArrayItem,
        parentId: item.parent?.id,
        path: item.path,
      }))).toEqual([
        {
          id: 'root',
          depth: 0,
          isRoot: true,
          isArrayItem: false,
          parentId: undefined,
          path: '#',
        },
        {
          id: 'users',
          depth: 1,
          isRoot: false,
          isArrayItem: false,
          parentId: 'root',
          path: '#/properties/users',
        },
        {
          id: 'item',
          depth: 2,
          isRoot: false,
          isArrayItem: true,
          parentId: 'users',
          path: '#/properties/users/items',
        },
        {
          id: 'id',
          depth: 3,
          isRoot: false,
          isArrayItem: false,
          parentId: 'item',
          path: '#/properties/users/items/properties/id',
        },
      ]);
    });

    it('getSchemaFieldIndent 与 getSchemaNameColumnMinWidth 随深度线性扩展且浅层保持基础列宽', () => {
      expect(getSchemaFieldIndent(-1)).toBe(SCHEMA_NAME_BASE_INDENT);
      expect(getSchemaFieldIndent(0)).toBe(SCHEMA_NAME_BASE_INDENT);
      expect(getSchemaFieldIndent(5)).toBe(SCHEMA_NAME_BASE_INDENT + 5 * SCHEMA_NAME_INDENT_STEP);

      // 浅层保留基础列宽，不无谓拉宽表格
      expect(getSchemaNameColumnMinWidth(0, 260)).toBe(260);
      expect(getSchemaNameColumnMinWidth(1, 260)).toBe(260);

      // 深层按最大深度动态扩宽，确保最深层扣除缩进、图标与右侧留白后仍保留最小可用内容宽度
      const depth5Width = getSchemaNameColumnMinWidth(5, 260);
      expect(depth5Width).toBe(getSchemaFieldIndent(5) + 32 + SCHEMA_MIN_NAME_CONTENT_WIDTH + 12);
      expect(getSchemaNameColumnMinWidth(6, 260) - depth5Width).toBe(SCHEMA_NAME_INDENT_STEP);
    });

    it('resetSchemaFieldForType 清理子节点、不兼容约束与原始 options.type 覆盖', () => {
      const originalOptions = {
        type: 'integer' as const,
        title: '数量',
        nullable: true,
        minimum: 1,
        maximum: 100,
        multipleOf: 2,
        default: 10,
        enum: [10, 20],
        examples: [10],
      };
      const row: ITestRow = {
        id: 'count',
        name: 'count',
        options: originalOptions,
        type: 'number',
      };

      resetSchemaFieldForType(row, 'string');
      expect(row.type).toBe('string');
      expect(row.children).toBeUndefined();
      expect(row.options).toEqual({
        title: '数量',
        nullable: true,
      });
      expect(row.options).not.toBe(originalOptions);
      expect(originalOptions.type).toBe('integer');

      // 同类型切换为 object / array 时保留合法子节点结构，跨类型时重置为空数组
      const objRow: ITestRow = {
        id: 'obj',
        name: 'obj',
        options: {
          minProperties: 1,
          format: 'email',
        },
        type: 'object',
        children: [row],
      };
      resetSchemaFieldForType(objRow, 'object');
      expect(objRow.children).toHaveLength(1);
      expect(objRow.options).toEqual({ minProperties: 1 });

      resetSchemaFieldForType(objRow, 'array');
      expect(objRow.children).toEqual([]);

      // array -> array 仅保留首个 item
      objRow.children = [
        {
          id: 'a',
          name: '',
          options: {},
          type: 'string',
        },
        {
          id: 'b',
          name: '',
          options: {},
          type: 'number',
        },
      ];
      resetSchemaFieldForType(objRow, 'array');
      expect(objRow.children.map(child => child.id)).toEqual(['a']);
    });
  });

  describe('request-params 适配与导入导出', () => {
    it('往返转换嵌套对象、数组 item、元组 items、boolean schema 与未命名字段', () => {
      const root = schemaToFieldRow({
        type: 'object',
        description: '用户体',
        required: ['profile', 'count'],
        properties: {
          profile: {
            type: 'object',
            required: ['name'],
            properties: {
              name: {
                type: 'string',
                minLength: 1,
                description: '姓名',
              },
            },
          },
          count: {
            type: 'integer',
            minimum: 0,
          },
          tupleTags: {
            type: 'array',
            items: [
              { type: 'string' },
              { type: 'number' },
            ],
          },
          anyList: {
            type: 'array',
            items: true,
          },
          emptyList: {
            type: 'array',
          },
        },
      });

      // 手动追加一个未命名字段，导出时应被过滤
      root.children?.push(createRequestField('string', ''));

      const flatPaths = flattenRequestFields(root).map(item => item.path);
      expect(flatPaths).toContain('#/properties/profile/properties/name');
      expect(flatPaths).toContain('#/properties/tupleTags');

      const exported = fieldRowToSchema(root);
      expect(exported).toEqual({
        type: 'object',
        description: '用户体',
        required: ['profile', 'count'],
        properties: {
          profile: {
            type: 'object',
            required: ['name'],
            properties: {
              name: {
                type: 'string',
                minLength: 1,
                description: '姓名',
              },
            },
          },
          count: {
            type: 'integer',
            minimum: 0,
          },
          tupleTags: {
            type: 'array',
            items: [{ type: 'string' }, { type: 'number' }],
          },
          anyList: {
            type: 'array',
            items: true,
          },
          emptyList: {
            type: 'array',
          },
        },
      });
    });

    it('处理 integer 往返、切换类型清除 options.type 覆盖，以及 null 联合类型读取', () => {
      const intRow = schemaToFieldRow({
        type: 'integer',
        minimum: 1,
      }, 'age', true);

      expect(intRow.type).toBe('integer');
      expect(intRow.options.type).toBeUndefined();
      expect(fieldRowToSchema(intRow)).toEqual({
        type: 'integer',
        minimum: 1,
      });

      // 切换类型后应清除原始 integer 覆盖，即使再切回 number 也不再还原为 integer
      resetFieldForType(intRow, 'string');
      expect(intRow.options.type).toBeUndefined();
      expect(intRow.options.minimum).toBeUndefined();

      resetFieldForType(intRow, 'number');
      expect(fieldRowToSchema(intRow)).toEqual({ type: 'number' });

      // 详情回显保留 ['integer', 'null'] / ['string', 'null'] 联合类型原文
      const nullableInt = schemaToFieldRow({
        type: ['integer', 'null'],
        minimum: 0,
      }, 'offset');
      expect(nullableInt.type).toBe('schema');
      expect(nullableInt.options.type).toBeUndefined();
      expect(fieldRowToSchema(nullableInt)).toEqual({
        type: ['integer', 'null'],
        minimum: 0,
      });

      const nullableStr = schemaToFieldRow({
        type: ['null', 'string'],
        format: 'uuid',
      }, 'traceId');
      expect(nullableStr.type).toBe('schema');
      expect(fieldRowToSchema(nullableStr)).toEqual({
        type: ['null', 'string'],
        format: 'uuid',
      });
    });

    it('openApiSchemaToState 与 requestParamsStateToValue 保留标量 integer、path 必填、description 独立性与旧版 body', () => {
      const state = openApiSchemaToState({
        parameters: [
          {
            in: 'path',
            name: 'id',
            required: false,
            schema: {
              type: 'integer',
              minimum: 1,
            },
          },
          {
            in: 'query',
            name: 'flag',
            schema: { type: ['boolean', 'null'] },
          },
        ],
        requestBody: {
          description: '请求体说明',
          required: true,
          content: {
            'application/json': {
              schema: {
                type: 'object',
                description: '内部 Schema 说明',
                properties: {
                  title: { type: 'string' },
                },
              },
            },
          },
        },
      });

      expect(state.parameters.path[0].required).toBe(true);
      expect(state.parameters.path[0].type).toBe('integer');
      expect(state.parameters.query[0].type).toBe('schema');
      expect(state.body?.root.description).toBe('请求体说明');

      const value = requestParamsStateToValue(state);
      // 输出参数按 header -> query -> path 位置顺序汇总
      expect(value.parameters.map(item => `${item.in}:${item.name}`)).toEqual([
        'query:flag',
        'path:id',
      ]);
      expect(value.parameters[0].schema).toEqual({ type: ['boolean', 'null'] });
      expect(value.parameters[1].schema).toEqual({
        type: 'integer',
        minimum: 1,
      });
      expect(value.parameters[1].required).toBe(true);
      expect(value.requestBody?.description).toBe('请求体说明');
      expect(value.requestBody?.content['application/json'].schema).toEqual({
        type: 'object',
        description: '内部 Schema 说明',
        properties: {
          title: { type: 'string' },
        },
      });

      // 兼容旧版 in: 'body' 参数，并在无 body 时省略 requestBody 键
      const legacyState = openApiSchemaToState({
        parameters: [{
          in: 'body',
          name: 'payload',
          required: true,
          description: '旧版体',
          schema: {
            type: 'object',
            properties: { code: { type: 'integer' } },
          },
        }],
      });
      expect(legacyState.body?.root.description).toBe('旧版体');
      expect(requestParamsStateToEditorJson(openApiSchemaToState({ parameters: [] }))).toEqual({
        parameters: [],
      });
    });

    it('openApiJsonToState 正常导入 OpenAPI 片段并保留联合类型，jsonExampleToBody 合并数组对象并标记不确定路径', () => {
      const imported = openApiJsonToState({
        parameters: [{
          in: 'query',
          name: 'page',
          schema: {
            type: 'integer',
            minimum: 1,
          },
        }],
        requestBody: {
          required: true,
          content: {
            'application/json': {
              schema: {
                type: 'object',
                properties: {
                  tags: {
                    type: 'array',
                    items: { type: 'string' },
                  },
                },
              },
            },
          },
        },
      });
      expect(imported.parameters.query).toHaveLength(1);
      expect(imported.body?.root.children?.[0].name).toBe('tags');

      // 联合类型通过 JSON 入口导入并保留原文
      expect(openApiJsonToState({
        requestBody: {
          content: {
            'application/json': {
              schema: {
                type: 'object',
                properties: {
                  count: { type: ['integer', 'null'] },
                },
              },
            },
          },
        },
      }, '3.1.0').body?.root.children?.[0].type).toBe('schema');

      // JSON 示例生成 Body：合并同构/异形对象数组，识别 integer/number 及 null/空数组不确定路径
      const { body, uncertainPaths } = jsonExampleToBody({
        count: 1,
        items: [
          {
            id: 1,
            score: 1,
            extra: null,
          },
          {
            id: 2,
            score: 2.5,
            label: 'ok',
          },
        ],
        empty: [],
      });
      expect(uncertainPaths).toEqual([
        '$["items"][]["extra"]',
        '$["empty"][]',
      ]);
      expect(fieldRowToSchema(body.root)).toEqual({
        type: 'object',
        properties: {
          count: { type: 'integer' },
          items: {
            type: 'array',
            items: {
              type: 'object',
              properties: {
                id: { type: 'integer' },
                score: { type: 'number' },
                extra: {
                  type: 'string',
                  nullable: true,
                },
                label: { type: 'string' },
              },
            },
          },
          empty: {
            type: 'array',
            items: { type: 'string' },
          },
        },
      });
    });
  });

  describe('response-params 适配与导入导出', () => {
    it('往返转换嵌套对象、数组 item、元组/boolean schema，并遵循 shouldIncludeContent 规则', () => {
      const responses = openApiSchemaToResponses({
        responses: {
          200: {
            description: '成功',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  required: ['data'],
                  properties: {
                    data: {
                      type: 'array',
                      items: [{
                        type: 'object',
                        properties: {
                          id: { type: 'integer' },
                          meta: {
                            type: 'array',
                            items: true,
                          },
                        },
                      }],
                    },
                    nullableText: {
                      type: ['null', 'string'],
                      format: 'date-time',
                    },
                    nullableInt: {
                      type: ['integer', 'null'],
                      minimum: 0,
                    },
                  },
                },
              },
            },
          },
          204: {
            description: '无响应体',
          },
        },
      });

      expect(responses).toHaveLength(2);
      const flatPaths = flattenResponseFields(responses[0].root).map(item => item.path);
      expect(flatPaths).toContain('#/properties/data');

      // 追加一个未命名字段，导出时应被过滤
      responses[0].root.children?.push(createResponseField('string', ''));

      const exported = responseStatesToValue(responses);
      expect(exported['200']).toEqual({
        description: '成功',
        content: {
          'application/json': {
            schema: {
              type: 'object',
              required: ['data'],
              properties: {
                data: {
                  type: 'array',
                  items: [{
                    type: 'object',
                    properties: {
                      id: { type: 'integer' },
                      meta: {
                        type: 'array',
                        items: true,
                      },
                    },
                  }],
                },
                nullableText: {
                  type: ['null', 'string'],
                  format: 'date-time',
                },
                nullableInt: {
                  type: ['integer', 'null'],
                  minimum: 0,
                },
              },
            },
          },
        },
      });
      // 空对象根节点不输出 content
      expect(exported['204']).toEqual({ description: '无响应体' });

      // 标量根节点即使无子节点也输出 content
      const textResponse = createResponseState('202', false);
      textResponse.root.type = 'string';
      textResponse.root.description = '已受理';
      expect(responseStatesToValue([textResponse])['202']).toEqual({
        description: '已受理',
        content: {
          'application/json': {
            schema: {
              type: 'string',
              description: '已受理',
            },
          },
        },
      });
    });

    it('resetResponseFieldForType 清理不兼容约束并统一清除残余 options.type', () => {
      const field = schemaToResponseField({
        type: 'string',
        format: 'email',
        minLength: 3,
        default: 'a@b.com',
        title: '邮箱',
      }, 'email');
      // 即使人为注入残余 options.type，切换类型时也应一并清理
      field.options.type = 'integer';

      resetResponseFieldForType(field, 'number');
      expect(field.type).toBe('number');
      expect(field.options).toEqual({ title: '邮箱' });
      expect(responseFieldToSchema(field)).toEqual({
        type: 'number',
        title: '邮箱',
      });
    });

    it('responseJsonToField 兼容 OpenAPI 包装、JSON Schema、联合类型与普通业务示例（含 type: null）', () => {
      // 1. openapi_schema 包装按当前状态码匹配
      const fromOpenApiWrapper = responseJsonToField(
        {
          openapi_schema: {
            responses: {
              200: {
                description: '列表响应',
                content: {
                  'application/json': {
                    schema: {
                      type: 'array',
                      items: { type: 'string' },
                    },
                  },
                },
              },
            },
          },
        },
        '旧说明',
        '200',
      );
      expect(fromOpenApiWrapper.type).toBe('array');
      expect(fromOpenApiWrapper.description).toBe('列表响应');
      expect(fromOpenApiWrapper.children?.[0].type).toBe('string');

      // 2. 直接 JSON Schema（含 integer 与 null 联合类型）
      const fromUnionSchema = responseJsonToField(
        {
          type: ['integer', 'null'],
          minimum: 10,
        },
        '保留说明',
      );
      expect(fromUnionSchema.type).toBe('schema');
      expect(fromUnionSchema.description).toBe('保留说明');
      expect(fromUnionSchema.options).toEqual({ minimum: 10 });

      // 3. 普通业务 JSON 示例（包含值为 null 的 type 字段不应被误判为 JSON Schema）
      const fromSampleWithNullType = responseJsonToField(
        {
          type: null,
          name: 'demo',
          tags: ['v1'],
        },
        '业务示例',
      );
      expect(fromSampleWithNullType.type).toBe('object');
      expect(fromSampleWithNullType.description).toBe('业务示例');
      expect(fromSampleWithNullType.children?.map(child => child.name)).toEqual([
        'type',
        'name',
        'tags',
      ]);
    });
  });

  describe('草稿快照序列化', () => {
    it('canonicalizeSnapshotValue 规范化嵌套对象键序、忽略 undefined 并保持数组顺序', () => {
      const a = canonicalizeSnapshotValue({
        b: 2,
        a: {
          z: 'last',
          a: 'first',
          skipped: undefined,
        },
        list: [
          {
            y: 1,
            x: 2,
          },
          {
            x: 3,
            y: 4,
          },
        ],
      });
      const b = canonicalizeSnapshotValue({
        list: [
          {
            x: 2,
            y: 1,
          },
          {
            y: 4,
            x: 3,
          },
        ],
        a: {
          a: 'first',
          z: 'last',
        },
        b: 2,
      });

      expect(JSON.stringify(a)).toBe(JSON.stringify(b));
    });

    it('canonicalizeSnapshotValue 完整保留 JSON 解析得到的自有 __proto__ 键且不污染原型', () => {
      const first = JSON.parse('{"__proto__":{"value":1},"plain":"ok"}') as Record<string, unknown>;
      const second = JSON.parse('{"__proto__":{"value":2},"plain":"ok"}') as Record<string, unknown>;

      const canonicalFirst = canonicalizeSnapshotValue(first) as Record<string, unknown>;
      const canonicalSecond = canonicalizeSnapshotValue(second) as Record<string, unknown>;

      expect(Object.hasOwn(canonicalFirst, '__proto__')).toBe(true);
      expect(Object.hasOwn(canonicalSecond, '__proto__')).toBe(true);
      expect(JSON.stringify(canonicalFirst)).toBe('{"__proto__":{"value":1},"plain":"ok"}');
      expect(JSON.stringify(canonicalSecond)).toBe('{"__proto__":{"value":2},"plain":"ok"}');
      expect(JSON.stringify(canonicalFirst)).not.toBe(JSON.stringify(canonicalSecond));
      expect((Object.prototype as Record<string, unknown>).value).toBeUndefined();
    });

    it('requestParamsStateToSnapshot 忽略可选元数据缺省时的 OpenAPI JSON 无改动往返，并保留扩展元数据差异', () => {
      const initialSchema: IRequestOpenApiOperationSchema = {
        parameters: [
          {
            in: 'query',
            name: 'page',
            schema: { type: 'integer' },
          },
          {
            'in': 'header',
            'name': 'X-Trace-Id',
            'x-custom': 'v1',
            'schema': { type: 'string' },
          },
        ],
        requestBody: {
          content: {
            'application/json': {
              schema: {
                type: 'object',
                description: '仅 Schema 说明',
                properties: {
                  title: { type: 'string' },
                },
              },
            },
          },
        },
      };

      const initialState = openApiSchemaToState(initialSchema);
      // 模拟打开「导入 OpenAPI 请求参数」后不做任何编辑直接确认
      const editorJson = requestParamsStateToEditorJson(initialState);
      const confirmedState = openApiJsonToState(editorJson);
      expect(JSON.stringify(requestParamsStateToSnapshot(confirmedState)))
        .toBe(JSON.stringify(requestParamsStateToSnapshot(initialState)));

      // 修改保留的扩展元数据（如 x-custom）应触发快照差异
      const modifiedJson = requestParamsStateToEditorJson(initialState);
      modifiedJson.parameters[0]['x-custom'] = 'v2';
      const modifiedState = openApiJsonToState(modifiedJson);
      expect(JSON.stringify(requestParamsStateToSnapshot(modifiedState)))
        .not.toBe(JSON.stringify(requestParamsStateToSnapshot(initialState)));
    });

    it('responseStatesToSnapshot 在 JSON 修改并由表格恢复后保持快照一致，且捕获 __proto__ 示例与扩展元数据改动', () => {
      const initialSchema: IResponseOpenApiOperationSchema = {
        responses: {
          200: {
            description: '成功',
            headers: {
              'X-Rate-Limit': { schema: { type: 'integer' } },
            },
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  properties: {
                    id: { type: 'string' },
                  },
                },
              },
            },
          },
        },
      };

      const initialResponses = openApiSchemaToResponses(initialSchema);
      const editedResponses = openApiSchemaToResponses(initialSchema);

      // 模拟通过响应 JSON 将 id 由 string 改为 integer 并写回 source.content
      const parsed = parseResponseJson({
        schema: {
          type: 'object',
          properties: {
            id: { type: 'integer' },
          },
        },
      }, '200');
      editedResponses[0].root = parsed.root;
      editedResponses[0].root.description = '成功';
      editedResponses[0].source = {
        ...editedResponses[0].source,
        description: '成功',
        content: {
          'application/json': {
            ...editedResponses[0].source?.content?.['application/json'],
            schema: parsed.schema,
          },
        },
      };
      expect(JSON.stringify(responseStatesToSnapshot(editedResponses)))
        .not.toBe(JSON.stringify(responseStatesToSnapshot(initialResponses)));

      // 在表格中把 id 改回 string 后，尽管历史 source.content 仍存有 integer，快照应恢复一致
      resetResponseFieldForType(editedResponses[0].root.children![0], 'string');
      expect(JSON.stringify(responseStatesToSnapshot(editedResponses)))
        .toBe(JSON.stringify(responseStatesToSnapshot(initialResponses)));

      // 包含自有 __proto__ 键的响应示例值变更应被快照捕获
      const protoBase = openApiSchemaToResponses({
        responses: {
          200: {
            description: 'ok',
            content: {
              'application/json': {
                schema: JSON.parse('{"type":"object","properties":{},"example":{"__proto__":{"value":1}}}'),
              },
            },
          },
        },
      });
      const protoChanged = openApiSchemaToResponses({
        responses: {
          200: {
            description: 'ok',
            content: {
              'application/json': {
                schema: JSON.parse('{"type":"object","properties":{},"example":{"__proto__":{"value":2}}}'),
              },
            },
          },
        },
      });
      expect(JSON.stringify(responseStatesToSnapshot(protoChanged)))
        .not.toBe(JSON.stringify(responseStatesToSnapshot(protoBase)));
    });

    it('requestParamsStateToSnapshot 忽略临时 id 与空 children 差异，并保留未填完整与重名草稿', () => {
      const schema: IRequestOpenApiOperationSchema = {
        parameters: [
          {
            in: 'query',
            name: 'page',
            schema: {
              type: 'integer',
              minimum: 1,
              default: 1,
            },
          },
        ],
        requestBody: {
          required: true,
          content: {
            'application/json': {
              schema: {
                type: 'object',
                properties: {
                  title: { type: 'string' },
                },
              },
            },
          },
        },
      };

      // 同源结构二次解析生成不同 uniqueId，快照应保持一致
      const first = openApiSchemaToState(schema);
      const second = openApiSchemaToState(schema);
      expect(JSON.stringify(requestParamsStateToSnapshot(first)))
        .toBe(JSON.stringify(requestParamsStateToSnapshot(second)));

      // 调整 options 键写入顺序恢复原值后快照仍保持一致
      delete second.parameters.query[0].options.default;
      second.parameters.query[0].options.default = 1;
      expect(JSON.stringify(requestParamsStateToSnapshot(first)))
        .toBe(JSON.stringify(requestParamsStateToSnapshot(second)));

      // 新增未填名称的 query 参数与未填名称的 body 子字段均应反映在快照中
      const withEmptyParam = openApiSchemaToState(schema);
      withEmptyParam.parameters.query.push(createRequestParameter('query'));
      expect(JSON.stringify(requestParamsStateToSnapshot(withEmptyParam)))
        .not.toBe(JSON.stringify(requestParamsStateToSnapshot(first)));

      const withEmptyBodyChild = openApiSchemaToState(schema);
      withEmptyBodyChild.body?.root.children?.push(createRequestField('string', ''));
      expect(JSON.stringify(requestParamsStateToSnapshot(withEmptyBodyChild)))
        .not.toBe(JSON.stringify(requestParamsStateToSnapshot(first)));

      // 新增并删除 body 子字段后（children 由 undefined 变为 []），快照与新建 body 保持一致
      const bodyA = createRequestBody();
      const bodyB = createRequestBody();
      bodyB.root.children = [];
      expect(JSON.stringify(requestParamsStateToSnapshot({
        parameters: {
          header: [],
          query: [],
          path: [],
        },
        body: bodyA,
      }))).toBe(JSON.stringify(requestParamsStateToSnapshot({
        parameters: {
          header: [],
          query: [],
          path: [],
        },
        body: bodyB,
      })));
    });

    it('responseStatesToSnapshot 忽略折叠态与临时 id，并保留未填完整字段与重复状态码', () => {
      const schema: IResponseOpenApiOperationSchema = {
        responses: {
          200: {
            description: '成功',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  properties: {
                    id: { type: 'string' },
                  },
                },
              },
            },
          },
        },
      };

      const initial = openApiSchemaToResponses(schema);
      const collapsed = openApiSchemaToResponses(schema);
      collapsed[0].expanded = false;
      expect(JSON.stringify(responseStatesToSnapshot(collapsed)))
        .toBe(JSON.stringify(responseStatesToSnapshot(initial)));

      // 新增空名称响应字段应被快照捕获
      const withEmptyField = openApiSchemaToResponses(schema);
      withEmptyField[0].root.children?.push(createResponseField('string', ''));
      expect(JSON.stringify(responseStatesToSnapshot(withEmptyField)))
        .not.toBe(JSON.stringify(responseStatesToSnapshot(initial)));

      // 重复状态码（两个 200）不应被去重折叠
      const withDuplicateCode = openApiSchemaToResponses(schema);
      const duplicated = createResponseState('200', false);
      withDuplicateCode.push(duplicated);
      expect(responseStatesToSnapshot(withDuplicateCode)).toHaveLength(2);
      expect(JSON.stringify(responseStatesToSnapshot(withDuplicateCode)))
        .not.toBe(JSON.stringify(responseStatesToSnapshot(initial)));
    });
  });
});
