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

import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ITraceLog } from '@/types/observability';

const {
  getFeatureFlagsMock,
  getPlatformConfigMock,
  getStageListMock,
  setDocumentTitleMock,
  setShortcutIconMock,
} = vi.hoisted(() => ({
  getFeatureFlagsMock: vi.fn(),
  getPlatformConfigMock: vi.fn(),
  getStageListMock: vi.fn(),
  setDocumentTitleMock: vi.fn(),
  setShortcutIconMock: vi.fn(),
}));

vi.mock('@/services/source/platform/setting', () => ({ getFeatureFlags: getFeatureFlagsMock }));
vi.mock('@/services/source/gateway/stage', () => ({
  getStageDetail: vi.fn(),
  getStageList: getStageListMock,
}));
vi.mock('@blueking/platform-config', () => ({
  getI18nValue: (config: Record<string, string>, key: string) => config[key] ?? '',
  getPlatformConfig: getPlatformConfigMock,
  setDocumentTitle: setDocumentTitleMock,
  setShortcutIcon: setShortcutIconMock,
}));

import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { usePlatformConfig } from '@/stores/usePlatformConfig';
import { useStage } from '@/stores/useStage';
import { useTrace } from '@/stores/useTrace';

describe('stores/useFeatureFlag', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    getFeatureFlagsMock.mockReset();
  });

  it('正确拉取功能开关并通过 getters 暴露多租户、AI、路由冲突检测与通知栏状态', async () => {
    const store = useFeatureFlag();
    expect(store.isTenantMode).toBe(false);
    expect(store.isEnableDisplayName).toBe(false);
    expect(store.isAIEnabled).toBe(false);
    expect(store.isEnabledNotice).toBe(false);
    expect(store.isEnablePathConflictCheck).toBe(false);

    getFeatureFlagsMock.mockResolvedValueOnce({
      ...store.flags,
      ENABLE_MULTI_TENANT_MODE: true,
      ENABLE_DISPLAY_NAME_RENDER: true,
      ENABLE_AI_COMPLETION: true,
      ENABLE_RESOURCE_PATH_CONFLICT_CHECK: true,
    });

    await store.fetchFlags();
    expect(getFeatureFlagsMock).toHaveBeenCalledWith({
      limit: 10000,
      offset: 0,
    });
    expect(store.isTenantMode).toBe(true);
    expect(store.isEnableDisplayName).toBe(true);
    expect(store.isAIEnabled).toBe(true);
    expect(store.isEnablePathConflictCheck).toBe(true);

    store.setNoticeAlert(true);
    expect(store.isEnabledNotice).toBe(true);
  });

  it('ENABLE_SKILL 以后端下发为准，不再被前端强制开启', async () => {
    const store = useFeatureFlag();
    expect(store.flags.ENABLE_SKILL).toBe(false);

    getFeatureFlagsMock.mockResolvedValueOnce({
      ...store.flags,
      ENABLE_SKILL: true,
    });
    await store.fetchFlags();
    expect(store.flags.ENABLE_SKILL).toBe(true);

    getFeatureFlagsMock.mockResolvedValueOnce({
      ...store.flags,
      ENABLE_SKILL: false,
    });
    await store.fetchFlags();
    expect(store.flags.ENABLE_SKILL).toBe(false);
  });

  it('isEnableEsbApiDoc 仅在开启 MENU_ITEM_ESB_API_DOC 且非多租户模式时为 true', async () => {
    const store = useFeatureFlag();
    expect(store.flags.MENU_ITEM_ESB_API_DOC).toBe(false);
    expect(store.isEnableEsbApiDoc).toBe(false);

    getFeatureFlagsMock.mockResolvedValueOnce({
      ...store.flags,
      MENU_ITEM_ESB_API_DOC: true,
      ENABLE_MULTI_TENANT_MODE: false,
    });
    await store.fetchFlags();
    expect(store.isEnableEsbApiDoc).toBe(true);

    getFeatureFlagsMock.mockResolvedValueOnce({
      ...store.flags,
      MENU_ITEM_ESB_API_DOC: true,
      ENABLE_MULTI_TENANT_MODE: true,
    });
    await store.fetchFlags();
    expect(store.isEnableEsbApiDoc).toBe(false);

    getFeatureFlagsMock.mockResolvedValueOnce({
      ...store.flags,
      MENU_ITEM_ESB_API_DOC: false,
      ENABLE_MULTI_TENANT_MODE: false,
    });
    await store.fetchFlags();
    expect(store.isEnableEsbApiDoc).toBe(false);
  });

  it('ensureLoaded 合并并发请求，只向服务端拉取一次', async () => {
    const store = useFeatureFlag();
    getFeatureFlagsMock.mockImplementationOnce(() => new Promise((resolve) => {
      setTimeout(() => resolve({
        ...store.flags,
        ENABLE_SKILL: true,
      }), 10);
    }));

    await Promise.all([store.ensureLoaded(), store.ensureLoaded()]);

    expect(getFeatureFlagsMock).toHaveBeenCalledTimes(1);
    expect(store.flagsLoaded).toBe(true);
    expect(store.flags.ENABLE_SKILL).toBe(true);
  });

  it('ensureLoaded 失败时沿用默认值并标记已加载，避免每次导航重复重试', async () => {
    const store = useFeatureFlag();
    getFeatureFlagsMock.mockRejectedValueOnce(new Error('network error'));

    await store.ensureLoaded();

    expect(store.flagsLoaded).toBe(true);
    expect(store.flags.ENABLE_SKILL).toBe(false);

    // 已标记加载完成，再次调用不会再发请求
    await store.ensureLoaded();
    expect(getFeatureFlagsMock).toHaveBeenCalledTimes(1);
  });
});

describe('stores/usePlatformConfig', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    getPlatformConfigMock.mockReset();
    setDocumentTitleMock.mockReset();
    setShortcutIconMock.mockReset();
  });

  it('失败时清理在途缓存允许后续重试，成功后复用同一次结果', async () => {
    const store = usePlatformConfig();
    getPlatformConfigMock.mockRejectedValueOnce(new Error('load failed'));

    await expect(store.fetchConfig()).rejects.toThrow('load failed');

    getPlatformConfigMock.mockResolvedValueOnce({
      name: 'API Gateway',
      favicon: 'https://example.com/favicon.ico',
      footerInfoHTML: '<span>footer</span>',
      footerCopyrightContent: 'Copyright',
    });

    const [first, second] = await Promise.all([store.fetchConfig(), store.fetchConfig()]);
    expect(first).toBe(second);
    expect(getPlatformConfigMock).toHaveBeenCalledTimes(2);
    expect(store.footerInfoHTML).toBe('<span>footer</span>');
    expect(store.footerCopyright).toBe('Copyright');
    expect(setShortcutIconMock).toHaveBeenCalledWith('https://example.com/favicon.ico');
    expect(setDocumentTitleMock).toHaveBeenCalledTimes(1);
  });

  it('跨 Pinia 实例隔离配置请求缓存，不同实例各自拉取并保存配置', async () => {
    getPlatformConfigMock
      .mockResolvedValueOnce({
        name: 'Gateway A',
        footerInfoHTML: '<span>footer A</span>',
        footerCopyrightContent: 'Copyright A',
      })
      .mockResolvedValueOnce({
        name: 'Gateway B',
        footerInfoHTML: '<span>footer B</span>',
        footerCopyrightContent: 'Copyright B',
      });

    setActivePinia(createPinia());
    const storeA = usePlatformConfig();
    await storeA.fetchConfig();

    setActivePinia(createPinia());
    const storeB = usePlatformConfig();
    await storeB.fetchConfig();

    expect(getPlatformConfigMock).toHaveBeenCalledTimes(2);
    expect(storeA.footerInfoHTML).toBe('<span>footer A</span>');
    expect(storeB.footerInfoHTML).toBe('<span>footer B</span>');
  });
});

describe('stores/useStage', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    getStageListMock.mockReset();
  });

  it('正确维护环境列表与发布状态字段，并支持 fetchStagesStatus 同步环境版本标记', async () => {
    const store = useStage();

    const stages = [
      {
        id: 1,
        name: 'prod',
        status: 1,
        resource_version: { schema_version: '2.0' },
      },
      {
        id: 2,
        name: 'test',
        status: 1,
        resource_version: { schema_version: '1.0' },
      },
    ] as Parameters<typeof store.setStageList>[0];
    store.setStageList(stages);
    store.setDoing(true);

    expect(store.stageList).toEqual(stages);
    expect(store.isDoing).toBe(true);

    getStageListMock.mockResolvedValueOnce(stages);
    const result = await store.fetchStagesStatus(100);
    expect(result).toEqual({
      notUpdatedStages: ['test'],
      exist2: true,
    });
    expect(store.getNotUpdatedStages).toEqual(['test']);
    expect(store.getExist2).toBe(true);
  });
});

describe('stores/useTrace', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it('支持瀑布树折叠展开联动、激活态/Tab 更新与 $reset 重置', () => {
    const store = useTrace();

    store.setTraceLoading(true);
    store.setActiveSpan('s1&mcp-proxy&&mcp');
    store.setTraceLogTab('proxy_log');
    expect(store.traceLoading).toBe(true);
    expect(store.activeSpan).toBe('s1&mcp-proxy&&mcp');
    expect(store.logActiveTab).toBe('proxy_log');

    // 设置调用链数据并验证聚合节点折叠/展开切换
    store.setMcpTraceInfo({
      request_id: 'req-1',
      x_request_id: 'x-req-1',
      total_latency_ms: 50,
      spans: [
        {
          span_id: 's1',
          parent_span_id: '',
          service: 'mcp-proxy',
          service_name: 'mcp-proxy',
          operation: 'tools/call',
          layer: 'mcp',
          mcp_method: 'tools/call',
          start_offset_ms: 0,
          latency_ms: 50,
          children: [
            {
              span_id: 's2',
              parent_span_id: 's2',
              service: 'upstream',
              service_name: 'upstream',
              operation: 'GET /items',
              layer: 'gateway',
              start_offset_ms: 10,
              latency_ms: 20,
              group_info: { id: 'grp-1' },
              is_expand: false,
            },
          ],
        },
      ],
    } as unknown as ITraceLog);

    expect(store.traceTree.spans).toHaveLength(2);
    expect(store.spanGroupTree.map(s => s.span_id)).toEqual(['s1']);

    const prevTraceTree = store.traceTree;
    store.updateSpanGroupCollapse('grp-1', 'expand');
    expect(store.traceTree).not.toBe(prevTraceTree);
    expect(store.spanGroupTree.map(s => s.span_id)).toEqual(['s1', 's2']);

    store.updateSpanGroupCollapse('grp-1', 'collpase');
    expect(store.spanGroupTree.map(s => s.span_id)).toEqual(['s1']);

    store.$reset();
    expect(store.traceLoading).toBe(false);
    expect(store.traceTree).toEqual({ spans: [] });
    expect(store.spanGroupTree).toEqual([]);
    expect(store.activeSpan).toBe('');
    expect(store.logActiveTab).toBe('gateway_upstream');
  });
});
