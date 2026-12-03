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
  flattenSchemaFields,
  getSchemaOptions,
  getSchemaType,
  isRecord,
  normalizeSchema,
  resetSchemaFieldForType,
} from '../schema-fields';
import {
  RequestParamsImportError,
  jsonExampleToBody,
  openApiJsonToState,
} from '../request-params/import-utils';
import {
  createRequestField,
  fieldRowToSchema,
  flattenRequestFields,
  openApiSchemaToState,
  requestParamsStateToEditorJson,
  requestParamsStateToValue,
  resetFieldForType,
  schemaToFieldRow,
} from '../request-params/utils';
import {
  createResponseField,
  createResponseState,
  flattenResponseFields,
  openApiSchemaToResponses,
  resetResponseFieldForType,
  responseFieldToSchema,
  responseJsonToField,
  responseStatesToValue,
  schemaToResponseField,
} from '../response-params/utils';

interface ITestRow extends ISchemaFieldRow<ITestRow> {
  id: string
}

describe('views/resource-management/components/schema-fields', () => {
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
      expect(getSchemaType({ type: 'integer' })).toBe('number');
      expect(getSchemaType({ type: 'number' })).toBe('number');
      expect(getSchemaType({ type: 'boolean' })).toBe('boolean');
      expect(getSchemaType({ type: 'object' })).toBe('object');
      expect(getSchemaType({ type: 'array' })).toBe('array');

      // 联合类型跳过 null 取非空主类型
      expect(getSchemaType({ type: ['integer', 'null'] })).toBe('number');
      expect(getSchemaType({ type: ['null', 'integer'] })).toBe('number');
      expect(getSchemaType({ type: ['null', 'string'] })).toBe('string');
      expect(getSchemaType({ type: ['null', 'array'] })).toBe('array');
      expect(getSchemaType({ type: ['null'] })).toBe('string');
      expect(getSchemaType({ type: 'null' })).toBe('string');

      // 无显式 type 时按 properties / items 推断，其余回退 string
      expect(getSchemaType({ properties: { id: { type: 'string' } } })).toBe('object');
      expect(getSchemaType({ items: { type: 'number' } })).toBe('array');
      expect(getSchemaType({})).toBe('string');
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
      expect(flatPaths).toContain('#/properties/tupleTags/items');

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
            items: { type: 'string' },
          },
          anyList: {
            type: 'array',
            items: { type: 'string' },
          },
          emptyList: {
            type: 'array',
            items: { type: 'string' },
          },
        },
      });
    });

    it('处理 integer 往返、切换类型清除 options.type 覆盖，以及 null 联合类型读取', () => {
      const intRow = schemaToFieldRow({
        type: 'integer',
        minimum: 1,
      }, 'age', true);

      expect(intRow.type).toBe('number');
      expect(intRow.options.type).toBe('integer');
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

      // 详情回显允许 ['integer', 'null'] / ['string', 'null'] 联合类型映射为对应编辑器类型
      const nullableInt = schemaToFieldRow({
        type: ['integer', 'null'],
        minimum: 0,
      }, 'offset');
      expect(nullableInt.type).toBe('number');
      expect(nullableInt.options.type).toBeUndefined();
      expect(fieldRowToSchema(nullableInt)).toEqual({
        type: 'number',
        minimum: 0,
      });

      const nullableStr = schemaToFieldRow({
        type: ['null', 'string'],
        format: 'uuid',
      }, 'traceId');
      expect(nullableStr.type).toBe('string');
      expect(fieldRowToSchema(nullableStr)).toEqual({
        type: 'string',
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
      expect(state.parameters.path[0].type).toBe('number');
      expect(state.parameters.query[0].type).toBe('boolean');
      expect(state.body?.root.description).toBe('请求体说明');

      const value = requestParamsStateToValue(state);
      // 输出参数按 header -> query -> path 位置顺序汇总
      expect(value.parameters.map(item => `${item.in}:${item.name}`)).toEqual([
        'query:flag',
        'path:id',
      ]);
      expect(value.parameters[0].schema).toEqual({ type: 'boolean' });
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

    it('openApiJsonToState 正常导入 OpenAPI 片段并继续拒绝联合类型，jsonExampleToBody 合并数组对象并标记不确定路径', () => {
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

      // 严格导入入口不接受数组形式的联合类型
      expect(() => openApiJsonToState({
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
      })).toThrow(RequestParamsImportError);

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
      expect(flatPaths).toContain('#/properties/data/items/properties/id');

      // 追加一个未命名字段，导出时应被过滤
      responses[0].root.children?.push(createResponseField('string', ''));

      const exported = responseStatesToValue(responses);
      // 响应侧既有行为：integer 与联合类型导出均为 number/非空类型，且 object 不输出 required
      expect(exported['200']).toEqual({
        description: '成功',
        content: {
          'application/json': {
            schema: {
              type: 'object',
              description: '成功',
              properties: {
                data: {
                  type: 'array',
                  items: {
                    type: 'object',
                    properties: {
                      id: { type: 'number' },
                      meta: {
                        type: 'array',
                        items: { type: 'string' },
                      },
                    },
                  },
                },
                nullableText: {
                  type: 'string',
                  format: 'date-time',
                },
                nullableInt: {
                  type: 'number',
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
      expect(fromUnionSchema.type).toBe('number');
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
});
