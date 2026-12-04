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

import { describe, expect, it } from 'vitest';
import { getColorHue } from '@/utils/generateColorHue';

describe('utils/getColorHue', () => {
  // These fixtures preserve the existing conversion and rounding behavior.
  it.each([
    ['#3a84ff', 0, '#3984ff'],
    ['#3a84ff', 60, '#4839ff'],
    ['#3a84ff', -60, '#3a0049'],
    ['#3a84ff', 360, '#3983ff'],
    ['#3a84ff', -360, '#3984ff'],
    ['#00ff00', -120, '#00fe00'],
    ['#00ff00', 240, '#ff01fe'],
    ['#ffffff', 180, '#ffffff'],
    ['#000000', -180, '#000000'],
    ['#808080', 60, '#808080'],
  ])('rotates %s by %s degrees', (color, degrees, expected) => {
    expect(getColorHue(color, degrees)).toBe(expected);
  });

  it('accepts shorthand hex colors and surrounding whitespace', () => {
    expect(getColorHue('#abc', 45)).toBe('#e5aacc');
    expect(getColorHue('#aabbcc', 45)).toBe('#e5aacc');
    expect(getColorHue('  #abc  ', 45)).toBe('#e5aacc');
  });
});
