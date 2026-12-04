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
import type { IStageListItem } from '@/types/stage';

const { getFeatureFlagsMock, getStageListMock } = vi.hoisted(() => ({
  getFeatureFlagsMock: vi.fn(),
  getStageListMock: vi.fn(),
}));

vi.mock('@/services/source/platform/setting', () => ({ getFeatureFlags: getFeatureFlagsMock }));
vi.mock('@/services/source/gateway/stage', () => ({
  getStageDetail: vi.fn(),
  getStageList: getStageListMock,
}));
vi.mock('vue-router', () => ({ useRoute: () => ({ params: { id: '42' } }) }));
vi.mock('@/stores', async () => ({ useStage: (await import('@/stores/useStage')).useStage }));

import { useGetStageList } from '@/hooks/use-stage-data';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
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

describe('stores/useStage', () => {
  const createStage = (id: number, name: string, schemaVersion = '2.0', status = 1): IStageListItem => ({
    id,
    name,
    description: `${name} environment`,
    description_en: null,
    status,
    created_time: '2026-12-04 10:00:00',
    release: {
      status: 'success',
      created_time: '2026-12-04 10:00:00',
      created_by: 'admin',
    },
    resource_version: {
      id: 10 + id,
      version: `v${id}`,
      schema_version: schemaVersion,
    },
    publish_id: 100 + id,
    publish_version: `v${id}`,
    publish_validate_msg: '',
    new_resource_version: `v${id + 1}`,
  });

  beforeEach(() => {
    setActivePinia(createPinia());
    getStageListMock.mockReset();
  });

  it('正确维护环境列表、默认环境与发布状态字段', () => {
    const store = useStage();
    expect(store.defaultStage).toEqual({});

    const stages: IStageListItem[] = [createStage(1, 'prod'), createStage(2, 'test')];
    store.setStageList(stages);
    store.setStageMainLoading(true);
    store.setExist2(true);
    store.setDoing(true);

    expect(store.stageList).toEqual(stages);
    expect(store.defaultStage).toEqual(stages[0]);
    expect(store.realStageMainLoading).toBe(true);
    expect(store.getExist2).toBe(true);
    expect(store.getDoing).toBe(true);

    store.setStageList([stages[1]]);
    expect(store.stageList).toEqual([stages[1]]);
    expect(store.defaultStage).toEqual(stages[1]);

    store.setStageList([]);
    expect(store.stageList).toEqual([]);
    expect(store.defaultStage).toEqual({});
  });

  it('未更新环境保存名称字符串，保留顺序与重复值并支持替换和清空', () => {
    const store = useStage();
    expect(store.getNotUpdatedStages).toEqual([]);

    const names = ['prod', 'test', 'prod'];
    store.setNotUpdatedStages(names);

    expect(store.notUpdatedStages).toEqual(names);
    expect(store.getNotUpdatedStages).toEqual(names);
    expect(store.getNotUpdatedStages.every(name => typeof name === 'string')).toBe(true);
    expect(store.getNotUpdatedStages.join('、')).toBe('prod、test、prod');

    store.setNotUpdatedStages(['staging']);
    expect(store.getNotUpdatedStages).toEqual(['staging']);

    store.setNotUpdatedStages([]);
    expect(store.getNotUpdatedStages).toEqual([]);
    expect(store.getNotUpdatedStages.join('、')).toBe('');
  });

  it('use-stage-data 将启用的旧版本环境映射为名称且保留完整环境列表', async () => {
    const store = useStage();
    const stages: IStageListItem[] = [
      createStage(1, 'prod', '1.0'),
      createStage(2, 'disabled', '1.0', 0),
      createStage(3, 'updated'),
      createStage(4, 'staging', '1.0'),
    ];
    store.setStageList(stages);
    getStageListMock.mockResolvedValueOnce(stages);

    const { getStagesStatus } = useGetStageList();
    const result = await getStagesStatus();

    expect(getStageListMock).toHaveBeenCalledWith(42);
    expect(result).toEqual({
      notUpdatedStages: ['prod', 'staging'],
      exist2: true,
    });
    expect(store.getNotUpdatedStages).toEqual(['prod', 'staging']);
    expect(store.getNotUpdatedStages.every(name => typeof name === 'string')).toBe(true);
    expect(store.getNotUpdatedStages.join('、')).toBe('prod、staging');
    expect(store.getExist2).toBe(true);
    expect(store.stageList).toEqual(stages);
    expect(store.defaultStage).toEqual(stages[0]);

    getStageListMock.mockResolvedValueOnce([]);
    await getStagesStatus();

    expect(store.getNotUpdatedStages).toEqual([]);
    expect(store.getExist2).toBe(false);
    expect(store.stageList).toEqual(stages);
    expect(store.defaultStage).toEqual(stages[0]);
  });
});

describe('stores/useTrace', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it('格式化 trace 列表，并支持瀑布树折叠展开联动与重置表格状态', () => {
    const store = useTrace();

    store.setTraceList([
      {
        trace_id: 't-1',
        trace_duration: 125.5,
        time: '2026-11-24 10:00:00',
        root_service: 'mcp-proxy',
        root_span_name: 'tools/call',
        root_status_code: {
          value: '200',
          type: 'normal',
        },
        root_category: 'mcp',
      } as any,
    ]);
    expect(store.traceList[0]).toMatchObject({
      trace_id: 't-1',
      duration: '125.5 ms',
      entryService: 'mcp-proxy',
      entryEndpoint: 'tools/call',
      statusCode: '200',
      status: 'normal',
      type: 'mcp',
    });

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

    store.updateSpanGroupCollapse('grp-1', 'expand');
    expect(store.spanGroupTree.map(s => s.span_id)).toEqual(['s1', 's2']);

    store.updateSpanGroupCollapse('grp-1', 'collpase');
    expect(store.spanGroupTree.map(s => s.span_id)).toEqual(['s1']);

    // resetTable 重置列表与计数
    store.setPageLoading(true);
    store.setTraceTotalCount(42);
    store.resetTable();
    expect(store.loading).toBe(false);
    expect(store.totalCount).toBe(0);
    expect(store.traceList).toEqual([]);
  });

  it('parseTraceChainLogs 标准化上下游网关日志并处理空值', () => {
    const store = useTrace();

    expect(store.parseTraceChainLogs(null)).toEqual({
      upstream_log: null,
      downstream_log: null,
    });

    const parsed = store.parseTraceChainLogs({
      upstream_gateway_log: {
        request_id: 'u-1',
        status: 200,
      },
      downstream_gateway_log: null,
    } as unknown as ITraceLog);

    expect(parsed).toEqual({
      upstream_log: {
        request_id: 'u-1',
        status: 200,
        layer: 'gateway_upstream',
      },
      downstream_log: null,
    });
  });
});
