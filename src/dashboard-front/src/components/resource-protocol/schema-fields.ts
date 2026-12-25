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
  'integer',
  'boolean',
] as const;

export const BODY_PARAMETER_TYPES = [
  ...SCALAR_PARAMETER_TYPES,
  'array',
  'object',
] as const;

/** 嵌套参数表名称列的基础左内边距（px）。 */
export const SCHEMA_NAME_BASE_INDENT = 12;

/** 嵌套参数表每增加一层深度累加的缩进步长（px）。 */
export const SCHEMA_NAME_INDENT_STEP = 18;

/** 名称列中类型图标（24px）与右侧间距（8px）占用的总宽度（px）。 */
const SCHEMA_TYPE_ICON_SPACE = 32;

/** 名称列只读单元格右侧留白（px）。 */
const SCHEMA_NAME_RIGHT_PADDING = 12;

/** 为最深层字段预留的最小可读文本 / 输入框宽度（px）。 */
export const SCHEMA_MIN_NAME_CONTENT_WIDTH = 180;

/** 根据节点深度计算名称列内容区的左内边距（px）。 */
export const getSchemaFieldIndent = (depth: number): number => {
  return SCHEMA_NAME_BASE_INDENT + Math.max(0, depth) * SCHEMA_NAME_INDENT_STEP;
};

/** 根据最大嵌套深度计算名称列保底宽度（px），避免深层缩进挤压字段名与输入框。 */
export const getSchemaNameColumnMinWidth = (
  maxDepth: number,
  baseWidth: number,
): number => {
  const requiredWidth = getSchemaFieldIndent(maxDepth)
    + SCHEMA_TYPE_ICON_SPACE
    + SCHEMA_MIN_NAME_CONTENT_WIDTH
    + SCHEMA_NAME_RIGHT_PADDING;

  return Math.max(baseWidth, requiredWidth);
};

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
  example?: unknown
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
export type ScalarParameterType = typeof SCALAR_PARAMETER_TYPES[number] | 'schema';
export type BodyParameterType = typeof BODY_PARAMETER_TYPES[number] | 'schema';

export interface ISchemaFieldRow<TRow> {
  children?: TRow[]
  name: string
  options: IJsonSchemaObject
  sourceSchema?: JsonSchema
  type: BodyParameterType
}

export interface ISchemaFieldRowSnapshot {
  children: ISchemaFieldRowSnapshot[]
  description: string
  name: string
  omitEmptyItems?: true
  omitEmptyProperties?: true
  options: unknown
  required: boolean
  sourceSchema?: unknown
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
  integer: [
    'maxItems',
    'maxLength',
    'maxProperties',
    'minItems',
    'minLength',
    'minProperties',
    'pattern',
    'uniqueItems',
  ],
  schema: [],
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

/** 递归规范化快照对象键序并忽略 undefined 属性，使用 Object.fromEntries 完整保留 __proto__ 等特殊 JSON 自有键。 */
export const canonicalizeSnapshotValue = (value: unknown): unknown => {
  if (Array.isArray(value)) {
    return value.map(item => canonicalizeSnapshotValue(item));
  }
  if (isRecord(value)) {
    return Object.fromEntries(
      Object.keys(value)
        .sort()
        .filter(key => value[key] !== undefined)
        .map(key => [key, canonicalizeSnapshotValue(value[key])]),
    );
  }
  return value;
};

/** 排除指定键并规范化剩余属性，用于提取未被当前表单字段覆盖的协议元数据。 */
export const omitSnapshotKeys = (
  record: Record<string, unknown> | undefined,
  omittedKeys: readonly string[],
): Record<string, unknown> => {
  if (!record) {
    return {};
  }
  const omitted = new Set(omittedKeys);
  return Object.fromEntries(
    Object.keys(record)
      .sort()
      .filter(key => !omitted.has(key) && record[key] !== undefined)
      .map(key => [key, canonicalizeSnapshotValue(record[key])]),
  );
};

/** 序列化参数/响应字段树草稿快照，省略临时标识并仅保留影响最终输出的结构存在性标记。 */
export const serializeSchemaFieldRowSnapshot = <
  TRow extends ISchemaFieldRow<TRow> & {
    description: string
    required: boolean
  },
>(row: TRow): ISchemaFieldRowSnapshot => {
  const omitEmptyProperties = row.type === 'object'
    && row.sourceSchema !== undefined
    && !(isRecord(row.sourceSchema) && 'properties' in row.sourceSchema);
  const omitEmptyItems = row.type === 'array'
    && row.sourceSchema !== undefined
    && !(isRecord(row.sourceSchema) && 'items' in row.sourceSchema);

  return {
    children: (row.children ?? []).map(child => serializeSchemaFieldRowSnapshot(child)),
    description: row.description,
    name: row.name,
    ...(omitEmptyItems ? { omitEmptyItems: true as const } : {}),
    ...(omitEmptyProperties ? { omitEmptyProperties: true as const } : {}),
    options: canonicalizeSnapshotValue(row.options),
    required: row.required,
    ...(row.type === 'schema' && row.sourceSchema !== undefined
      ? { sourceSchema: canonicalizeSnapshotValue(row.sourceSchema) }
      : {}),
    type: row.type,
  };
};

/** 将未知输入规范化为可安全修改的 Schema 副本。 */
export const normalizeSchema = (schema: unknown): IJsonSchemaObject => {
  return isRecord(schema) ? cloneDeep(schema) : {};
};

/** 表格编辑六种单类型；其余合法 Schema 保留原文，通过 JSON 入口编辑。 */
export const getSchemaType = (schema: IJsonSchemaObject): BodyParameterType => {
  if (['$ref', '$dynamicRef', 'allOf', 'anyOf', 'oneOf', 'not', 'prefixItems'].some(key => key in schema)
    || Array.isArray(schema.items)
    || (Array.isArray(schema.required)
      && schema.required.some(name => !Object.hasOwn(schema.properties ?? {}, name)))) {
    return 'schema';
  }
  return typeof schema.type === 'string' && (BODY_PARAMETER_TYPES as readonly string[]).includes(schema.type)
    ? schema.type as BodyParameterType
    : 'schema';
};

/** 复杂节点展示原始类型；无单一类型时明确标为 Schema。 */
export const schemaFieldTypeLabel = (row: ISchemaFieldRow<unknown>): string => {
  if (row.type !== 'schema') {
    return row.type;
  }
  const schema = row.sourceSchema ?? row.options;
  if (typeof schema === 'boolean') {
    return String(schema);
  }
  return Array.isArray(schema.type) ? schema.type.join(' | ') : schema.type ?? 'Schema';
};

/** 从已加载的字段还原表格无法表达的 Schema，不给布尔或无类型 Schema 补 type。 */
export const preservedFieldSchema = (row: ISchemaFieldRow<unknown> & { description: string }): JsonSchema => {
  const source = row.sourceSchema ?? {};
  if (typeof source === 'boolean') {
    return source;
  }
  const schema = cloneDeep(source);
  if (row.description) {
    schema.description = row.description;
  }
  else {
    delete schema.description;
  }
  return schema;
};

/** 记录已加载非复杂 Schema 的结构键存在性，区分“原样无 properties/items”与“新建/切换类型”。 */
export const createSchemaSourceMarker = (schema: IJsonSchemaObject): IJsonSchemaObject => ({
  ...('properties' in schema ? { properties: {} } : {}),
  ...('items' in schema ? { items: {} } : {}),
});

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
  if (previousType === type && type === 'schema') {
    return;
  }
  row.type = type;
  delete row.sourceSchema;

  if (type === 'object') {
    row.children = previousType === 'object' ? row.children ?? [] : [];
  }
  else if (type === 'array') {
    row.children = previousType === 'array' ? row.children?.slice(0, 1) ?? [] : [];
  }
  else {
    delete row.children;
  }

  const nextOptions = previousType === 'schema' ? {} : cloneDeep(row.options);
  delete nextOptions.type;
  INCOMPATIBLE_KEYS[type].forEach((key) => {
    delete nextOptions[key];
  });
  delete nextOptions.default;
  delete nextOptions.enum;
  delete nextOptions.example;
  delete nextOptions.examples;
  row.options = nextOptions;
};
