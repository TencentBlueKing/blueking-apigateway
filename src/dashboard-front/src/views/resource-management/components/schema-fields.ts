/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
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

import { cloneDeep } from 'lodash-es';

export const JSON_SCHEMA_TYPES = [
  'string',
  'number',
  'integer',
  'boolean',
  'object',
  'array',
  'null',
] as const;

export const SCALAR_PARAMETER_TYPES = [
  'string',
  'number',
  'boolean',
] as const;

export const BODY_PARAMETER_TYPES = [
  ...SCALAR_PARAMETER_TYPES,
  'array',
  'object',
] as const;

/** 由表格结构列直接维护的 Schema 关键字，其余配置保留在字段 options 中编辑。 */
export const STRUCTURAL_SCHEMA_KEYS = [
  'description',
  'items',
  'properties',
  'required',
  'type',
] as const;

export interface IJsonSchemaObject {
  [key: string]: unknown
  $id?: string
  $ref?: string
  $schema?: string
  additionalProperties?: boolean | JsonSchema
  const?: unknown
  default?: unknown
  deprecated?: boolean
  description?: string
  enum?: unknown[]
  examples?: unknown[]
  exclusiveMaximum?: boolean | number
  exclusiveMinimum?: boolean | number
  format?: string
  items?: JsonSchema | JsonSchema[]
  maxItems?: number
  maxLength?: number
  maxProperties?: number
  maximum?: number
  minItems?: number
  minLength?: number
  minProperties?: number
  minimum?: number
  multipleOf?: number
  pattern?: string
  properties?: Record<string, JsonSchema>
  readOnly?: boolean
  required?: string[]
  title?: string
  type?: JsonSchemaType | JsonSchemaType[]
  uniqueItems?: boolean
  writeOnly?: boolean
}

export type JsonSchema = boolean | IJsonSchemaObject;

export type JsonSchemaType = typeof JSON_SCHEMA_TYPES[number];
export type ScalarParameterType = typeof SCALAR_PARAMETER_TYPES[number];
export type BodyParameterType = typeof BODY_PARAMETER_TYPES[number];

export interface ISchemaFieldRow<TRow> {
  children?: TRow[]
  name: string
  options: IJsonSchemaObject
  type: BodyParameterType
}

export interface IFlatSchemaFieldRow<TRow> {
  depth: number
  isArrayItem: boolean
  isRoot: boolean
  parent?: TRow
  path: string
  row: TRow
}

const INCOMPATIBLE_KEYS: Record<BodyParameterType, string[]> = {
  array: [
    'format',
    'maxLength',
    'maximum',
    'minLength',
    'minimum',
    'multipleOf',
    'pattern',
  ],
  boolean: [
    'format',
    'maxItems',
    'maxLength',
    'maxProperties',
    'maximum',
    'minItems',
    'minLength',
    'minProperties',
    'minimum',
    'multipleOf',
    'pattern',
    'uniqueItems',
  ],
  number: [
    'format',
    'maxItems',
    'maxLength',
    'maxProperties',
    'minItems',
    'minLength',
    'minProperties',
    'pattern',
    'uniqueItems',
  ],
  object: [
    'format',
    'maxItems',
    'maxLength',
    'maximum',
    'minItems',
    'minLength',
    'minimum',
    'multipleOf',
    'pattern',
    'uniqueItems',
  ],
  string: [
    'maxItems',
    'maxProperties',
    'maximum',
    'minItems',
    'minProperties',
    'minimum',
    'multipleOf',
    'uniqueItems',
  ],
};

/** 判断输入是否为非数组的普通对象。 */
export const isRecord = (value: unknown): value is Record<string, unknown> => {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
};

/** 将未知输入规范化为可安全修改的 Schema 副本。 */
export const normalizeSchema = (schema: unknown): IJsonSchemaObject => {
  return isRecord(schema) ? cloneDeep(schema) : {};
};

/** 解析 Schema 类型，并将 integer 统一映射为编辑器使用的 number。 */
export const getSchemaType = (schema: IJsonSchemaObject): BodyParameterType => {
  const rawType = Array.isArray(schema.type)
    ? schema.type.find(type => type !== 'null')
    : schema.type;

  if (rawType === 'integer') {
    return 'number';
  }

  if (typeof rawType === 'string' && (BODY_PARAMETER_TYPES as readonly string[]).includes(rawType)) {
    return rawType as BodyParameterType;
  }

  if (isRecord(schema.properties)) {
    return 'object';
  }

  if (schema.items) {
    return 'array';
  }

  return 'string';
};

/** 提取非结构性的 Schema 配置，供字段设置浮窗继续编辑。 */
export const getSchemaOptions = (schema: IJsonSchemaObject): IJsonSchemaObject => {
  const options = cloneDeep(schema);
  STRUCTURAL_SCHEMA_KEYS.forEach((key) => {
    delete options[key];
  });
  return options;
};

/** 按深度优先顺序展开 Schema 字段树，并保留层级、父节点和 Schema 路径。 */
export const flattenSchemaFields = <TRow extends ISchemaFieldRow<TRow>>(root: TRow): IFlatSchemaFieldRow<TRow>[] => {
  const result: IFlatSchemaFieldRow<TRow>[] = [];

  /** 递归遍历字段树并记录表格渲染所需的上下文。 */
  const visit = (
    row: TRow,
    depth: number,
    parent?: TRow,
    path = '#',
  ) => {
    result.push({
      depth,
      isArrayItem: parent?.type === 'array',
      isRoot: !parent,
      parent,
      path,
      row,
    });
    row.children?.forEach((child) => {
      const childPath = row.type === 'array'
        ? `${path}/items`
        : `${path}/properties/${child.name}`;
      visit(child, depth + 1, row, childPath);
    });
  };

  visit(root, 0);
  return result;
};

/** 切换字段类型，并一次性清理新类型不兼容的子节点、原始 type 覆盖与 Schema 配置。 */
export const resetSchemaFieldForType = <TRow extends ISchemaFieldRow<TRow>>(
  row: TRow,
  type: BodyParameterType,
) => {
  const previousType = row.type;
  row.type = type;

  if (type === 'object') {
    row.children = previousType === 'object' ? row.children ?? [] : [];
  }
  else if (type === 'array') {
    row.children = previousType === 'array' ? row.children?.slice(0, 1) ?? [] : [];
  }
  else {
    delete row.children;
  }

  const nextOptions = cloneDeep(row.options);
  delete nextOptions.type;
  INCOMPATIBLE_KEYS[type].forEach((key) => {
    delete nextOptions[key];
  });
  delete nextOptions.default;
  delete nextOptions.enum;
  delete nextOptions.examples;
  row.options = nextOptions;
};
