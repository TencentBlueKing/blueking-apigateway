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

export type ChartAxisName = 'xAxis' | 'yAxis';

export interface IChartAxisIntervalOption {
  interval?: number
  max?: (value: {
    max: number
    min?: number
  }) => number
  axisLabel: {
    formatter?: (value: string) => string
  }
}

export interface IChartIntervalOption {
  xAxis: IChartAxisIntervalOption
  yAxis: IChartAxisIntervalOption
  [key: string]: unknown
}

/**
 * 动态计算 ECharts 坐标轴刻度间隔与标签格式
 */
export function getChartIntervalOption(
  max: number,
  type: 'number' | 'time',
  axis: ChartAxisName = 'yAxis',
): IChartIntervalOption {
  const option: IChartIntervalOption = {
    yAxis: { axisLabel: {} },
    xAxis: { axisLabel: {} },
  };
  // 动态计算出 max 合适值和 interval 配置
  if (type === 'number') {
    let interval: number;
    if (max >= 0 && max <= 10) {
      interval = 1;
    }
    else if (max > 10 && max <= 20) {
      interval = 2;
    }
    else if (max > 20 && max <= 50) {
      interval = 5;
    }
    else if (max > 50 && max <= 100) {
      interval = 10;
    }
    else if (max > 100 && max <= 1000) {
      interval = 100;
    }
    else if (max > 1000 && max <= 5000) {
      interval = 500;
    }
    else if (max > 5000 && max <= 10000) {
      interval = 1000;
    }
    else if (max > 10000 && max <= 20000) {
      interval = 2000;
    }
    else if (max > 20000 && max <= 50000) {
      interval = 5000;
    }
    else if (max > 50000 && max <= 100000) {
      interval = 10000;
    }
    else if (max > 100000 && max <= 500000) {
      interval = 20000;
    }
    else if (max > 500000 && max <= 1000000) {
      interval = 50000;
    }
    else if (max > 1000000 && max <= 5000000) {
      interval = 500000;
    }
    else if (max > 5000000 && max <= 10000000) {
      interval = 1000000;
    }
    else {
      interval = 10000000;
    }
    option[axis].interval = interval;
    option[axis].max = function (value: {
      max: number
      min?: number
    }) {
      return value.max + (interval - (value.max % interval));
    };
  }
  // 根据时间跨度计算显示年/月/日/时间部分
  if (type === 'time') {
    if (max >= 0 && max <= 3600) {
      // 1小时内
      option[axis].interval = 60 * 1000 * 5;
      option[axis].axisLabel.formatter = (value: string) => {
        return dayjs(value).format('HH:mm:ss');
      };
    }
    else if (max > 3600 && max <= 86400) {
      // 1天内
      option[axis].interval = 60 * 60 * 1000 * 2;
      option[axis].axisLabel.formatter = (value: string) => {
        return dayjs(value).format('HH:mm');
      };
    }
    else if (max > 86400 && max <= 86400 * 31) {
      // 1月内
      option[axis].interval = 86400 * 1000;
      option[axis].axisLabel.formatter = (value: string) => {
        return dayjs(value).format('MM-DD HH:mm');
      };
    }
    else if (max > 86400 * 31 && max <= 86400 * 31 * 12) {
      // 1年内
      option[axis].interval = 86400 * 1000 * 31;
      option[axis].axisLabel.formatter = (value: string) => {
        return dayjs(value).format('MM-DD');
      };
    }
    else {
      // 大于1年
      option[axis].interval = 86400 * 1000 * 31 * 3;
      option[axis].axisLabel.formatter = (value: string) => {
        return dayjs(value).format('YYYY-MM-DD');
      };
    }
  }
  return option;
}

/**
 * 实现类似 CSS filter:hue-rotate 色调旋转生成图表序列颜色
 */
export function getColorHue(rgb: string, degree: number) {
  function rgbToHSL(hex: string) {
    hex = hex.replace(/^\s*#|\s*$/g, '');

    if (hex.length === 3) {
      hex = hex.replace(/(.)/g, '$1$1');
    }

    const r = parseInt(hex.slice(0, 2), 16) / 255;
    const g = parseInt(hex.slice(2, 4), 16) / 255;
    const b = parseInt(hex.slice(4, 6), 16) / 255;
    const cMax = Math.max(r, g, b);
    const cMin = Math.min(r, g, b);
    const delta = cMax - cMin;
    const l = (cMax + cMin) / 2;
    let h = 0;
    let s = 0;

    if (delta === 0) {
      h = 0;
    }
    else if (cMax === r) {
      h = 60 * (((g - b) / delta) % 6);
    }
    else if (cMax === g) {
      h = 60 * (((b - r) / delta) + 2);
    }
    else {
      h = 60 * (((r - g) / delta) + 4);
    }

    if (delta === 0) {
      s = 0;
    }
    else {
      s = (delta / (1 - Math.abs(2 * l - 1)));
    }

    return {
      h,
      s,
      l,
    };
  }

  function normalizeRgbValue(color: number, m: number) {
    color = Math.floor((color + m) * 255);
    if (color < 0) {
      color = 0;
    }
    return color;
  }

  function rgbToHex(r: number, g: number, b: number) {
    return `#${((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1)}`;
  }

  function hslToRGB(hsl: {
    h: number
    s: number
    l: number
  }) {
    const { h, s, l } = hsl;
    const c = (1 - Math.abs(2 * l - 1)) * s;
    const x = c * (1 - (Math.abs((h / 60) % 2) - 1));
    const m = l - c / 2;
    let r: number;
    let g: number;
    let b: number;

    if (h < 60) {
      r = c;
      g = x;
      b = 0;
    }
    else if (h < 120) {
      r = x;
      g = c;
      b = 0;
    }
    else if (h < 180) {
      r = 0;
      g = c;
      b = x;
    }
    else if (h < 240) {
      r = 0;
      g = x;
      b = c;
    }
    else if (h < 300) {
      r = x;
      g = 0;
      b = c;
    }
    else {
      r = c;
      g = 0;
      b = x;
    }

    r = normalizeRgbValue(r, m);
    g = normalizeRgbValue(g, m);
    b = normalizeRgbValue(b, m);

    return rgbToHex(r, g, b);
  }

  const hsl = rgbToHSL(rgb);
  hsl.h += degree;
  if (hsl.h > 360) {
    hsl.h -= 360;
  }
  else if (hsl.h < 0) {
    hsl.h += 360;
  }
  return hslToRGB(hsl);
}
