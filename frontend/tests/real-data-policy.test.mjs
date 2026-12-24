import test from 'node:test';
import assert from 'node:assert/strict';
import {
  isEvidenceSupportedCopilotResult,
  isOperationalSourceModel,
  isVerifiedMeasuredEvaluation,
  isVerifiedMeasuredPrediction,
  isVerifiedSteamGuardReport,
  measuredReadinessStatus,
  isHistoricalDatasetTelemetry,
  describeApiFailure,
  measuredOverviewObservations,
} from '../src/realDataPolicy.js';

test('overview only exposes timestamped REAL_MEASURED observations with units', () => {
  const rows = measuredOverviewObservations({ verified_source_observations: [
    { dataset_id: 'openml_41170', field: 'steam_output_flow', value: 12, unit: 'kg/s', timestamp: '2025-01-01T00:00:00', provenance_label: 'REAL_MEASURED' },
    { dataset_id: 'twin', field: 'demand', value: 11, unit: 'kW', timestamp: '2025-01-01T00:00:00', provenance_label: 'DIGITAL_TWIN_SYNTHETIC' },
    { dataset_id: 'openml_41170', field: 'steam_output_flow', value: 1, unit: null, timestamp: '2025-01-01T00:00:00', provenance_label: 'REAL_MEASURED' },
  ] });
  assert.deepEqual(rows.map((row) => row.dataset_id), ['openml_41170']);
});

test('operational model registry admits OpenML and UCI real measured models only', () => {
  assert.equal(isOperationalSourceModel({ model_id: 'openml_steam_output_flow_1step', provenance_label: 'REAL_MEASURED' }), true);
  assert.equal(isOperationalSourceModel({ model_id: 'uci_electricity_usage_1step', provenance_label: 'REAL_MEASURED' }), true);
  assert.equal(isOperationalSourceModel({ model_id: 'lbnl_boiler_anomaly', provenance_label: 'SIMULATED_BENCHMARK' }), false);
  assert.equal(isOperationalSourceModel({ model_id: 'openml_steam_output_flow_1step', provenance_label: 'SIMULATED_BENCHMARK' }), false);
});

test('forecast inference requires real provenance, finite prediction, unit and both timestamps', () => {
  const real = { provenance_label: 'REAL_MEASURED', prediction: 42, unit: 'kg/h', origin_timestamp: '2025-01-01T00:00:00', prediction_timestamp: '2025-01-01T00:01:00' };
  assert.equal(isVerifiedMeasuredPrediction(real), true);
  assert.equal(isVerifiedMeasuredPrediction({ ...real, provenance_label: 'SIMULATED_BENCHMARK' }), false);
  assert.equal(isVerifiedMeasuredPrediction({ ...real, prediction: Infinity }), false);
  assert.equal(isVerifiedMeasuredPrediction({ ...real, unit: null }), false);
});

test('forecast evaluation needs real provenance, chronological test split, target and unit', () => {
  const real = { provenance_label: 'REAL_MEASURED', evaluation_split: 'chronological_test', dataset_id: 'openml_41170', target_field: 'steam_output_flow', unit: 'kg/s' };
  assert.equal(isVerifiedMeasuredEvaluation(real), true);
  assert.equal(isVerifiedMeasuredEvaluation({ ...real, provenance_label: 'SIMULATED_BENCHMARK' }), false);
  assert.equal(isVerifiedMeasuredEvaluation({ ...real, evaluation_split: 'random_test' }), false);
  assert.equal(isVerifiedMeasuredEvaluation({ ...real, unit: null }), false);
});

test('Copilot synthetic what-if and simulated benchmark results are not displayable', () => {
  assert.equal(isEvidenceSupportedCopilotResult({ mode: 'SYNTHETIC_WHAT_IF' }), false);
  assert.equal(isEvidenceSupportedCopilotResult({ provenance_label: 'DIGITAL_TWIN_SYNTHETIC' }), false);
  assert.equal(isEvidenceSupportedCopilotResult({ provenance_label: 'SIMULATED_BENCHMARK' }), false);
  assert.equal(isEvidenceSupportedCopilotResult({ mode: 'INSUFFICIENT_VERIFIED_DATA', answer: 'Missing inputs.' }), true);
});

test('SteamGuard totals require matching variant, file, provenance and summary counts', () => {
  const report = { status: 'CANDIDATES_ONLY', provenance_label: 'REAL_MEASURED', source_file: 'data/processed/steamguard/uncompleted_anomalies.jsonl', data: {
    variant: 'uncompleted', total_count: 1, summary: { anomaly_event_count: 1 },
    events: [{ source_dataset: 'scidata_boiler', source_file: 'xinan_uncompleted_data.csv', source_sha256: '1d71829dab7f57b19a7609909a6fee2c5ef4a58863372b609065d99ada398a20', variant: 'uncompleted', provenance_label: 'REAL_MEASURED', detection_timestamp: '2022-03-27 14:28:54' }],
  } };
  assert.equal(isVerifiedSteamGuardReport(report, 'uncompleted', 'anomalies'), true);
  assert.equal(isVerifiedSteamGuardReport(report, 'completed', 'anomalies'), false);
  assert.equal(isVerifiedSteamGuardReport({ ...report, data: { ...report.data, total_count: 2 } }, 'uncompleted', 'anomalies'), false);
  assert.equal(isVerifiedSteamGuardReport({ ...report, provenance_label: 'DIGITAL_TWIN_SYNTHETIC' }, 'uncompleted', 'anomalies'), false);
  assert.equal(isVerifiedSteamGuardReport({ ...report, data: { ...report.data, events: [{ ...report.data.events[0], source_sha256: '0'.repeat(64) }] } }, 'uncompleted', 'anomalies'), false);
  const faults = { status: 'CANDIDATES_ONLY', provenance_label: 'REAL_MEASURED', source_file: 'data/processed/steamguard/uncompleted_sensor_faults.jsonl', data: {
    variant: 'uncompleted', total_count: 2, events_by_type: { stuck_sensor_candidate: 1, missing_reading: 1 },
    events: [{ source_dataset: 'scidata_boiler', source_file: 'xinan_uncompleted_data.csv', source_sha256: '1d71829dab7f57b19a7609909a6fee2c5ef4a58863372b609065d99ada398a20', variant: 'uncompleted', provenance_label: 'REAL_MEASURED', detection_timestamp: '2022-03-27 14:28:54' }],
  } };
  assert.equal(isVerifiedSteamGuardReport(faults, 'uncompleted', 'sensor_faults'), true);
  assert.equal(isVerifiedSteamGuardReport({ ...faults, data: { ...faults.data, total_count: 3 } }, 'uncompleted', 'sensor_faults'), false);
});

test('readiness does not surface stale simulated capability labels and 404 identifies its route', () => {
  assert.equal(measuredReadinessStatus({ status: 'INSUFFICIENT_REAL_DATA' }), 'INSUFFICIENT_REAL_DATA');
  assert.equal(measuredReadinessStatus({ status: 'SIMULATED_DATA_ONLY' }), 'MEASURED_READINESS_UNAVAILABLE');
  assert.equal(measuredReadinessStatus(undefined, 'route missing'), 'MEASURED_READINESS_UNAVAILABLE');
  assert.equal(describeApiFailure('Request failed (404)', '/api/v1', '/thermosync/measured-readiness'), 'API endpoint unavailable (404): /api/v1/thermosync/measured-readiness. No values from this endpoint are displayed.');
});

test('digital twin accepts only explicitly scoped historical public source records', () => {
  const response = { status: 'MEASURED_HISTORICAL_SOURCE_RECORDS', provenance_label: 'REAL_MEASURED', data: {
    source_scope: 'HISTORICAL_PUBLIC_DATASET_ROLES_NOT_CUSTOMER_PLANT_ASSETS', plant_telemetry: false,
    real_time_monitoring: false, telemetry: [{ value: 1 }],
  } };
  assert.equal(isHistoricalDatasetTelemetry(response), true);
  assert.equal(isHistoricalDatasetTelemetry({ ...response, data: { ...response.data, plant_telemetry: true } }), false);
  assert.equal(isHistoricalDatasetTelemetry({ ...response, provenance_label: 'DIGITAL_TWIN_SYNTHETIC' }), false);
  assert.equal(isHistoricalDatasetTelemetry({ ...response, status: 'MEASURED_HISTORICAL_TELEMETRY' }), false);
});
