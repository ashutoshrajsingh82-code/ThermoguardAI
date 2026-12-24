export const SOURCE_FORECAST_MODELS = Object.freeze({
  openml_steam_output_flow_1step: Object.freeze({ label: 'OpenML boiler steam-output flow', horizonMinutes: 1 }),
  uci_electricity_usage_1step: Object.freeze({ label: 'UCI steel electricity consumption', horizonMinutes: 15 }),
});

export function sourceForecastRequests(modelId) {
  if (!Object.hasOwn(SOURCE_FORECAST_MODELS, modelId)) throw new RangeError(`Unsupported source forecast model: ${modelId}`);
  return {
    evaluation: `/models/forecast/${modelId}/evaluation?limit=120`,
    next: `/models/forecast/${modelId}/next?horizon_minutes=${SOURCE_FORECAST_MODELS[modelId].horizonMinutes}`,
  };
}
