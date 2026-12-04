import type { Directive } from 'vue';

type BkDirectiveValue = string | number | boolean | object | null | undefined;
type CustomDirective = Directive<HTMLElement, BkDirectiveValue>;

declare module 'vue' {
  export interface ComponentCustomProperties {
    vBkTooltips: CustomDirective
    vBkOverflowTips: CustomDirective
    vBkXssHtml: Directive<HTMLElement, string | null | undefined>
  }
}

declare module '@vue/runtime-dom' {
  export interface ComponentCustomProperties {
    'vBkTooltips': CustomDirective
    'vBkOverflowTips': CustomDirective
    'vBkXssHtml': Directive<HTMLElement, string | null | undefined>
    'v-bk-tooltips'?: CustomDirective
    'v-bk-overflow-tips'?: CustomDirective
    'v-bk-xss-html'?: Directive<HTMLElement, string | null | undefined>
  }
  export interface HTMLAttributes {
    'v-bk-tooltips'?: BkDirectiveValue
    'v-bk-overflow-tips'?: BkDirectiveValue
    'v-bk-xss-html'?: string | null | undefined
  }
}
