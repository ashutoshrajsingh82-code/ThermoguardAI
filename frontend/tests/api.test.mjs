import test from 'node:test';
import assert from 'node:assert/strict';
import { requestJson, clearApiCache } from '../src/api.js';

test('API client joins base URL and returns JSON response', async () => {
  let requested;
  const result = await requestJson('/system/overview', {
    base: 'http://localhost:8000/api/v1/',
    fetchImpl: async url => { requested = url; return { ok: true, json: async () => ({ real_time_monitoring: false }) }; },
  });
  assert.equal(requested, 'http://localhost:8000/api/v1/system/overview');
  assert.equal(result.real_time_monitoring, false);
});

test('API client preserves server error messages', async () => {
  await assert.rejects(() => requestJson('/forecasting', {
    fetchImpl: async () => ({ ok: false, status: 503, json: async () => ({ detail: { message: 'Report unavailable' } }) }),
  }), /Report unavailable/);
});

test('API client reports stable fallback for invalid error bodies', async () => {
  await assert.rejects(() => requestJson('/copilot/ask', {
    fetchImpl: async () => ({ ok: false, status: 422, json: async () => { throw new Error('invalid'); } }),
  }), /Request failed \(422\)/);
});

test('concurrent GET requests are deduplicated and cached', async () => {
  clearApiCache();
  let count = 0;
  const fetchImpl = async () => { count += 1; await new Promise(resolve => setTimeout(resolve, 5)); return { ok: true, json: async () => ({ result: count }) }; };
  const [a, b] = await Promise.all([
    requestJson('/cache-check', { fetchImpl }),
    requestJson('/cache-check', { fetchImpl }),
  ]);
  assert.deepEqual(a, b);
  await requestJson('/cache-check', { fetchImpl });
  assert.equal(count, 1);
});

test('forced refresh bypasses cached GET value', async () => {
  clearApiCache();
  let count = 0;
  const fetchImpl = async () => ({ ok: true, json: async () => ({ result: ++count }) });
  assert.equal((await requestJson('/force-check', { fetchImpl })).result, 1);
  assert.equal((await requestJson('/force-check', { fetchImpl, force: true })).result, 2);
});

test('POST copilot calls are never cached', async () => {
  clearApiCache();
  let count = 0;
  const fetchImpl = async () => ({ ok: true, json: async () => ({ result: ++count }) });
  await requestJson('/copilot/ask', { fetchImpl, method: 'POST', body: '{}' });
  await requestJson('/copilot/ask', { fetchImpl, method: 'POST', body: '{}' });
  assert.equal(count, 2);
});
