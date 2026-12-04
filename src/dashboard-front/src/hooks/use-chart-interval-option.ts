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

export interface IChartAxisLabelOption {
  formatter?: (value: string) => string
}

export interface IChartAxisIntervalOption {
  interval?: number
  max?: (value: {
    max: number
    min?: number
  }) => number
  axisLabel: IChartAxisLabelOption
}

export interface IChartNumberAxisIntervalOption extends IChartAxisIntervalOption {
  interval: number
  max: (value: {
    max: number
    min?: number
  }) => number
}

export interface IChartTimeAxisIntervalOption extends IChartAxisIntervalOption {
  interval: number
  axisLabel: {
    formatter: (value: string) => string
  }
}

export interface IChartIntervalOption {
  xAxis: IChartAxisIntervalOption
  yAxis: IChartAxisIntervalOption
}

export function useChartIntervalOption() {
  function getChartIntervalOption(
    max: number,
    type: 'number',
    axis?: 'yAxis',
  ): {
    xAxis: IChartAxisIntervalOption
    yAxis: IChartNumberAxisIntervalOption
  };
  function getChartIntervalOption(
    max: number,
    type: 'number',
    axis: 'xAxis',
  ): {
    xAxis: IChartNumberAxisIntervalOption
    yAxis: IChartAxisIntervalOption
  };
  function getChartIntervalOption(
    max: number,
    type: 'time',
    axis: 'xAxis',
  ): {
    xAxis: IChartTimeAxisIntervalOption
    yAxis: IChartAxisIntervalOption
  };
  function getChartIntervalOption(
    max: number,
    type: 'time',
    axis?: 'yAxis',
  ): {
    xAxis: IChartAxisIntervalOption
    yAxis: IChartTimeAxisIntervalOption
  };
  function getChartIntervalOption(
    max: number,
    type: string,
    axis?: ChartAxisName,
  ): IChartIntervalOption;
  function getChartIntervalOption(max: number, type: string, axis: ChartAxisName = 'yAxis'): IChartIntervalOption {
    const option: IChartIntervalOption = {
      yAxis: { axisLabel: {} },
      xAxis: { axisLabel: {} },
    };
    // 动态计算出max合适值和interval配置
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
    // 根据时间值计算显示年/月/日/时间部分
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

  return { getChartIntervalOption };
}
