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
import { Message } from 'bkui-vue';
import { t } from '@/locales';

export function copy(value: string) {
  if (!value) {
    Message({
      theme: 'warning',
      message: t('暂无可复制数据'),
      delay: 2000,
      dismissable: false,
    });
    return;
  }
  const el = document.createElement('textarea');
  el.value = value;
  el.setAttribute('readonly', '');
  el.style.position = 'absolute';
  el.style.left = '-9999px';
  document.body.appendChild(el);
  const selection = document.getSelection();
  const selected = selection && selection.rangeCount > 0 ? selection.getRangeAt(0) : false;
  el.select();
  document.execCommand('copy');
  document.body.removeChild(el);
  if (selected) {
    document.getSelection()?.removeAllRanges();
    document.getSelection()?.addRange(selected);
  }
  Message({
    theme: 'success',
    width: 'auto',
    message: t('复制成功'),
    delay: 2000,
    dismissable: false,
  });
}

/**
 * 创建代码块复制按钮（使用 DOM API 组装，避免 innerHTML 拼接图标）
 * @param code 需要复制的代码文本
 * @param title 按钮提示文案
 */
export function createCodeCopyButton(code: string, title = '复制'): HTMLButtonElement {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'ag-copy-btn';
  btn.title = title;

  const icon = document.createElement('i');
  icon.className = 'apigateway-icon icon-ag-copy-info';
  btn.appendChild(icon);

  btn.addEventListener('click', () => copy(code));

  return btn;
}
