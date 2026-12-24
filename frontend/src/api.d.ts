export type ApiOptions = {
  base?: string;
  fetchImpl?: typeof fetch;
  method?: string;
  headers?: HeadersInit;
  body?: BodyInit | null;
  force?: boolean;
};
export function requestJson<T = unknown>(path: string, options?: ApiOptions): Promise<T>;
export function clearApiCache(): void;
