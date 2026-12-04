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

import type { IRange } from 'monaco-editor';
import type { GatewayPermissionKey } from '@/constants/gateway-permission';
import type {
  IAgTableInstance,
  ITableEmptyType,
  ITableSelection,
  ITableSettings,
  TableRowData,
} from '@/components/base/ag-table';

// 导航栏菜单
export interface IHeaderNav {
  id: number
  name: string
  url: string
  link?: string
  enabled: boolean
}

export interface IMenu {
  name: string
  title: string
  icon?: string
  enabled?: boolean
  children?: IMenu[]
  // 是否在可编程网关中隐藏，默认 false
  hideInProgrammable?: boolean
  // 成员权限矩阵 key，运营者按此收口导航
  permission?: GatewayPermissionKey
}

// 分页接口
export interface IPagination {
  // 是否使用小型分页样式
  small?: boolean
  // 数据偏移量
  offset?: number
  // 每页显示的数据条数
  limit?: number
  // 数据总条数;
  count?: number
  // 是否存在异常
  abnormal?: boolean
  // 可选的每页显示条数列表
  limitList?: number[]
  // 当前页码
  current?: number
}

/**
 * 带时间范围的筛选状态：有效时为 Unix 整数秒，未选择时为空字符串
 * 发送请求前用 toTimeRangeQuery 转为接口参数（两端成对传或都不传）
 */
export interface ITimeRangeFilter {
  time_start?: number | ''
  time_end?: number | ''
}

export interface IDropList {
  value: string
  label: string
  disabled?: boolean
  tooltips?: string
}

export interface ISearchSelect {
  id: number | string
  name: string
  values: {
    id: number | string
    name: string
  }[]
}

// 对话框接口
export interface IDialog {
  isShow: boolean // 是否显示对话框
  title: string // 对话框标题
  loading?: boolean // 是否显示加载状态
}

// 资源导出
export interface IExportDialog extends IDialog {
  exportFileDocType: string
  width?: number
  hiddenResourceTip?: boolean
  hiddenExportContent?: boolean
  hiddenExportTypeLabel?: boolean
}

// 资源 / 文档导出筛选条件
export interface IResourceExportFilterCondition {
  name?: string
  path?: string
  method?: string
  label_ids?: string | number[]
  backend_id?: number | string | null
  backend_name?: string
  kind?: string
  keyword?: string
  order_by?: string
  auth_type?: string
}

// 资源 / 资源版本导出参数
export interface IExportParams {
  export_type?: string
  query?: string
  method?: string
  label_name?: string
  file_type?: string
  resource_ids?: Array<number>
  resource_filter_condition?: IResourceExportFilterCondition
}

export type ReturnRecordType<T, U> = Record<string, (arg?: T) => U>;

// monaco editor 代码错误高亮要用的类型
export type CodeErrorMsgType = 'All' | 'Error' | 'Warning';

// 错误原因类型
export type ErrorReasonType = {
  json_path?: string // JSON路径，可能为空
  message: string // 错误信息
  level: CodeErrorMsgType // 错误级别
  range?: IRange // 源码范围，可能为空
};

// 模板 ref 指向的 AgTable 实例（泛型化后通过显式暴露接口推导，避免 InstanceType 失效）。
export type ITableMethod<TRow extends TableRowData = TableRowData> = IAgTableInstance<TRow>;

export type {
  ITableEmptyType,
  ITableSelection,
  ITableSettings,
};

// 表单实例函数
export type IFormMethod = {
  validate: () => void
  clearValidate: () => void
};

// mavon-editor 类型定义
export interface IMavonEditorToolbars {
  bold?: boolean
  italic?: boolean
  header?: boolean
  underline?: boolean
  strikethrough?: boolean
  mark?: boolean
  quote?: boolean
  ol?: boolean
  ul?: boolean
  link?: boolean
  image?: boolean
  table?: boolean
  fullscreen?: boolean
  subfield?: boolean
  preview?: boolean
  code?: boolean
  undo?: boolean
  redo?: boolean
}

export interface IMavonEditorProps {
  toolbars?: IMavonEditorToolbars
  defaultOpen?: 'edit' | 'preview'
  language?: 'zh' | 'en'
  subfield?: boolean
  boxShadow?: boolean
  tabSize?: number
  fontSize?: string | number
  scrollStyle?: boolean
  toolbarsFlag?: boolean
}

export type IMethodFilterItem = {
  label: string
  value?: string
  checkAll?: boolean
};

export type ISearchSelectFilter = {
  id: number | string // 过滤器ID
  name: string // 过滤器名称
  values: {
    id: number | string // 过滤器值ID
    name: string // 过滤器值名称
  }[]
  type?: string // 过滤器类型
};
