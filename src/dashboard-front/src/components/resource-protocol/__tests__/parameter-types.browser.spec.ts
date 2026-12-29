/* eslint-disable vue/one-component-per-file -- Browser tests use isolated component hosts. */
import { defineComponent, h, nextTick, ref } from 'vue';
import { Alert, Checkbox, OverflowTitle, Switcher, Tab } from 'bkui-vue';
import { describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import {
  SCHEMA_MIN_NAME_CONTENT_WIDTH,
  getSchemaNameColumnMinWidth,
} from '../schema-fields';
import RequestParams from '../request-params/Index.vue';
import ResponseParams from '../response-params/Index.vue';
import ScalarParameterTable from '../request-params/components/ScalarParameterTable.vue';
import { openApiSchemaToState, requestParamsStateToValue } from '../request-params/utils';

const components = {
  BkAlert: Alert,
  BkCheckbox: Checkbox,
  BkOverflowTitle: OverflowTitle,
  BkSwitcher: Switcher,
  BkTab: Tab,
  BkTabPanel: Tab.TabPanel,
};

describe('parameter editor browser behavior', () => {
  it('selects integer in a query parameter and saves it after editing its default', async () => {
    const state = openApiSchemaToState({
      parameters: [{
        in: 'query',
        name: 'page',
        schema: { type: 'string' },
      }],
    });
    const rows = ref(state.parameters.query);
    const { screen } = await renderWithApp(defineComponent({
      setup: () => () => h(ScalarParameterTable, {
        'modelValue': rows.value,
        'onUpdate:modelValue': (value) => {
          rows.value = value;
        },
        'location': 'query',
      }),
    }), { global: { components } });
    const typeSelect = screen.container.querySelector<HTMLElement>('.type-column .bk-select')!;
    typeSelect.click();
    await vi.waitFor(() => expect([...document.querySelectorAll('.bk-select-option')].some(option => option.textContent?.trim() === 'integer')).toBe(true));
    [...document.querySelectorAll<HTMLElement>('.bk-select-option')].find(option => option.textContent?.trim() === 'integer')!.click();
    await nextTick();
    const input = screen.container.querySelector<HTMLInputElement>('.default-column input')!;
    input.value = '12';
    input.dispatchEvent(new Event('input', { bubbles: true }));
    await nextTick();
    expect(requestParamsStateToValue({
      ...state,
      parameters: {
        ...state.parameters,
        query: rows.value,
      },
    }).parameters[0].schema)
      .toEqual({
        type: 'integer',
        default: 12,
      });
  });

  it('loads, saves, reopens, and clones nested integer and complex schemas in the real editors', async () => {
    const schema = {
      type: 'object' as const,
      required: ['id'],
      properties: {
        id: { type: 'integer' as const },
        values: {
          type: 'array' as const,
          items: { type: 'integer' as const },
        },
        optional: { type: ['integer', 'null'] as ('integer' | 'null')[] },
        anything: true,
      },
    };
    const detail = ref<{ schema: import('../request-params/types').IOpenApiOperationSchema & import('../response-params/types').IOpenApiOperationSchema }>({
      schema: {
        parameters: [{
          in: 'query',
          name: 'filter',
          schema: {
            type: 'object' as const,
            properties: { id: { type: 'integer' as const } },
          },
        }],
        requestBody: { content: { 'application/json': { schema } } },
        responses: {
          200: {
            description: 'success',
            content: { 'application/json': { schema } },
          },
        },
      },
    });
    const request = ref<InstanceType<typeof RequestParams>>();
    const response = ref<InstanceType<typeof ResponseParams>>();
    const { screen } = await renderWithApp(defineComponent({
      setup: () => () => h('div', [
        h(RequestParams, {
          ref: request,
          detail: detail.value,
        }),
        h(ResponseParams, {
          ref: response,
          detail: detail.value,
        }),
      ]),
    }), { global: { components } });
    await vi.waitFor(() => expect([...screen.container.querySelectorAll<HTMLInputElement>('.type-column input')]
      .some(input => input.value === 'integer | null')).toBe(true));
    const savedRequest = await request.value!.getValue();
    const savedResponse = await response.value!.getValue();
    expect(savedRequest.requestBody).toMatchObject(detail.value.schema.requestBody!);
    expect(savedResponse).toEqual(detail.value.schema.responses);
    detail.value = {
      schema: {
        parameters: savedRequest.parameters,
        requestBody: savedRequest.requestBody!,
        responses: savedResponse,
      },
    };
    await nextTick();
    expect(await response.value!.getValue()).toEqual(savedResponse);
    expect((await request.value!.getValue()).requestBody).toEqual(savedRequest.requestBody);
  });

  it('shows visible error border and suffix icon inside scroll containers when required names are empty', async () => {
    const detail = {
      schema: {
        parameters: [{
          in: 'query',
          name: '',
          schema: { type: 'string' as const },
        }],
        requestBody: {
          content: {
            'application/json': {
              schema: {
                type: 'object' as const,
                properties: {},
              },
            },
          },
        },
        responses: {
          200: {
            description: 'ok',
            content: {
              'application/json': {
                schema: {
                  type: 'object' as const,
                  properties: {},
                },
              },
            },
          },
        },
      },
    };
    const request = ref<InstanceType<typeof RequestParams>>();
    const response = ref<InstanceType<typeof ResponseParams>>();
    const { screen } = await renderWithApp(defineComponent({
      setup: () => () => h('div', [
        h(RequestParams, {
          ref: request,
          detail,
        }),
        h(ResponseParams, {
          ref: response,
          detail,
        }),
      ]),
    }), { global: { components } });

    // 给响应对象追加一个空字段名以触发响应表校验错误。
    screen.container.querySelector<HTMLElement>('.response-parameter-table .add-row button')!.click();
    await nextTick();

    await expect(request.value!.getValue()).rejects.toThrow('invalid request params');
    await expect(response.value!.getValue()).rejects.toThrow('invalid response params');
    await nextTick();

    const checkVisibleError = async (scrollEl: HTMLElement) => {
      const errorInput = scrollEl.querySelector<HTMLElement>('.bk-input.is-error');
      expect(errorInput).not.toBeNull();
      const errorWrapper = errorInput!.querySelector<HTMLElement>('.field-error-icon-wrapper');
      const errorIcon = errorInput!.querySelector<HTMLElement>('.field-error-icon');
      expect(errorWrapper).not.toBeNull();
      expect(errorIcon).not.toBeNull();
      // BkInput 内置 0.3s 边框过渡动画，等待红框过渡稳定后再断言最终颜色。
      await vi.waitFor(() => {
        const inputStyle = getComputedStyle(errorInput!);
        expect(inputStyle.borderTopColor).toBe('rgb(234, 54, 54)');
        expect(inputStyle.borderBottomColor).toBe('rgb(234, 54, 54)');
        expect(inputStyle.borderLeftColor).toBe('rgb(234, 54, 54)');
        expect(inputStyle.borderRightColor).toBe('rgb(234, 54, 54)');
      });
      expect(getComputedStyle(errorIcon!).color).toBe('rgb(234, 54, 54)');
      const scrollRect = scrollEl.getBoundingClientRect();
      const inputRect = errorInput!.getBoundingClientRect();
      const wrapperRect = errorWrapper!.getBoundingClientRect();
      expect(inputRect.height).toBeGreaterThanOrEqual(30);
      expect(wrapperRect.width).toBeGreaterThan(0);
      expect(wrapperRect.height).toBeGreaterThan(0);
      expect(inputRect.top).toBeGreaterThanOrEqual(scrollRect.top - 1);
      expect(inputRect.bottom).toBeLessThanOrEqual(scrollRect.bottom + 1);
      expect(wrapperRect.top).toBeGreaterThanOrEqual(scrollRect.top - 1);
      expect(wrapperRect.bottom).toBeLessThanOrEqual(scrollRect.bottom + 1);
      expect(wrapperRect.right).toBeLessThanOrEqual(inputRect.right + 1);
    };

    const activeScalarScroll = [...screen.container.querySelectorAll<HTMLElement>('.scalar-parameter-table__scroll')]
      .find(el => el.querySelector('.bk-input.is-error'))!;
    expect(activeScalarScroll).toBeDefined();
    await checkVisibleError(activeScalarScroll);
    await checkVisibleError(screen.container.querySelector<HTMLElement>('.response-parameter-table__scroll')!);

    // 填好 Query 参数名后，再给 Body 对象新增一个空字段并校验 Body 表格红框与图标可见。
    const queryInput = activeScalarScroll.querySelector<HTMLInputElement>('input')!;
    queryInput.value = 'keyword';
    queryInput.dispatchEvent(new Event('input', { bubbles: true }));
    await nextTick();
    screen.container.querySelector<HTMLElement>('.body-parameter-table .add-row button')!.click();
    await nextTick();
    await expect(request.value!.getValue()).rejects.toThrow('invalid request params');
    await nextTick();
    await checkVisibleError(screen.container.querySelector<HTMLElement>('.body-parameter-table__scroll')!);
  });

  it('深层嵌套在窄容器只读态下动态扩宽名称列，字段名、默认值与说明列均单行省略不重叠', async () => {
    // 构造 6 层深度（root=0 -> results=1 -> items=2 -> gateway=3 -> maintainers=4 -> items=5 -> 字段=6）
    const deepNestedSchema = {
      type: 'object' as const,
      properties: {
        results: {
          type: 'array' as const,
          items: {
            type: 'object' as const,
            properties: {
              oauth2_personal_client_enabled: {
                type: 'boolean' as const,
                default: true,
                description: '是否开启 OAuth2 个人客户端模式，用于验证长说明在只读态下单行截断而不换行撑高行高',
              },
              oauth2_public_client_enabled: {
                type: 'boolean' as const,
                default: false,
                description: '是否开启 OAuth2 公开客户端模式',
              },
              super_long_nested_business_configuration_feature_toggle_enabled_flag: {
                type: 'string' as const,
                default: 'very_long_default_configuration_value_for_single_line_ellipsis_verification',
                description: '超长字段名与超长默认值的单行省略兜底校验',
              },
              gateway: {
                type: 'object' as const,
                properties: {
                  is_official: {
                    type: 'boolean' as const,
                    description: '是否为官方网关',
                  },
                  maintainers: {
                    type: 'array' as const,
                    description: '网关管理员',
                    items: {
                      type: 'object' as const,
                      properties: {
                        deep_nested_member_display_name: {
                          type: 'string' as const,
                          description: '深层成员展示名称',
                        },
                      },
                    },
                  },
                },
              },
            },
          },
        },
      },
    };
    const detail = {
      schema: {
        requestBody: { content: { 'application/json': { schema: deepNestedSchema } } },
        responses: {
          200: {
            description: 'ok',
            content: { 'application/json': { schema: deepNestedSchema } },
          },
        },
      },
    };

    // 模拟 MCP 市场详情页窄容器（560px）
    const { screen } = await renderWithApp(defineComponent({
      setup: () => () => h('div', { style: 'width: 560px' }, [
        h(RequestParams, {
          detail,
          readonly: true,
        }),
        h(ResponseParams, {
          detail,
          readonly: true,
        }),
      ]),
    }), { global: { components } });

    await nextTick();
    const expectedMinNameColWidth = getSchemaNameColumnMinWidth(6, 260);

    const assertReadonlyTable = (selector: string) => {
      const tableWrapper = screen.container.querySelector<HTMLElement>(selector)!;
      const scrollEl = tableWrapper.querySelector<HTMLElement>(`${selector}__scroll`)!;
      const nameHeader = tableWrapper.querySelector<HTMLElement>('th.name-column')!;
      const nameTexts = [...tableWrapper.querySelectorAll<HTMLElement>('.field-name__text .text-ov')];

      expect(nameTexts.length).toBeGreaterThanOrEqual(8);
      // 名称列随最大深度动态扩宽，且窄容器通过横向滚动承载而非挤压列宽
      expect(nameHeader.getBoundingClientRect().width).toBeGreaterThanOrEqual(expectedMinNameColWidth - 1);
      expect(scrollEl.scrollWidth).toBeGreaterThan(scrollEl.clientWidth);

      // 所有名称文本严格单行省略，不折行、不溢出所在单元格且与相邻行互不重叠
      const rowRects: DOMRect[] = [];
      nameTexts.forEach((textEl) => {
        const style = getComputedStyle(textEl);
        const textRect = textEl.getBoundingClientRect();
        const cellRect = textEl.closest('td')!.getBoundingClientRect();
        expect(style.whiteSpace).toBe('nowrap');
        expect(style.textOverflow).toBe('ellipsis');
        expect(textRect.height).toBeLessThanOrEqual(24);
        expect(textRect.top).toBeGreaterThanOrEqual(cellRect.top - 1);
        expect(textRect.bottom).toBeLessThanOrEqual(cellRect.bottom + 1);
        rowRects.push(textRect);
      });
      for (let i = 1; i < rowRects.length; i += 1) {
        expect(rowRects[i].top).toBeGreaterThanOrEqual(rowRects[i - 1].bottom - 1);
      }

      // 默认值列（Body）与说明列（Body + Response）的只读文本也保持单行省略
      const overflowCells = [...tableWrapper.querySelectorAll<HTMLElement>('.readonly-value .text-ov')];
      expect(overflowCells.length).toBeGreaterThan(0);
      overflowCells.forEach((textEl) => {
        const style = getComputedStyle(textEl);
        expect(style.whiteSpace).toBe('nowrap');
        expect(style.textOverflow).toBe('ellipsis');
        expect(textEl.getBoundingClientRect().height).toBeLessThanOrEqual(24);
      });
    };

    assertReadonlyTable('.body-parameter-table');
    assertReadonlyTable('.response-parameter-table');
  });

  it('深层嵌套在编辑态下保留名称输入框可用宽度，且新增更深子节点时同步扩宽名称列', async () => {
    const editableDeepSchema = {
      type: 'object' as const,
      properties: {
        results: {
          type: 'array' as const,
          items: {
            type: 'object' as const,
            properties: {
              gateway: {
                type: 'object' as const,
                properties: {
                  maintainers: {
                    type: 'array' as const,
                    items: {
                      type: 'object' as const,
                      properties: {
                        deep_nested_member_display_name: {
                          type: 'object' as const,
                          description: '深层成员对象',
                          properties: {},
                        },
                      },
                    },
                  },
                },
              },
            },
          },
        },
      },
    };
    const editableDetail = {
      schema: {
        requestBody: { content: { 'application/json': { schema: editableDeepSchema } } },
        responses: {
          200: {
            description: 'ok',
            content: { 'application/json': { schema: editableDeepSchema } },
          },
        },
      },
    };
    const { screen } = await renderWithApp(defineComponent({
      setup: () => () => h('div', { style: 'width: 760px' }, [
        h(RequestParams, { detail: editableDetail }),
        h(ResponseParams, { detail: editableDetail }),
      ]),
    }), { global: { components } });

    // 切换到 Body 页签以便测量真实渲染尺寸
    const bodyTab = [...screen.container.querySelectorAll<HTMLElement>('.bk-tab-header-item')]
      .find(tab => tab.textContent?.includes('Body'))!;
    bodyTab.click();
    await nextTick();

    const expectedDepth6Width = getSchemaNameColumnMinWidth(6, 260);
    const expectedDepth7Width = getSchemaNameColumnMinWidth(7, 260);

    const assertEditableTable = async (selector: string) => {
      const tableWrapper = screen.container.querySelector<HTMLElement>(selector)!;
      const nameHeader = tableWrapper.querySelector<HTMLElement>('th.name-column')!;
      expect(nameHeader.getBoundingClientRect().width).toBeGreaterThanOrEqual(expectedDepth6Width - 1);

      const inputs = [...tableWrapper.querySelectorAll<HTMLInputElement>('.field-name__editor input')];
      const deepInput = inputs.find(input => input.value === 'deep_nested_member_display_name')!;
      expect(deepInput).toBeDefined();
      expect(deepInput.closest<HTMLElement>('.field-name__editor')!.getBoundingClientRect().width)
        .toBeGreaterThanOrEqual(SCHEMA_MIN_NAME_CONTENT_WIDTH - 1);

      const arrayItemTexts = [...tableWrapper.querySelectorAll<HTMLElement>('tr.is-array-item .field-name__text .text-ov')];
      expect(arrayItemTexts.length).toBeGreaterThanOrEqual(2);
      arrayItemTexts.forEach((textEl) => {
        expect(getComputedStyle(textEl).whiteSpace).toBe('nowrap');
        expect(textEl.getBoundingClientRect().height).toBeLessThanOrEqual(24);
      });

      // 给第 6 层对象字段新增第 7 层子字段，名称列宽度应实时扩展且新输入框保有足够宽度
      const deepRow = deepInput.closest('tr')!;
      const addChildBtn = deepRow.querySelector<HTMLElement>('.icon-ag-plus-circle-shape')!.closest<HTMLElement>('button')!;
      addChildBtn.click();
      await nextTick();

      expect(tableWrapper.querySelectorAll('tbody tr').length).toBe(8);
      expect(nameHeader.getBoundingClientRect().width).toBeGreaterThanOrEqual(expectedDepth7Width - 1);
      const newestEditor = tableWrapper.querySelectorAll<HTMLElement>('.field-name__editor');
      expect(newestEditor[newestEditor.length - 1].getBoundingClientRect().width)
        .toBeGreaterThanOrEqual(SCHEMA_MIN_NAME_CONTENT_WIDTH - 1);
    };

    await assertEditableTable('.body-parameter-table');
    await assertEditableTable('.response-parameter-table');
  });
});
