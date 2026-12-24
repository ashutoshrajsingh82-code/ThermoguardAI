export function measuredOverviewObservations(overview: any): any[];
export function isOperationalSourceModel(row: any): boolean;
export function isVerifiedMeasuredPrediction(prediction: any): boolean;
export function isVerifiedMeasuredEvaluation(evaluation: any): boolean;
export function isEvidenceSupportedCopilotResult(result: any): boolean;
export function isVerifiedSteamGuardReport(report: any, variant: string, detector: 'anomalies' | 'sensor_faults'): boolean;
export function measuredReadinessStatus(response: any, error: string | undefined): string;
export function isHistoricalDatasetTelemetry(response: any): boolean;
export function describeApiFailure(message: string, base: string, path: string): string;
