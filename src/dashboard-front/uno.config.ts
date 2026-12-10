import { defineConfig, presetWind4 } from 'unocss';

export default defineConfig({
  // bkui-vue 内部（BkMenu 折叠侧栏、BkCard、BkSelect 分组图标）使用 .collapse 类；
  // 屏蔽 wind4 的 .collapse { visibility: collapse; }，避免源码中出现 collapse 字样时意外隐藏组件
  blocklist: ['collapse'],
  presets: [
    presetWind4({
      // 继续沿用 main.ts 中引入的 @unocss/reset/tailwind-compat.css，避免 wind4 默认 reset 覆盖 bkui-vue 样式
      preflights: {
        reset: false,
      },
    }),
  ],
});
