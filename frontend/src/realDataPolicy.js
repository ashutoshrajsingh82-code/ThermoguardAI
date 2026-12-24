const SOURCE_MODEL_IDS = new Set([
  'openml_steam_output_flow_1step',
  'uci_electricity_usage_1step',
]);

const DISALLOWED_COPILOT_PROVENANCE = new Set([
  'DIGITAL_TWIN_SYNTHETIC',
  'SIMULATED_BENCHMARK',
]);

// These are original ZIP archive hashes. datasets/audits/scidata_boiler.json
// records member-to-extracted CSV equality and the extracted CSV hashes.
const STEAMGUARD_SOURCE_ARCHIVE_SHA256 = Object.freeze({
  completed: 'fba3a44c0d58f3267347abb494660c221ddd58c5f0b93883df5ebaf00eb54e3e',
  uncompleted: '1d71829dab7f57b19a7609909a6fee2c5ef4a58863372b609065d99ada398a20',
});

export function measuredOverviewObservations(overview) {
  return (overview?.verified_source_observations ?? []).filter((row) =>
    row?.provenance_label === 'REAL_MEASURED'
    && typeof row.value === 'number'
    && Number.isFinite(row.value)
    && typeof row.unit === 'string'
    && row.unit.length > 0
    && typeof row.timestamp === 'string'
    && row.timestamp.length > 0,
  );
}

export function isOperationalSourceModel(row) {
  return SOURCE_MODEL_IDS.has(row?.model_id)
    && row?.provenance_label === 'REAL_MEASURED';
}

export function isVerifiedMeasuredPrediction(prediction) {
  return prediction?.provenance_label === 'REAL_MEASURED'
    && typeof prediction.prediction === 'number'
    && Number.isFinite(prediction.prediction)
    && typeof prediction.unit === 'string'
    && prediction.unit.length > 0
    && typeof prediction.origin_timestamp === 'string'
    && typeof prediction.prediction_timestamp === 'string';
}

export function isVerifiedMeasuredEvaluation(evaluation) {
  return evaluation?.provenance_label === 'REAL_MEASURED'
    && evaluation?.evaluation_split === 'chronological_test'
    && typeof evaluation?.dataset_id === 'string'
    && typeof evaluation?.target_field === 'string'
    && typeof evaluation?.unit === 'string'
    && evaluation.unit.length > 0;
}

export function isEvidenceSupportedCopilotResult(result) {
  return !DISALLOWED_COPILOT_PROVENANCE.has(result?.provenance_label)
    && result?.mode !== 'SYNTHETIC_WHAT_IF';
}

export function isVerifiedSteamGuardReport(report, variant, detector) {
  const data = report?.data;
  const outputSuffix = detector === 'anomalies' ? 'anomalies' : 'sensor_faults';
  const summarizedCount = detector === 'anomalies'
    ? data?.summary?.anomaly_event_count
    : Object.values(data?.events_by_type ?? {}).reduce((sum, value) => sum + (Number.isInteger(value) ? value : 0), 0);
  const expectedSource = `xinan_${variant}_data.csv`;
  if (report?.status !== 'CANDIDATES_ONLY'
      || report?.provenance_label !== 'REAL_MEASURED'
      || report?.source_file !== `data/processed/steamguard/${variant}_${outputSuffix}.jsonl`
      || data?.variant !== variant
      || !Number.isInteger(data?.total_count)
      || data.total_count !== summarizedCount
      || !Array.isArray(data?.events)) return false;
  return data.events.every((event) => event?.source_dataset === 'scidata_boiler'
    && event?.source_file === expectedSource
    && event?.source_sha256 === STEAMGUARD_SOURCE_ARCHIVE_SHA256[variant]
    && event?.variant === variant
    && event?.provenance_label === 'REAL_MEASURED'
    && typeof event?.detection_timestamp === 'string'
    && event.detection_timestamp.length > 0);
}

export function measuredReadinessStatus(response, error) {
  if (response?.status === 'READY') return 'READY';
  if (response?.status === 'INSUFFICIENT_REAL_DATA') return 'INSUFFICIENT_REAL_DATA';
  if (error || response) return 'MEASURED_READINESS_UNAVAILABLE';
  return 'MEASURED_READINESS_UNAVAILABLE';
}

export function isHistoricalDatasetTelemetry(response) {
  return response?.status === 'MEASURED_HISTORICAL_SOURCE_RECORDS'
    && response?.provenance_label === 'REAL_MEASURED'
    && response?.data?.source_scope === 'HISTORICAL_PUBLIC_DATASET_ROLES_NOT_CUSTOMER_PLANT_ASSETS'
    && response?.data?.plant_telemetry === false
    && response?.data?.real_time_monitoring === false
    && Array.isArray(response?.data?.telemetry);
}

export function describeApiFailure(message, base, path) {
  if (/Request failed \(404\)/.test(message)) {
    return `API endpoint unavailable (404): ${base.replace(/\/$/, '')}${path}. No values from this endpoint are displayed.`;
  }
  return message;
}
