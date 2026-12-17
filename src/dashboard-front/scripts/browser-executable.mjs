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

import { existsSync } from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

/**
 * 解析无头 Chromium 可执行文件路径：
 * 1. 优先尊重显式环境变量 CHROME_BIN
 * 2. 若 Playwright 管理的 Chromium 已安装，使用其默认路径（返回 undefined）
 * 3. 否则自动回退到本机已安装的 Chrome / Chromium，免去本地重复下载
 */
export function resolveBrowserExecutable() {
  const envChromeBin = process.env.CHROME_BIN?.trim();
  if (envChromeBin) {
    return envChromeBin;
  }

  try {
    const playwrightBinary = chromium.executablePath();
    if (playwrightBinary && existsSync(playwrightBinary)) {
      return undefined;
    }
  }
  catch {
    // 探测异常时继续回退到系统浏览器路径
  }

  if (process.platform === 'win32') {
    const candidates = [
      path.join(process.env.ProgramFiles || 'C:/Program Files', 'Google/Chrome/Application/chrome.exe'),
      path.join(process.env['ProgramFiles(x86)'] || 'C:/Program Files (x86)', 'Google/Chrome/Application/chrome.exe'),
      ...(process.env.LOCALAPPDATA
        ? [path.join(process.env.LOCALAPPDATA, 'Google/Chrome/Application/chrome.exe')]
        : []),
    ];
    return candidates.find(candidate => existsSync(candidate));
  }

  if (process.platform === 'darwin') {
    const chromeApp = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
    return existsSync(chromeApp) ? chromeApp : undefined;
  }

  const linuxCandidates = [
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ];
  return linuxCandidates.find(candidate => existsSync(candidate));
}
