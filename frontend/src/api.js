/** Small GET cache and in-flight deduplicator; writes always reach the API. */
const cache = new Map();
const inflight = new Map();
const CACHE_MS = 5000;

export function clearApiCache() { cache.clear(); }

export async function requestJson(path, { base = 'http://localhost:8000/api/v1', fetchImpl = globalThis.fetch, force = false, ...options } = {}) {
  const url = `${base.replace(/\/$/, '')}${path}`;
  const method = String(options.method ?? 'GET').toUpperCase();
  const key = `${method}:${url}`;
  if (method === 'GET' && !force) {
    const cached = cache.get(key);
    if (cached && Date.now() - cached.time < CACHE_MS) return cached.value;
    if (inflight.has(key)) return inflight.get(key);
  }
  const task = (async () => {
  const response = await fetchImpl(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail?.message ?? `Request failed (${response.status})`);
  }
  const value = await response.json();
  if (method === 'GET') cache.set(key, { time: Date.now(), value });
  return value;
  })();
  if (method === 'GET') inflight.set(key, task);
  try { return await task; } finally { if (inflight.get(key) === task) inflight.delete(key); }
}
