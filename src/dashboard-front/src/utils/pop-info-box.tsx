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

/** 基于 InfoBox 二次封装的命令式确认弹窗 */
import type { VNode } from 'vue';
import { InfoBox } from 'bkui-vue';
import { isFunction } from 'lodash-es';
import AgIcon from '@/components/base/ag-icon/Index.vue';

type Align = 'center' | 'left' | 'right';
type Theme = 'danger' | 'success' | 'warning' | 'primary';
type InfoType = 'danger' | 'success' | 'warning' | 'loading';

const INFO_ICON_MAP: Partial<Record<InfoType, string>> = {
  success: 'infobox-success',
  danger: 'infobox-danger',
  warning: 'infobox-warning',
};

export interface IPopInfoBoxProps {
  isShow?: boolean
  width?: number | string
  class?: string | string[]
  type?: InfoType
  title?: (() => VNode | string) | VNode | string
  subTitle?: (() => VNode) | VNode | string
  content?: (() => VNode) | VNode | string
  footer?: (() => VNode) | VNode | string
  headerAlign?: Align
  footerAlign?: Align
  contentAlign?: Align
  showContentBgColor?: boolean
  showMask?: boolean
  quickClose?: boolean
  escClose?: boolean
  closeIcon?: boolean
  confirmText?: (() => VNode) | VNode | string
  cancelText?: (() => VNode) | VNode | string
  confirmButtonTheme?: Theme
  beforeClose?: (v: string) => Promise<boolean> | boolean
  onConfirm?: () => void
  onCancel?: () => void
}

class InfoModel implements IPopInfoBoxProps {
  isShow?: boolean = false;
  width?: number | string = 480;
  contentAlign?: Align = 'left';
  showContentBgColor?: boolean = true;
}

export function popInfoBox(props: Partial<IPopInfoBoxProps>) {
  const infoBoxInstance = InfoBox(new InfoModel());
  const iconName = props.type ? INFO_ICON_MAP[props.type] : undefined;

  const renderTitle = () => {
    return (
      <div>
        {iconName && (
          <div class="info-box-icon">
            <AgIcon name={iconName} size="42" svg />
          </div>
        )}
        <div class="break-all info-box-title">{ isFunction(props.title) ? props.title() : props.title }</div>
      </div>
    );
  };

  const renderContent = () => {
    const displayContent = props.subTitle ?? props.content;
    return <div class="break-all info-box-content">{isFunction(displayContent) ? displayContent() : displayContent }</div>;
  };

  const renderInfoBox = () => {
    const subTitle = props.content ? 'content' : 'subTitle';
    infoBoxInstance.update({
      ...props,
      // 自定义图标通过标题渲染，关闭 BKUI 内置图标，保留 loading 的默认行为。
      type: iconName ? undefined : props.type,
      class: iconName ? ['ag-infobox-custom-icon', props.class ?? []].flat() : props.class,
      title: renderTitle(),
      [subTitle]: renderContent(),
    });
    infoBoxInstance.show();
  };

  // 是否初始化的时候展示 InfoBox
  if (props?.isShow) {
    renderInfoBox();
  }

  return infoBoxInstance;
}
