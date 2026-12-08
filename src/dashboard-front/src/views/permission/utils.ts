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
import dayjs from 'dayjs';
import { t } from '@/locales';

/**
 * 对元素为对象的数组进行简单排序
 */
export function sortByKey<T extends object, K extends keyof T>(list: T[] = [], key: K): T[] {
  const results: T[] = [];
  let sortKeys = list.map((item) => {
    const val = item[key];
    return typeof val === 'string' ? val.toLowerCase() : String(val ?? '').toLowerCase();
  });
  sortKeys = [...new Set(sortKeys)];
  sortKeys.sort();
  sortKeys.forEach((sortItem) => {
    list.forEach((item) => {
      const val = item[key];
      const normalized = typeof val === 'string' ? val.toLowerCase() : String(val ?? '').toLowerCase();
      if (normalized === sortItem) {
        results.push(item);
      }
    });
  });
  return results;
}

/** 获取权限有效期文案 */
export function getDurationText(expireAt: string | null | undefined): string {
  if (!expireAt) {
    return t('永久');
  }
  const today = dayjs();
  const expireDate = dayjs(expireAt);
  if (today.isAfter(expireDate)) {
    return t('已过期');
  }
  const daysLeft = expireDate.diff(today, 'day');
  // 有效期不足 24 小时但尚未过期时，以小时为单位展示；不足 1 小时时不显示“0小时”
  if (daysLeft < 1) {
    const hoursLeft = expireDate.diff(today, 'hour');
    return hoursLeft < 1 ? t('不足 1 小时') : `${hoursLeft}${t('小时')}`;
  }
  return `${daysLeft}${t('天')}`;
}

/** 获取权限有效期文案对应颜色 */
export function getDurationTextColor(expireAt: string | null | undefined): string {
  if (!expireAt) {
    return '#2caf5e';
  }
  const today = dayjs();
  const expireDate = dayjs(expireAt);
  if (today.isAfter(expireDate)) {
    return '#f59500';
  }
  return '#63656e';
}

/**
 * 计算续期后的剩余天数，与后端续期规则一致：
 * 未过期时从原到期时间顺延，已过期时从当前时间起算；0 天表示续期为永久
 */
export function getDurationAfterRenew(expireAt: string | null | undefined, day: number): string {
  const curDay = day ?? 0;
  if (!expireAt || curDay === 0) {
    return t('永久');
  }
  const today = dayjs();
  const expireDate = dayjs(expireAt);
  const renewBase = expireDate.isAfter(today) ? expireDate : today;
  return `${renewBase.add(curDay, 'day').diff(today, 'day')}${t('天')}`;
}
