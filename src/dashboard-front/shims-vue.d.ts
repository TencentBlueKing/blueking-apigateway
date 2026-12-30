import type { Directive } from 'vue';
import type { OverflowTipsBindingValue } from '@/directives/overflow-tips/types';

type BkDirectiveValue = string | number | boolean | object | null | undefined;
type CustomDirective = Directive<HTMLElement, BkDirectiveValue>;
type OverflowTipsDirective = Directive<HTMLElement, OverflowTipsBindingValue>;

declare module 'vue' {
  export interface ComponentCustomProperties {
    vBkTooltips: CustomDirective
    vOverflowTips: OverflowTipsDirective
    vBkXssHtml: Directive<HTMLElement, string | null | undefined>
  }
}

declare module '@vue/runtime-dom' {
  export interface ComponentCustomProperties {
    'vBkTooltips': CustomDirective
    'vOverflowTips': OverflowTipsDirective
    'vBkXssHtml': Directive<HTMLElement, string | null | undefined>
    'v-bk-tooltips'?: CustomDirective
    'v-overflow-tips'?: OverflowTipsDirective
    'v-bk-xss-html'?: Directive<HTMLElement, string | null | undefined>
  }
  export interface HTMLAttributes {
    'v-bk-tooltips'?: BkDirectiveValue
    'v-overflow-tips'?: OverflowTipsBindingValue
    'v-bk-xss-html'?: string | null | undefined
  }
}
