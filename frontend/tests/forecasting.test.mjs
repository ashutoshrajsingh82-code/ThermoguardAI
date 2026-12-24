import test from 'node:test';
import assert from 'node:assert/strict';
import { SOURCE_FORECAST_MODELS, sourceForecastRequests } from '../src/forecasting.js';

test('source model selection maps to its own evaluation and one-step inference API paths', () => {
  const openml = sourceForecastRequests('openml_steam_output_flow_1step');
  assert.match(openml.evaluation, /openml_steam_output_flow_1step\/evaluation/);
  assert.match(openml.next, /openml_steam_output_flow_1step\/next\?horizon_minutes=1$/);
  const uci = sourceForecastRequests('uci_electricity_usage_1step');
  assert.match(uci.evaluation, /uci_electricity_usage_1step\/evaluation/);
  assert.match(uci.next, /uci_electricity_usage_1step\/next\?horizon_minutes=15$/);
  assert.notEqual(openml.evaluation, uci.evaluation);
});

test('source forecast options describe only horizons actually supported by each one-step model', () => {
  assert.deepEqual(Object.values(SOURCE_FORECAST_MODELS).map(model => model.horizonMinutes), [1, 15]);
  assert.throws(() => sourceForecastRequests('plant_demand_60m'), /Unsupported source forecast model/);
});
