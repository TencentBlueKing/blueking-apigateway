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

import { useTrace } from '@/stores/useTrace';
import { useChildrenHiddenInject, useIsFullscreenInject } from '@/components/mcp/trace-view/hooks';
import type { ISpan } from '@/types/trace';
import type { IToggleStatus } from '@/utils/trace';
import type { TNil, Trace } from '@/components/mcp/trace-view/typings';
import ListView from '@/components/mcp/trace-view/trace-timeline-viewer/list-view';
import { type RowState, generateRowStates } from './row-states';

import './virtualized-trace-view.scss';

const VirtualizedTraceViewProps = {
  registerAccessors: Function as PropType<(accessors: Record<string, unknown>) => void>,
  setSpanNameColumnWidth: Function as PropType<(width: number) => void>,
  setTrace: Function as PropType<(trace: TNil | Trace, uiFind: string | TNil) => void>,
  focusUiFindMatches: Function as PropType<(trace: Trace, uiFind: string | TNil, allowHide?: boolean) => void>,
  shouldScrollToFirstUiFindMatch: { type: Boolean },
  uiFind: { type: String },
  detailStates: { type: Object as PropType<Map<string, unknown>> },
  hoverIndentGuideIds: { type: Array as PropType<string[]> },
  spanNameColumnWidth: { type: Number },
  trace_id: { type: String },
  handleShowSpanDetail: Function as PropType<(span: ISpan) => void>,
};

export default defineComponent({
  name: 'VirtualizedTraceView',
  props: VirtualizedTraceViewProps,

  setup(props) {
    const traceStore = useTrace();

    const virtualizedTraceViewElm = ref<HTMLElement>();
    const listViewElmRef = ref<InstanceType<typeof ListView>>();
    const spanDetail = ref<ISpan | null>(null);
    const curShowDetailSpanId = ref('');
    const showSpanDetail = ref(false);
    const activeTab = ref('BasicInfo');
    const haveReadSpanIds = ref<string[]>([]);

    const childrenHiddenStore = useChildrenHiddenInject();
    const isFullscreen = useIsFullscreenInject();

    const traceTree = computed(() => traceStore.traceTree);
    const spans = computed(() => traceStore.spanGroupTree);
    const getRowStates = computed<RowState[]>(() => {
      const { detailStates } = props;

      return traceTree.value
        ? generateRowStates(spans.value, childrenHiddenStore?.childrenHiddenIds.value, detailStates)
        : [];
    });

    const handleEscKeydown = (e: KeyboardEvent) => {
      if (e?.code === 'Escape') {
        showSpanDetail.value = false;
      }
    };

    /** 点击span事件 */
    const handleSpanClick = (span: ISpan, isEventTab = false) => {
      curShowDetailSpanId.value = span.span_id;
      if (!haveReadSpanIds.value.includes(span.span_id)) {
        haveReadSpanIds.value.push(span.span_id);
      }
      showSpanDetail.value = true;
      spanDetail.value = span;
      activeTab.value = isEventTab ? 'Event' : 'BasicInfo';
    };

    /** 展开分组折叠的节点 */
    const handleToggleCollapse = (groupID: string, status: IToggleStatus) => {
      nextTick(() => traceStore.updateSpanGroupCollapse(groupID, status));
    };

    /** 点击上一跳/下一跳 */
    const handlePrevNextClicked = (flag: string) => {
      // 获取当前spanId, spanIndex
      const curSpanId = spanDetail.value?.span_id;
      const curSpanIndex = spans.value.findIndex(
        span => span.span_id === curSpanId,
      );

      if (curSpanIndex === -1) {
        return; // 找不到当前 span，直接返回
      }

      if (flag === 'next') {
        // 展开节点
        const hasChildren = spanDetail.value?.hasChildren;
        const isHidden = curSpanId ? childrenHiddenStore?.childrenHiddenIds.value.has(curSpanId) : false;
        if (hasChildren && isHidden) {
          childrenHiddenStore?.onChange(curSpanId || '');
        }
        spanDetail.value = spans.value[curSpanIndex + 1];
      }
      else {
        // 上一跳
        spanDetail.value = spans.value
          .slice(0, curSpanIndex)
          .reverse()
          .find(({ depth }) => {
            if (!spanDetail.value) {
              return false;
            }
            return (
              depth === spanDetail.value?.depth
              || depth === spanDetail.value?.depth - 1
            );
          }) ?? null;
      }
    };

    onMounted(() => {
      document.addEventListener('keydown', handleEscKeydown);
    });

    onUnmounted(() => {
      document.removeEventListener('keydown', handleEscKeydown);
    });

    return {
      listViewElmRef,
      virtualizedTraceViewElm,
      activeTab,
      spans,
      isFullscreen,
      showSpanDetail,
      spanDetail,
      traceTree,
      getRowStates,
      haveReadSpanIds,
      handlePrevNextClicked,
      handleSpanClick,
      handleToggleCollapse,
    };
  },

  render() {
    const { spanNameColumnWidth } = this.$props;

    return (
      <div
        ref="virtualizedTraceViewElm"
        class="virtualized-trace-view-spans"
      >
        <ListView
          ref="listViewElmRef"
          activeSpanId={this.spanDetail?.span_id}
          dataLength={this.getRowStates.length}
          detailStates={this.detailStates}
          haveReadSpanIds={this.haveReadSpanIds}
          itemsWrapperClassName="virtualized-trace-view-rows-wrapper"
          spanNameColumnWidth={spanNameColumnWidth}
          viewBuffer={300}
          viewBufferMin={100}
          windowScroller
          onItemClick={this.handleSpanClick}
          onToggleCollapse={this.handleToggleCollapse}
        />
      </div>
    );
  },
});
