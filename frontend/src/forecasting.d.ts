export type SourceForecastModelId = 'openml_steam_output_flow_1step' | 'uci_electricity_usage_1step';
export const SOURCE_FORECAST_MODELS: Readonly<Record<SourceForecastModelId, Readonly<{ label: string; horizonMinutes: number }>>>;
export function sourceForecastRequests(modelId: string): { evaluation: string; next: string };
