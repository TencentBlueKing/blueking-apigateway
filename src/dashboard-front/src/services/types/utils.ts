export interface ICountAndResults<R> {
  count: number
  results: R[]
}

export type IExtractApiReturn<T extends (...args: never[]) => Promise<unknown>> = Awaited<ReturnType<T>>;

export type IExtractListApiResults<T extends (...args: never[]) => Promise<ICountAndResults<unknown>>> = IExtractApiReturn<T>['results'][number];
