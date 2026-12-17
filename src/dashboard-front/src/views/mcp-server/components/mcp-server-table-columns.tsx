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

import { Tag as BkTag, Divider, Form, Input, PopConfirm, Popover } from 'bkui-vue';
import type { IOptions } from 'bkui-vue/lib/directives';
import type { Ref } from 'vue';
import type { IAgTableInstance, ITableColumn } from '@/components/base/ag-table';
import { HTTP_METHODS } from '@/constants';
import { t } from '@/locales';
import { BK_POP_CONFIRM_MANUAL_TRIGGER } from '@/types/bkui-extensions';
import type { IFormMethod, IMethodFilterItem } from '@/types/common';
import type {
  IMCPServerPrompt,
  IMCPServerTool,
  ToolNameRowType,
} from '@/types/mcp-server';

const METHOD_TAG_THEME_MAP: Record<string, '' | 'success' | 'warning' | 'info' | 'danger'> = {
  POST: 'info',
  GET: 'success',
  DELETE: 'danger',
  PUT: 'warning',
  PATCH: 'info',
  ANY: 'success',
};

const createMethodsFilterList = (): IMethodFilterItem[] => {
  const methods = HTTP_METHODS.map(item => ({
    label: item.name,
    value: item.id,
  }));

  return [
    {
      label: 'All',
      checkAll: true,
    },
    ...methods,
  ];
};

export interface IMcpToolNameRulesContext {
  resourceList: Ref<IMCPServerTool[]>
  toolNameRowData: Ref<ToolNameRowType>
  getToolNameLengthLimit: () => number
  getRemainingToolNameCharacters: () => number
}

export const createToolNameRules = (context: IMcpToolNameRulesContext) => ({
  tool_name: [
    {
      required: true,
      message: t('请输入工具名称'),
      trigger: 'blur',
    },
    {
      validator: (value: string) =>
        value?.length > 0 && value.length <= context.getToolNameLengthLimit(),
      message: () => `${t('MCP Server 名称 + 工具名称不得超过 64 字符')}, ${t('剩余可输入 {count} 字符', { count: context.getRemainingToolNameCharacters() })}`,
      trigger: 'change',
    },
    {
      validator: (value: string) => {
        const reg = /^[a-zA-Z0-9][a-zA-Z0-9\-._]*[a-zA-Z0-9]$/;
        return reg.test(value);
      },
      message: () => `${t('首尾字符：必须以字母或数字开头和结尾（a-z、A-Z、0-9）')}, ${t('中间字符：允许字母、数字、连字符（-）、下划线（_）、点号（.）')}`,
      trigger: 'blur',
    },
    {
      validator: (value: string) => {
        const trimValue = value.trim();
        if (!trimValue) return;

        const sameNameItems = context.resourceList.value?.filter((item: IMCPServerTool) => {
          return item.tool_name?.trim() === trimValue;
        }) || [];

        const currentEditRowId = context.toolNameRowData.value?.id;
        const filteredSameItems = currentEditRowId
          ? sameNameItems.filter((item: IMCPServerTool) => item.id !== currentEditRowId)
          : sameNameItems;

        return filteredSameItems.length === 0;
      },
      message: t('工具名称不可重复'),
      trigger: 'blur',
    },
  ],
});

export interface IMcpToolTableColumnsContext {
  getGatewayKind: () => number | undefined
  getIsProgrammableGateway: () => boolean
  getToolTable: () => IAgTableInstance<IMCPServerTool> | null | undefined
  isToolSelectionDisabled: (row: IMCPServerTool) => boolean
  getToolSelectionTip: (row: IMCPServerTool) => string
  requiresShorterToolName: (row: IMCPServerTool) => boolean
  handleToolNameClick: (row: IMCPServerTool) => void
  handleEditToolName: (row: IMCPServerTool) => void
  handleConfirmToolName: (row: IMCPServerTool) => void | Promise<void>
  handleCancelToolName: () => void
  toolNameRowData: Ref<ToolNameRowType>
  toolNameRef: Ref<(InstanceType<typeof Form> & IFormMethod) | undefined>
  toolNameInputRef: Ref<(InstanceType<typeof Input> & { focus: () => void }) | undefined>
  popoverConfirmRef: Ref<InstanceType<typeof PopConfirm> | undefined>
  toolNameRules: ReturnType<typeof createToolNameRules>
  getToolNameLengthLimit: () => number
  getRemainingToolNameCharacters: () => number
}

export const createToolTableColumns = (context: IMcpToolTableColumnsContext): ITableColumn<IMCPServerTool>[] => {
  const {
    getGatewayKind,
    getIsProgrammableGateway,
    getToolTable,
    isToolSelectionDisabled,
    getToolSelectionTip,
    requiresShorterToolName,
    handleToolNameClick,
    handleEditToolName,
    handleConfirmToolName,
    handleCancelToolName,
    toolNameRowData,
    toolNameRef,
    toolNameInputRef,
    popoverConfirmRef,
    toolNameRules,
    getToolNameLengthLimit,
    getRemainingToolNameCharacters,
  } = context;

  return [
    {
      title: t('资源名称'),
      colKey: 'name',
      cell: (_h, { row }) => {
        if (!row.name) {
          return '--';
        }

        return (
          <div class="flex items-center relative overflow-hidden">
            <div
              v-bk-tooltips={{
                placement: 'top',
                content: row.name ?? '',
                disabled: !row.isOverflow,
              }}
              class={[
                'truncate mr-4px',
                getGatewayKind() === 0
                  ? 'color-#3a84ff cursor-pointer'
                  : '',
                !row.has_openapi_schema && 'color-#979ba5!',
              ]}
              onMouseenter={(e: MouseEvent) => {
                getToolTable()?.handleCellEnter({
                  e,
                  row,
                });
              }}
              onMouseleave={() => {
                getToolTable()?.handleCellLeave({ row });
              }}
              onClick={() => {
                if (isToolSelectionDisabled(row) && !row.has_openapi_schema) return;

                handleToolNameClick(row);
              }}
            >
              {row.name}
            </div>

            {(isToolSelectionDisabled(row) && !row.has_openapi_schema) && (
              <Popover
                trigger="hover"
                placement="top"
                popoverDelay={300}
              >
                {{
                  default: () => (
                    <ag-icon
                      name="exclamation-circle-fill"
                      class="min-w-14px flex-shrink-0 color-#f59500 cursor-pointer"
                    />
                  ),
                  content: () => (
                    <div class="flex items-center">
                      <div>
                        { getToolSelectionTip(row) }
                      </div>
                      {!getIsProgrammableGateway() && (
                        <div
                          class="ml-16px color-#699df4 cursor-pointer"
                          onClick={() => handleToolNameClick(row)}
                        >
                          <ag-icon
                            name="jump"
                            color="#699df4"
                            class="mr-6px"
                          />
                          {t('去配置')}
                        </div>
                      )}
                    </div>
                  ),
                }}
              </Popover>
            )}
          </div>
        );
      },
    },
    {
      title: t('工具名称'),
      colKey: 'tool_name',
      cell: (_h, { row }) => {
        const toolName = row.tool_name ?? row.name;

        if (!toolName) {
          return '--';
        }

        return (
          // check-classes-ignore -- 供 CreateSlider 样式与行内编辑交互定位
          <div class="flex items-center relative overflow-hidden tool-name">
            <div
              v-bk-tooltips={{
                placement: 'top',
                content: toolName,
                disabled: !row.isOverflow,
              }}
              class={[
                'truncate mr-4px',
                { 'cursor-pointer': getGatewayKind() === 0 },
                { 'color-#979ba5': !row.has_openapi_schema },
              ]}
              onMouseenter={(e: MouseEvent) =>
                getToolTable()?.handleCellEnter({
                  e,
                  row,
                })}
              onMouseleave={() =>
                getToolTable()?.handleCellLeave({ row })}
            >
              { toolName }
            </div>
            { row.has_openapi_schema && (
              <div class="flex items-center">
                <PopConfirm
                  ref={popoverConfirmRef}
                  trigger={BK_POP_CONFIRM_MANUAL_TRIGGER}
                  width="400"
                  placement="right"
                  // @ts-expect-error bkui-vue PopConfirm 未声明 extCls
                  extCls="tool-name-popover"
                  arrow={false}
                  is-show={toolNameRowData.value.id === row.id && toolNameRowData.value.isShow}
                  onConfirm={() => handleConfirmToolName(row)}
                  onCancel={() => handleCancelToolName()}
                >
                  {{
                    default: () => (
                      <ag-icon
                        name="edit-line"
                        class="invisible cursor-pointer vertical-mid"
                        onClick={(e: MouseEvent) => {
                          e?.stopPropagation();
                          handleEditToolName(row);
                        }}
                      />
                    ),
                    content: () => (
                      <div class="w-full break-all">
                        <span class="text-16px color-#313238">
                          <span class="min-w-64px lh-24px">
                            {t('工具名称')}
                          </span>
                          <Divider
                            direction="vertical"
                            type="solid"
                          />
                          <span class="text-14px color-#979ba5 lh-22px">
                            { t('资源名称：{value}', { value: toolName }) }
                          </span>
                        </span>
                        <div class="mt-16px">
                          <Form
                            ref={toolNameRef}
                            form-type="vertical"
                            model={toolNameRowData.value}
                            rules={toolNameRules}
                          >
                            <Form.FormItem
                              label={t('工具名称')}
                              required={true}
                              property="tool_name"
                            >
                              <Input
                                v-model={toolNameRowData.value.tool_name}
                                ref={toolNameInputRef}
                                placeholder={t('请输入工具名称')}
                                maxlength={getToolNameLengthLimit()}
                                tooltipsOptions={{
                                  content: (
                                    <div>
                                      { t('MCP Server 名称 + 工具名称不得超过 64 字符') }
                                      ，
                                      { t('剩余可输入 {count} 字符', { count: getRemainingToolNameCharacters() }) }
                                      <br />
                                      { t('首尾字符：必须以字母或数字开头和结尾（a-z、A-Z、0-9）') }
                                      <br />
                                      { t('中间字符：允许字母、数字、连字符（-）、下划线（_）、点号（.）') }
                                    </div>
                                  ),
                                  placement: 'right',
                                  disabled: false,
                                  allowHtml: true,
                                } as Partial<IOptions>}
                              />
                            </Form.FormItem>
                          </Form>
                        </div>
                      </div>
                    ),
                  }}
                </PopConfirm>
                { requiresShorterToolName(row) && (
                  <Popover
                    trigger="hover"
                    placement="top"
                    popoverDelay={0}
                  >
                    {{
                      default: () => (
                        <ag-icon
                          name="exclamation-circle-fill"
                          class="ml-4px min-w-14px color-#f59500 cursor-pointer"
                        />
                      ),
                      content: () => (
                        <div>
                          <span class="font-400">
                            {t('MCP Server 名称 + 工具名称不得超过 64 字符，超限可能导致部分客户端调用失败。')}
                          </span>
                          <span class="font-700">
                            {t('请缩短工具名称。')}
                          </span>
                        </div>
                      ),
                    }}
                  </Popover>
                )}
              </div>
            )}
          </div>
        );
      },
    },
    {
      title: t('请求方法'),
      colKey: 'method',
      filter: {
        type: 'multiple',
        popupProps: {
          placement: 'bottom',
          attach: 'body',
        },
        showConfirmAndReset: true,
        resetValue: [],
        list: createMethodsFilterList(),
      },
      cell: (_h, { row }) => (
        <BkTag
          theme={METHOD_TAG_THEME_MAP[row.method as keyof typeof METHOD_TAG_THEME_MAP]}
        >
          {row.method}
        </BkTag>
      ),
    },
    {
      title: t('请求路径'),
      colKey: 'path',
      ellipsis: true,
    },
    {
      title: t('描述'),
      colKey: 'description',
      ellipsis: true,
    },
  ];
};

export interface IMcpPromptTableColumnsContext {
  getPromptTable: () => IAgTableInstance<IMCPServerPrompt> | null | undefined
}

export const createPromptTableColumns = (
  context: IMcpPromptTableColumnsContext,
): ITableColumn<IMCPServerPrompt>[] => [
  {
    title: t('Prompt 名称'),
    colKey: 'name',
    cell: (_h, { row }) => {
      if (!row.name) {
        return '--';
      }

      return (
        <div class="flex">
          <div
            v-bk-tooltips={{
              content: row.name ?? '',
              placement: 'top',
              disabled: !row.isOverflow,
              extCls: 'max-w-480px',
            }}
            // check-classes-ignore -- 供 CreateSlider 样式定位
            class="truncate color-#4d4f56 mr-4px prompt-name"
            onMouseenter={(e: MouseEvent) =>
              context.getPromptTable()?.handleCellEnter({
                e,
                row,
              })}
            onMouseleave={() =>
              context.getPromptTable()?.handleCellLeave({ row })}
          >
            { row.name }
          </div>
          <bk-tag theme={row.is_public ? 'success' : 'warning'}>
            { row.is_public ? t('公开') : t('私有') }
          </bk-tag>
          {row.is_no_perm && (
            <bk-tag
              class="ml-4px"
            >
              { t('无权限') }
            </bk-tag>
          )}
        </div>
      );
    },
  },
];

export const createPrivatePromptColumns = (): ITableColumn<IMCPServerPrompt>[] => [
  {
    title: 'Prompt',
    colKey: 'name',
    ellipsis: true,
    cell: (_h, { row }) => {
      return row.name || '--';
    },
  },
];
