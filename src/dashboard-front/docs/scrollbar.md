# 原生滚动条基础（第一阶段）

`main.ts` 在 reset、组件库及高亮主题之后单独加载 `scrollbar.scss`，全局默认与既有局部
`@include custom-scrollbar` 共用 `mixins.scss`。`src/styles/index.scss` 保持原有加载位置，
让现有全局类与 UnoCSS 原子类的级联顺序保持一致。无需新增依赖、UnoCSS 规则或 Vite 样式注入。

## 范围与变体

默认覆盖 `#app` 和 `[data-ag-scrollbar-scope]` 自身及后代。Teleport 内容须在真实
滚动拥有者或项目内容根上显式加 `data-ag-scrollbar-scope`；不会覆盖 body 下的所有弹层。
默认选择器使用 `:where()` 保持零优先级，现有业务规则仍可覆盖。

在滚动拥有者上使用 `data-ag-scrollbar="transparent"` 或 `data-ag-scrollbar="dark"`，
分别设置透明轨道或深色代码块配色。也可局部覆盖 `--ag-scrollbar-*` 变量。
变量按 CSS 继承规则影响后代，嵌套内容需要不同配色时须在自己的拥有者上覆盖。
深色变体只影响滚动条，不是应用主题。

`data-ag-scrollbar="external"` 与 `data-ag-scrollbar="native"` 排除整个子树，
子树内即使再加 scope 也不能启用全局默认。前者表示第三方拥有滚动机制，后者保留
浏览器原生体验；边界只控制全局基础样式，不撤销组件自身样式或主动调用的 mixin。
Monaco 的 `.monaco-editor`、BKUI 的 `.bk-scrollbar` / `.is-bk-scrollbar` 自动作为
第三方边界。Monaco 编辑器按本次请求保持原有选项、主题与滚动行为。

## 样式契约

| 令牌 | 默认值 / 用途 |
| --- | --- |
| `--ag-scrollbar-size` | 4px，WebKit 横纵尺寸 |
| `--ag-scrollbar-radius` | `--ag-radius-sm`，当前 2px |
| `--ag-scrollbar-track` | #f3f4f5，本体、轨道和双轴交界共用 |
| `--ag-scrollbar-thumb` | #c4c6cc |
| `--ag-scrollbar-thumb-hover` | `--ag-text-muted`，当前 #979ba5 |
| `--ag-scrollbar-thumb-active` | `--ag-text-regular`，当前 #63656e |
| `--ag-scrollbar-dark-*` | 深色 track #1e1e1e，thumb #5e5e5e，hover #797979，active #979ba5 |

支持 WebKit 伪元素的浏览器使用精确尺寸、圆角与 hover/active，标准属性设为 auto
以避免继承的非 auto 颜色抢占。其他浏览器使用标准 thin / scrollbar-color 降级，
不承诺相同像素、圆角或交互态。两个 `@supports` 分支互斥；forced-colors 下不注入
共享视觉规则。移除旧 thumb height:5px，由浏览器根据内容计算滑块长度。

基础样式不设置 overflow、gutter、滚动位置或按钮显隐。仅主要滚动拥有者按布局契约
设置 gutter:stable；全局不会强制占位。BKUI 模拟条保留库的操作几何及动画。

## 验证与后续范围

`pnpm test:browser src/styles/__tests__` 覆盖双轴尺寸/内容可达、透明/深色、范围与
边界、局部覆盖、键盘/滚轮、forced-colors，以及真实 AgTable、BKUI 和 Teleport
侧滑样本，以及按真实入口顺序加载编译样式的圆点尺寸/状态颜色回归；
`pnpm test:browser` 包含既有公共组件回归。

本阶段提供基础与样本。存量手写伪元素、include 后的 track 覆写、公共组件 adapter、
侧滑默认标记与 gutter 迁移，以及防回流门禁仍按后续阶段实施。
Firefox 补充检查可核对降级颜色与内容可达，但本机无头模式的 thin 与直接设置 thin
均计算为 none，不能据此判断可见条厚度。Windows/macOS 系统滚动条偏好、Safari
与真实业务页面需继续验证，不能由无头 Chromium 样本推断所有平台的最终视觉一致性。
