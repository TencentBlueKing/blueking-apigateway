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

// @ts-ignore
import { type PropType, defineComponent, onBeforeUnmount, ref } from 'vue';

import { useSpanBarCurrentInject, useViewRangeInject } from '../../hooks';
import DraggableManager, { type DraggableBounds, type DraggingUpdate } from '../../utils/draggable-manager';

import type {
  IViewRange,
  IViewRangeTime,
  TNil,
  TUpdateViewRangeTimeFunction,
  ViewRangeTimeUpdate,
} from '../../typings';

import './timeline-viewing-layer.scss';

const TimelineViewingLayerProps = {
  boundsInvalidator: { type: Number as PropType<number | null | undefined> },
  updateViewRangeTime: Function as PropType<TUpdateViewRangeTimeFunction>,
  updateNextViewRangeTime: Function as PropType<(update: ViewRangeTimeUpdate) => void>,
  viewRangeTime: { type: Object as PropType<IViewRangeTime> },
};

type TDraggingLeftLayout = {
  isDraggingLeft: boolean
  left: string
  width: string
};

type TOutOfViewLayout = { isOutOfView: true };

/**
 * Render the visual indication of the "next" view range.
 */
function getMarkers(viewStart: number, viewEnd: number, from: number, to: number, isShift: boolean) {
  const mappedFrom = mapToViewSubRange(viewStart, viewEnd, from);
  const mappedTo = mapToViewSubRange(viewStart, viewEnd, to);
  const layout = getNextViewLayout(mappedFrom, mappedTo);
  if (isOutOfView(layout)) {
    return null;
  }
  const { isDraggingLeft, left, width } = layout;
  return (
    <div
      style={{
        left,
        width,
      }}
      class={[
        'timeline-viewing-layer-dragged',
        {
          isDraggingLeft,
          isDraggingRight: !isDraggingLeft,
          isReframeDrag: !isShift,
          isShiftDrag: isShift,
        },
      ]}
    />
  );
}

/**
 * Get the layout for the "next" view range time, e.g. the difference from the
 * drag start and the drag end. This is driven by `shiftStart`, `shiftEnd` or
 * `reframe` on `props.viewRangeTime`, not by the current state of the
 * component. So, it reflects in-progress dragging from the span minimap.
 */
function getNextViewLayout(start: number, position: number): TDraggingLeftLayout | TOutOfViewLayout {
  let [left, right] = start < position ? [start, position] : [position, start];
  if (left >= 1 || right <= 0) {
    return { isOutOfView: true };
  }
  if (left < 0) {
    left = 0;
  }
  if (right > 1) {
    right = 1;
  }
  return {
    isDraggingLeft: start > position,
    left: `${left * 100}%`,
    width: `${(right - left) * 100}%`,
  };
}

function isOutOfView(layout: TDraggingLeftLayout | TOutOfViewLayout): layout is TOutOfViewLayout {
  return Reflect.has(layout, 'isOutOfView');
}

/**
 * Map from a sub range to the greater view range, e.g, when the view range is
 * the middle half ([0.20, 0.80]), a value of 0.20 befomes 3/8.
 * @returns {number}
 */
function mapFromViewSubRange(viewStart: number, viewEnd: number, value: number): number {
  return viewStart + value * (viewEnd - viewStart);
}

/**
 * Map a value from the view ([0, 1]) to a sub-range, e.g, when the view range is
 * the middle half ([0.20, 0.80]), a value of 3/8 becomes 1/4.
 * @returns {number}
 */
function mapToViewSubRange(viewStart: number, viewEnd: number, value: number): number {
  return (value - viewStart) / (viewEnd - viewStart);
}

export default defineComponent({
  name: 'TimelineViewingLayer',
  props: TimelineViewingLayerProps,

  setup() {
    const viewingLayerRef = ref<HTMLDivElement>();

    const viewRangeStore = useViewRangeInject();
    const spanBarCurrentStore = useSpanBarCurrentInject();

    const getDraggingBounds = (): DraggableBounds => {
      const current = viewingLayerRef?.value;
      if (!current) {
        throw new Error('Component must be mounted in order to determine DraggableBounds');
      }
      const { left: clientXLeft, width } = current.getBoundingClientRect();
      return {
        clientXLeft,
        width,
      };
    };

    const handleReframeMouseMove = ({ value }: DraggingUpdate) => {
      const [viewStart = 0, viewEnd = 0] = (spanBarCurrentStore?.current.value ?? [0, 0]) as [number, number];
      const cursor = mapFromViewSubRange(viewStart, viewEnd, value);
      const newTime = {
        ...viewRangeStore?.viewRange.value.time,
        cursor,
      };
      const params = {
        ...viewRangeStore?.viewRange.value,
        time: newTime,
      };
      viewRangeStore?.onViewRangeChange(params as IViewRange);
    };

    const handleReframeMouseLeave = () => {
      // props.updateNextViewRangeTime({ cursor: undefined });
      const newTime = {
        ...viewRangeStore?.viewRange.value.time,
        cursor: undefined,
      };
      const params = {
        ...viewRangeStore?.viewRange.value,
        time: newTime,
      };
      viewRangeStore?.onViewRangeChange(params as IViewRange);
    };

    const getAnchorAndShift = (value: number) => {
      // const { current, reframe } = props.viewRangeTime;
      const { reframe } = (viewRangeStore?.viewRange.value.time ?? {}) as IViewRangeTime;
      // const [viewStart, viewEnd] = current;
      const [viewStart = 0, viewEnd = 0] = (spanBarCurrentStore?.current.value ?? [0, 0]) as [number, number];
      const shift = mapFromViewSubRange(viewStart, viewEnd, value);
      const anchor = reframe?.anchor ?? shift;
      return {
        anchor,
        shift,
      };
    };

    const handleReframeDragUpdate = ({ value }: DraggingUpdate) => {
      const { anchor, shift } = getAnchorAndShift(value);
      const update = {
        reframe: {
          anchor,
          shift,
        },
      };
      // props.updateNextViewRangeTime(update);
      const newTime = {
        ...viewRangeStore?.viewRange.value.time,
        ...update,
      };
      const params = {
        ...viewRangeStore?.viewRange.value,
        time: newTime,
      };
      viewRangeStore?.onViewRangeChange(params as IViewRange);
    };

    const handleReframeDragEnd = ({ manager, value }: DraggingUpdate) => {
      const { anchor, shift } = getAnchorAndShift(value);
      const [start, end] = shift < anchor ? [shift, anchor] : [anchor, shift];
      manager.resetBounds();
      // props.updateViewRangeTime(start, end, 'timeline-header');
      viewRangeStore?.onViewRangeChange({
        ...viewRangeStore?.viewRange.value,
        time: { current: [start, end] },
      });
      spanBarCurrentStore?.onCurrentChange([start, end]);
    };

    const draggerReframe = new DraggableManager({
      getBounds: getDraggingBounds,
      onDragEnd: handleReframeDragEnd,
      onDragMove: handleReframeDragUpdate,
      onDragStart: handleReframeDragUpdate,
      onMouseLeave: handleReframeMouseLeave,
      onMouseMove: handleReframeMouseMove,
    });

    onBeforeUnmount(() => {
      draggerReframe.dispose();
    });

    return {
      viewingLayerRef,
      draggerReframe,
      viewRangeStore,
      spanBarCurrentStore,
    };
  },

  render() {
    const {
      cursor,
      reframe,
      shiftEnd,
      shiftStart,
    } = (this.viewRangeStore?.viewRange?.value.time ?? {}) as IViewRangeTime;
    const [viewStart = 0, viewEnd = 0] = (this.spanBarCurrentStore?.current.value ?? [0, 0]) as [number, number];

    const haveNextTimeRange = reframe != null || shiftEnd != null || shiftStart != null;
    let cusrorPosition: string | TNil;

    if (!haveNextTimeRange && cursor != null && cursor >= viewStart && cursor <= viewEnd) {
      cusrorPosition = `${mapToViewSubRange(viewStart, viewEnd, cursor) * 100}%`;
    }

    return (
      <div
        ref="viewingLayerRef"
        class="timeline-viewing-layer"
        onMousedown={this.draggerReframe.handleMouseDown}
        onMouseleave={this.draggerReframe.handleMouseLeave}
        onMousemove={this.draggerReframe.handleMouseMove}
      >
        {}
        {cusrorPosition != null && (
          <div
            style={{ left: cusrorPosition }}
            class="timeline-viewing-layer-cursorGuide"
          />
        )}
        {}
        {reframe != null && getMarkers(viewStart, viewEnd, reframe.anchor, reframe.shift, false)}
        {}
        {shiftEnd != null && getMarkers(viewStart, viewEnd, viewEnd, shiftEnd, true)}
        {}
        {shiftStart != null && getMarkers(viewStart, viewEnd, viewStart, shiftStart, true)}
      </div>
    );
  },
});
