export interface ICountAndResults<R> {
  count: number
  results: R[]
}

/** 前端按后端公钥加密后的字段提交结构 */
export interface IEncryptedFieldValue {
  _encrypted: true
  _encrypted_value: string
}

export type IExtractApiReturn<T extends (...args: never[]) => Promise<unknown>> = Awaited<ReturnType<T>>;

export type IExtractListApiResults<T extends (...args: never[]) => Promise<ICountAndResults<unknown>>> = IExtractApiReturn<T>['results'][number];
