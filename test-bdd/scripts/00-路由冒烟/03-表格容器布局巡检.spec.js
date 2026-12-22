// @generated from: test-bdd/cases/00-路由冒烟/03-表格容器布局巡检.md
// @generated-date: 2026-12-09
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, getGatewayId } = require('../../runtime/helpers');

const TOTAL_MOCK_ROWS = 40;
const BASE_ORIGIN = BASE_URL.replace(/\/$/, '');

// 对齐桌面端标准视口（与 vitest.config.ts 一致），确保上方摘要卡片与筛选栏不会把可用高度压缩到 200px 下限以下。
test.use({ viewport: { width: 1280, height: 920 } });

const FALLBACK_TEMPLATES = {
  mcpPermissionApply: {
    id: 900001,
    bk_app_code: 'bdd-layout-app',
    applied_by: 'admin',
    applied_time: '2026-01-01 00:00:00',
    created_time: '2026-01-01 00:00:00',
    status: 'pending',
    itsm_ticket_id: '',
    itsm_ticket_url: '',
    mcp_server: {
      id: 900001,
      name: 'bdd-layout-mcp',
      title: 'BDD Layout MCP',
    },
  },
  releaseHistory: {
    id: 900001,
    stage: { id: 1, name: 'prod' },
    resource_version_display: '1.0.0',
    source: 'version_publish',
    status: 'success',
    created_by: 'admin',
    created_time: '2026-01-01 00:00:00',
    duration: 1,
    data_plane: { id: 1, name: 'default' },
  },
  auditLog: {
    event_id: 'bdd-audit-event-900001',
    op_type: 'create',
    op_object_type: 'resource',
    op_object: 'bdd_layout_resource',
    op_status: 'success',
    username: 'admin',
    op_time: '2026-01-01 00:00:00',
    comment: 'bdd layout check',
  },
};

// 基于真实后端返回的首条记录（为空时使用结构兜底）克隆放大至固定条数，避免 DTO 字段漂移且不写入后端数据。
function expandRows(seedItems, fallbackTemplate, count = TOTAL_MOCK_ROWS) {
  const template = (Array.isArray(seedItems) && seedItems.length > 0)
    ? seedItems[0]
    : fallbackTemplate;
  if (!template) {
    return [];
  }

  return Array.from({ length: count }, (_, idx) => {
    const cloned = structuredClone(template);
    const seq = idx + 1;
    if (typeof cloned.id === 'number') {
      cloned.id = 900000 + seq;
    } else if (typeof cloned.id === 'string') {
      cloned.id = `${cloned.id}-${seq}`;
    }
    if (typeof cloned.event_id === 'string') {
      cloned.event_id = `bdd-layout-event-${seq}`;
    }
    if (typeof cloned.name === 'string') {
      cloned.name = `${cloned.name}_${seq}`;
    }
    if (typeof cloned.path === 'string') {
      cloned.path = `/bdd-layout-${seq}${cloned.path.startsWith('/') ? cloned.path : `/${cloned.path}`}`;
    }
    if (typeof cloned.version === 'string') {
      cloned.version = `1.0.${seq}`;
    }
    if (typeof cloned.bk_app_code === 'string') {
      cloned.bk_app_code = `bdd-layout-app-${seq}`;
    }
    return cloned;
  });
}

// 拦截标准分页接口 { data: { count, results } }，放大总条数并按请求分页参数切片返回。
async function interceptPaginatedList(page, pathRegex, fallbackTemplate = null) {
  await page.route((url) => pathRegex.test(url.pathname), async (route) => {
    if (route.request().method() !== 'GET') {
      return route.continue();
    }
    const response = await route.fetch();
    if (!response.ok()) {
      return route.fulfill({ response });
    }
    const body = await response.json().catch(() => null);
    if (!body || !body.data || !Array.isArray(body.data.results)) {
      return route.fulfill({ response });
    }
    const expanded = expandRows(body.data.results, fallbackTemplate);
    if (!expanded.length) {
      return route.fulfill({ response });
    }
    const reqUrl = new URL(route.request().url());
    const offset = Math.max(0, Number(reqUrl.searchParams.get('offset')) || 0);
    const rawLimit = Number(reqUrl.searchParams.get('limit'));
    const limit = Number.isFinite(rawLimit) && rawLimit > 0 ? Math.min(100, rawLimit) : 20;

    return route.fulfill({
      response,
      json: {
        ...body,
        data: {
          ...body.data,
          count: expanded.length,
          results: expanded.slice(offset, offset + limit),
        },
      },
    });
  });
}

// 拦截版本详情接口 { data: { resources: [...] } }，将已发布资源列表放大至 40 条以触发本地分页与自适应限高。
async function interceptVersionResources(page, gatewayId) {
  const pathRegex = new RegExp(`/gateways/${gatewayId}/resource-versions/\\d+/?$`);
  await page.route((url) => pathRegex.test(url.pathname), async (route) => {
    if (route.request().method() !== 'GET') {
      return route.continue();
    }
    const response = await route.fetch();
    if (!response.ok()) {
      return route.fulfill({ response });
    }
    const body = await response.json().catch(() => null);
    if (!body || !body.data || !Array.isArray(body.data.resources) || body.data.resources.length === 0) {
      return route.fulfill({ response });
    }
    const expanded = expandRows(body.data.resources, null);
    return route.fulfill({
      response,
      json: {
        ...body,
        data: {
          ...body.data,
          resources: expanded,
        },
      },
    });
  });
}

// 统一检查当前可见 AgTable：
// 1. 已渲染多行数据且内容区应用了自适应 max-height（>= 200px）；
// 2. 表格到 .content-view 之间的主滚动容器 / 视口裁切容器不出现多余纵向溢出（scrollHeight <= clientHeight）。
async function assertTableLayoutFitsViewport(page, label, table = page.locator('.primary-table-wrapper.t-table:visible').first()) {
  await expect(page.locator('.bk-loading-mask:visible')).toHaveCount(0, { timeout: 15000 });

  await expect.poll(async () => {
    return await table.evaluate((table) => {
      const contentEl = table.querySelector('.t-table__content');
      const rows = [...table.querySelectorAll('tbody tr')].filter(
        (tr) => tr.getBoundingClientRect().height > 0 && !tr.textContent.includes('暂无数据'),
      );
      const maxHeight = contentEl ? parseFloat(contentEl.style.maxHeight) : NaN;
      if (!contentEl || !Number.isFinite(maxHeight) || maxHeight < 200) {
        return {
          ready: false,
          reason: 'auto-height-not-applied',
          maxHeight: contentEl ? contentEl.style.maxHeight : null,
          renderedRows: rows.length,
        };
      }
      if (rows.length < 3) {
        return {
          ready: false,
          reason: 'insufficient-rows',
          maxHeight,
          renderedRows: rows.length,
        };
      }

      const checkedContainers = [];
      const overflowContainers = [];
      let current = table.parentElement;
      while (current && current !== document.body && current !== document.documentElement) {
        const style = getComputedStyle(current);
        const isMainWrapper = current.classList.contains('default-header-view')
          || current.classList.contains('custom-header-view');
        const isVerticalScroller = style.overflowY === 'auto'
          || style.overflowY === 'scroll'
          || style.overflowY === 'overlay';

        if (isMainWrapper || isVerticalScroller) {
          const info = {
            tag: current.tagName.toLowerCase(),
            className: typeof current.className === 'string' ? current.className : '',
            overflowY: style.overflowY,
            scrollHeight: current.scrollHeight,
            clientHeight: current.clientHeight,
            overflowPx: current.scrollHeight - current.clientHeight,
          };
          checkedContainers.push(info);
          if (info.overflowPx > 0) {
            overflowContainers.push(info);
          }
          if (isMainWrapper) {
            break;
          }
        }
        current = current.parentElement;
      }

      return {
        ready: checkedContainers.length > 0 && overflowContainers.length === 0,
        maxHeight,
        renderedRows: rows.length,
        checkedContainers,
        overflowContainers,
      };
    }, undefined, { timeout: 1000 }).catch(error => {
      if (error.name !== 'TimeoutError') throw error;
      return { ready: false, reason: 'table-not-visible' };
    });
  }, {
    timeout: 15000,
    message: `[${label}] AgTable 应启用自适应限高且不撑出外层容器纵向滚动条/裁切`,
  }).toMatchObject({
    ready: true,
    overflowContainers: [],
  });
}

async function openGatewayRoute(page, routePath) {
  const fullPath = `/${getGatewayId()}/${routePath}`;
  const response = await page.goto(`${BASE_ORIGIN}${fullPath}`, { waitUntil: 'domcontentloaded' });
  expect(response.status(), `Document ${fullPath}`).toBe(200);
  await expect.poll(() => new URL(page.url()).pathname).toBe(fullPath);
  await page.locator('.content-view').waitFor({ timeout: 15000 });
}

test.describe('功能: 全站路由冒烟 - AgTable 容器底部留白与外层无滚动条巡检', () => {
  test('场景: 环境概览详情页资源信息表无外层滚动条', async ({ page }) => {
    const gatewayId = getGatewayId();
    await interceptVersionResources(page, gatewayId);
    await openGatewayRoute(page, 'stage/overview');

    const detailModeBtn = page.locator('.model-type .item').filter({ hasText: '详情模式' }).first();
    await expect(detailModeBtn).toBeVisible({ timeout: 15000 });
    await detailModeBtn.click();

    const resources = page.locator('.primary-table-wrapper.t-table').filter({
      has: page.getByRole('columnheader', { name: '前端请求路径', exact: true }),
    });
    await expect(resources).toBeVisible({ timeout: 15000 });
    await assertTableLayoutFitsViewport(page, '环境概览-详情模式-资源信息', resources);
  });

  test('场景: MCP权限页多层嵌套容器表格无外层滚动条', async ({ page }) => {
    const gatewayId = getGatewayId();
    await interceptPaginatedList(
      page,
      new RegExp(`/gateways/${gatewayId}/mcp-servers/-/permissions/app-permission-apply/?$`),
      FALLBACK_TEMPLATES.mcpPermissionApply,
    );
    await openGatewayRoute(page, 'mcp/permission');
    await assertTableLayoutFitsViewport(page, 'MCP权限管理');
  });

  test('场景: 发布记录页表格无外层滚动条', async ({ page }) => {
    const gatewayId = getGatewayId();
    await interceptPaginatedList(
      page,
      new RegExp(`/gateways/${gatewayId}/releases/histories/?$`),
      FALLBACK_TEMPLATES.releaseHistory,
    );
    await openGatewayRoute(page, 'stage/release-record');
    await assertTableLayoutFitsViewport(page, '发布记录');
  });

  test('场景: 资源配置页表格无外层滚动条', async ({ page }) => {
    const gatewayId = getGatewayId();
    await interceptPaginatedList(page, new RegExp(`/gateways/${gatewayId}/resources/?$`));
    await openGatewayRoute(page, 'resource/setting');
    await assertTableLayoutFitsViewport(page, '资源配置');
  });

  test('场景: 资源版本页表格无外层滚动条', async ({ page }) => {
    const gatewayId = getGatewayId();
    await interceptPaginatedList(page, new RegExp(`/gateways/${gatewayId}/resource-versions/?$`));
    await openGatewayRoute(page, 'resource/version');
    await assertTableLayoutFitsViewport(page, '资源版本');
  });

  test('场景: 后端服务页表格无外层溢出裁切', async ({ page }) => {
    const gatewayId = getGatewayId();
    await interceptPaginatedList(page, new RegExp(`/gateways/${gatewayId}/backends/?$`));
    await openGatewayRoute(page, 'backend');
    await assertTableLayoutFitsViewport(page, '后端服务');
  });

  test('场景: 操作记录页表格无外层溢出裁切', async ({ page }) => {
    const gatewayId = getGatewayId();
    await interceptPaginatedList(
      page,
      new RegExp(`/gateways/${gatewayId}/audits/logs/?$`),
      FALLBACK_TEMPLATES.auditLog,
    );
    await openGatewayRoute(page, 'audit');
    await assertTableLayoutFitsViewport(page, '操作记录');
  });
});
