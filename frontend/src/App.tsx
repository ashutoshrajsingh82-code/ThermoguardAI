import { Fragment, useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react';
import {
  Activity, AlertTriangle, ArrowDownRight, Bot, CheckCircle2,
  ChevronRight, CircleHelp, Clock3, Database, Factory, Flame, Gauge,
  LayoutDashboard, RefreshCw, Send, Shield, Waves, Zap,
} from 'lucide-react';
import { lazy, Suspense } from 'react';
import './style.css';
import './flow.css';
import { requestJson, clearApiCache } from './api.js';
import { SOURCE_FORECAST_MODELS, sourceForecastRequests } from './forecasting.js';
import { describeApiFailure, isEvidenceSupportedCopilotResult, isHistoricalDatasetTelemetry, isOperationalSourceModel, isVerifiedMeasuredEvaluation, isVerifiedMeasuredPrediction, isVerifiedSteamGuardReport, measuredOverviewObservations, measuredReadinessStatus } from './realDataPolicy.js';

const API = `${import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'}`;
const TrendChart = lazy(() => import('./charts').then(module => ({ default: module.TrendChart })));
const HistoryChart = lazy(() => import('./charts').then(module => ({ default: module.HistoryChart })));
const PredictionChart = lazy(() => import('./charts').then(module => ({ default: module.PredictionChart })));
const PerformanceComparisonChart = lazy(() => import('./charts').then(module => ({ default: module.PerformanceComparisonChart })));
type AnyRecord = Record<string, any>;
type Envelope = { status: string; data: AnyRecord; limitations?: string[]; missing_requirements?: string[]; message?: string; provenance_label?: string | null };
type View = 'overview' | 'steamguard' | 'thermosync' | 'forecasting' | 'optimisation' | 'quality' | 'copilot' | 'twin' | 'performance';

const navigation: { id: View; label: string; icon: typeof Activity }[] = [
  { id: 'overview', label: 'System overview', icon: LayoutDashboard },
  { id: 'steamguard', label: 'SteamGuard', icon: Shield },
  { id: 'thermosync', label: 'ThermoSync', icon: Flame },
  { id: 'forecasting', label: 'Demand forecasting', icon: Activity },
  { id: 'optimisation', label: 'Optimisation', icon: Zap },
  { id: 'quality', label: 'Data quality', icon: Database },
  { id: 'performance', label: 'Performance', icon: Gauge },
  { id: 'copilot', label: 'AI Copilot', icon: Bot },
  { id: 'twin', label: 'Digital twin', icon: Factory },
];

async function get(path: string): Promise<AnyRecord> { return requestJson<AnyRecord>(path, { base: API }); }
let healthRequest: Promise<AnyRecord> | undefined;
async function getHealthStatus(): Promise<AnyRecord> {
  if (!healthRequest) {
    const request = (async () => {
      const response = await fetch(`${API}/health`);
      const body = await response.json() as AnyRecord;
      if (response.status === 503 && body.status === 'degraded' && body.database === 'unavailable') return body;
      if (!response.ok) throw new Error(`Health request failed (${response.status})`);
      return body;
    })();
    healthRequest = request;
    void request.then(() => { if (healthRequest === request) healthRequest = undefined; }, () => { if (healthRequest === request) healthRequest = undefined; });
  }
  return healthRequest;
}

function number(value: unknown, digits = 1) {
  if (typeof value === 'string') return value;
  return typeof value === 'number' && Number.isFinite(value)
    ? new Intl.NumberFormat('en', { maximumFractionDigits: digits }).format(value)
    : '—';
}
function label(value: string) { return value.replaceAll('_', ' ').toLowerCase(); }

export default function App() {
  const [view, setView] = useState<View>('overview');
  const [reports, setReports] = useState<Record<string, any>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [variant, setVariant] = useState<'completed' | 'uncompleted'>('uncompleted');
  const [horizon, setHorizon] = useState(15);
  const [forecastModelId, setForecastModelId] = useState('openml_steam_output_flow_1step');
  const [question, setQuestion] = useState('Why is real demand forecasting unavailable?');
  const [copilotResult, setCopilotResult] = useState<AnyRecord | null>(null);
  const [copilotBusy, setCopilotBusy] = useState(false);

  const refresh = useCallback(async (force = false) => {
    setLoading(true);
    const requests: Record<string, string> = view === 'overview' ? {
      overview: '/system/overview', health: '/health',
      thermosync_readiness: '/thermosync/measured-readiness', optimisation_readiness: '/optimisation/measured-readiness',
      models: '/models/status', catalog: '/data-integration/datasets', capabilities: '/data-integration/capabilities',
    } : view === 'steamguard' ? {
      anomalies: `/steamguard/anomalies?variant=${variant}&limit=1000`,
      faults: `/steamguard/sensor-faults?variant=${variant}&limit=1000`,
    } : view === 'thermosync' ? {
      measured_thermosync: '/thermosync/measured-readiness',
    } : view === 'forecasting' ? (() => {
      const selected = sourceForecastRequests(forecastModelId);
      return { forecast: `/forecasting?horizon_minutes=${horizon}`, models: '/models/status', model_registry: '/models/registry',
        plant_demand_model: '/models/forecast/plant-thermal-demand/status',
        [`source_evaluation_${forecastModelId}`]: selected.evaluation,
        [`source_next_${forecastModelId}`]: selected.next };
    })() : view === 'optimisation' ? {
      measured_optimisation: '/optimisation/measured-readiness',
    } : view === 'quality' ? {
      quality: '/data-quality', catalog: '/data-integration/datasets', capabilities: '/data-integration/capabilities',
    } : view === 'twin' ? { measured_twin: '/digital-twin/measured-state' } : view === 'performance' ? {
      performance_benchmarks: '/performance/benchmarks', performance_runtime: '/performance/runtime',
    } : {};
    const entries = await Promise.all(Object.entries(requests).map(async ([key, path]) => {
      try { return [key, { value: key === 'health' ? await getHealthStatus() : await requestJson(path, { base: API, force }) }] as const; }
      catch (error) {
        const message = error instanceof Error ? error.message : 'Request unavailable';
        return [key, { error: describeApiFailure(message, API, path) }] as const;
      }
    }));
    const next: Record<string, any> = {}; const failed: Record<string, string> = {};
    for (const [key, result] of entries) {
      if ('value' in result) next[key] = result.value;
      else failed[key] = result.error;
    }
    setReports(previous => ({ ...previous, ...next }));
    setErrors(previous => {
      const updated = { ...previous };
      for (const key of Object.keys(requests)) delete updated[key];
      return { ...updated, ...failed };
    });
    setLoading(false);
  }, [view, horizon, forecastModelId, variant]);

  useEffect(() => { void refresh(); }, [refresh]);

  async function askCopilot(event: FormEvent) {
    event.preventDefault(); setCopilotBusy(true); setCopilotResult(null);
    try {
      const response = await requestJson<AnyRecord>('/copilot/ask', { base: API, method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question }),
      });
      setCopilotResult(response);
    } catch (error) { setCopilotResult({ error: error instanceof Error ? error.message : 'Copilot unavailable' }); }
    finally { setCopilotBusy(false); }
  }

  const title = navigation.find(item => item.id === view)?.label ?? 'System overview';

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark"><Flame size={19}/></span><span>THERMOGUARD<small>ENERGY INTELLIGENCE</small></span></div>
      <div className="nav-caption">PLANT WORKSPACE</div>
      <nav>{navigation.map(item => <button key={item.id} onClick={() => setView(item.id)} className={view === item.id ? 'nav-item active' : 'nav-item'}><item.icon size={17}/><span>{item.label}</span>{view === item.id && <ChevronRight size={14}/>}</button>)}</nav>
      <div className="sidebar-foot"><span className="status-dot amber"/> Offline data mode<small>No industrial connection</small></div>
    </aside>
    <main className="main-area">
      <header className="topbar"><div><div className="breadcrumb">THERMOGUARD AI <span>/</span> OPERATIONS</div><h1>{title}</h1></div><div className="top-actions"><span className="artifact-badge"><Clock3 size={14}/> STATIC AUDIT ARTIFACTS</span><button className="icon-button" onClick={() => { clearApiCache(); void refresh(true); }} aria-label="Refresh reports"><RefreshCw size={16}/></button><div className="user-mark">TG</div></div></header>
      {loading && !Object.keys(reports).length && <div className="loading-card">Loading audited reports…</div>}
      {view === 'overview' && <Overview data={reports.overview} onNavigate={setView} error={errors.overview} health={reports.health} models={reports.models} catalog={reports.catalog} capabilities={reports.capabilities} thermosyncReadiness={reports.thermosync_readiness} optimisationReadiness={reports.optimisation_readiness} readinessErrors={errors}/>}
      {view === 'steamguard' && <SteamGuard anomalies={reports.anomalies} faults={reports.faults} variant={variant} setVariant={setVariant} errors={errors}/>}
      {view === 'thermosync' && <ThermoSync measured={reports.measured_thermosync} errors={errors}/>}
      {view === 'forecasting' && <Forecasting report={reports.forecast} plantDemand={reports.plant_demand_model} models={reports.models} registry={reports.model_registry?.models ?? []} horizon={horizon} setHorizon={setHorizon} error={errors.forecast || errors.models || errors.plant_demand_model || errors.model_registry} modelId={forecastModelId} setModelId={setForecastModelId} evaluation={reports[`source_evaluation_${forecastModelId}`]} inference={reports[`source_next_${forecastModelId}`]} evaluationError={errors[`source_evaluation_${forecastModelId}`]} inferenceError={errors[`source_next_${forecastModelId}`]} loading={loading}/>}
      {view === 'optimisation' && <Optimisation measured={reports.measured_optimisation} errors={errors.optimisation || errors.allocation || errors.measured_optimisation}/>}
      {view === 'quality' && <DataQuality report={reports.quality} catalog={reports.catalog} capabilities={reports.capabilities} error={errors.quality || errors.catalog || errors.capabilities}/>}
      {view === 'performance' && <Performance benchmarks={reports.performance_benchmarks} runtime={reports.performance_runtime} error={errors.performance_benchmarks || errors.performance_runtime}/>}
      {view === 'copilot' && <Copilot question={question} setQuestion={setQuestion} ask={askCopilot} busy={copilotBusy} result={copilotResult}/>}
      {view === 'twin' && <Twin measured={reports.measured_twin} error={errors.measured_twin}/>}
      <footer className="app-footer"><span>THERMOGUARD AI <b>·</b> READ-ONLY ANALYTICS</span><span>API <i className={Object.keys(errors).length ? 'status-dot amber' : 'status-dot green'}/>{Object.keys(errors).length ? 'Partial report availability' : 'Connected to local report API'}</span></footer>
    </main>
  </div>;
}

function PageIntro({ kicker, title, subtitle, right }: { kicker: string; title: string; subtitle: string; right?: ReactNode }) {
  return <div className="page-intro"><div><div className="eyebrow">{kicker}</div><h2>{title}</h2><p>{subtitle}</p></div>{right}</div>;
}
function ErrorNotice({ message }: { message?: string }) { return message ? <div className="error-notice"><AlertTriangle size={16}/>{message}</div> : null; }
function Status({ children, kind = 'neutral' }: { children: ReactNode; kind?: 'good' | 'warning' | 'critical' | 'unavailable' | 'neutral' | 'synthetic' }) { return <span className={`status-chip ${kind}`}>{children}</span>; }
function Panel({ title, subtitle, children, action }: { title: string; subtitle?: string; children: ReactNode; action?: ReactNode }) { return <section className="panel"><div className="panel-heading"><div><h3>{title}</h3>{subtitle && <p>{subtitle}</p>}</div>{action}</div>{children}</section>; }
function Metric({ label: text, value, unit, note, icon: Icon, tone = 'teal' }: { label: string; value: unknown; unit: string; note: string; icon: typeof Gauge; tone?: string }) { return <article className="metric-card"><div className="metric-label">{text}<span className={`metric-icon ${tone}`}><Icon size={17}/></span></div><div className="metric-value">{number(value)}<small>{unit}</small></div><div className="metric-note">{note}</div></article>; }
function Empty({ title, body, kind = 'warning' }: { title: string; body: string; kind?: string }) { return <div className={`empty-state ${kind}`}><CircleHelp size={20}/><div><b>{title}</b><p>{body}</p></div></div>; }

function Overview({ data, onNavigate, error, health, models, catalog, capabilities, thermosyncReadiness, optimisationReadiness, readinessErrors }: { data?: AnyRecord; onNavigate: (view: View) => void; error?: string; health?: AnyRecord; models?: AnyRecord; catalog?: AnyRecord; capabilities?: AnyRecord; thermosyncReadiness?: Envelope; optimisationReadiness?: Envelope; readinessErrors: Record<string, string> }) {
  const sourceObservations = measuredOverviewObservations(data);
  const datasets = catalog?.data?.datasets ?? [];
  const modelExperiments = Object.values(models?.experiments ?? {}) as AnyRecord[];
  const capabilityRows = capabilities?.data?.features ?? capabilities?.data?.capabilities ?? [];
  const capability = (id: string) => capabilityRows.find((item: AnyRecord) => item.feature_id === id);
  const capabilityKind = (id: string) => { const status = capability(id)?.status; return status === 'REAL_DATA_READY' ? 'good' : status === 'SIMULATED_DATA_ONLY' ? 'synthetic' : status === 'PARTIALLY_SUPPORTED' ? 'warning' : 'unavailable'; };
  const capabilityLabel = (id: string) => capability(id)?.status ?? 'AUDIT STATUS UNAVAILABLE';
  const readinessStatus = (response: Envelope | undefined, error: string | undefined) => measuredReadinessStatus(response, error);
  const readinessDetail = (response: Envelope | undefined, error: string | undefined) => error
    ? 'Measured readiness endpoint unavailable; no capability is inferred from scenario metadata.'
    : response?.message ?? response?.missing_requirements?.join('; ') ?? 'Measured inputs are not currently available.';
  const measuredKind = (response?: Envelope) => response?.status === 'READY' ? 'good' : 'unavailable';
  const ready = capabilityRows.filter((x: AnyRecord) => x.status === 'REAL_DATA_READY').length;
  return <><PageIntro kicker="PLANT STATUS" title="Energy system overview" subtitle="A consolidated view of verified measured evidence and data readiness." right={<Status kind="unavailable">NO LIVE CONNECTION</Status>}/><ErrorNotice message={error}/>
    <div className="metric-grid">
      <Metric label="Plant external thermal supply" value="Unavailable" unit="" note="INSUFFICIENT_VERIFIED_DATA · no site measurement" icon={Flame}/>
      <Metric label="Plant recoverable waste heat" value="Unavailable" unit="" note="INSUFFICIENT_VERIFIED_DATA · no measured source/load pair" icon={Waves} tone="gold"/>
      <Metric label="Plant thermal demand" value="Unavailable" unit="" note="INSUFFICIENT_VERIFIED_DATA · no verified plant target" icon={Gauge} tone="blue"/>
      <Metric label="Observed energy reduction" value="Unavailable" unit="" note="INSUFFICIENT_VERIFIED_DATA · no measured comparison" icon={ArrowDownRight} tone="green"/>
    </div>
    <div className="content-grid overview-grid">
      <Panel title="System readiness" subtitle="Capability states from current measured-data readiness"><div className="readiness-list"><Readiness icon={Shield} title="SteamGuard" status={capabilityLabel('steam_anomaly_detection')} kind={capabilityKind('steam_anomaly_detection')} detail={capability('steam_anomaly_detection')?.operational_status ?? 'Audit capability evidence unavailable'} onClick={() => onNavigate('steamguard')}/><Readiness icon={Flame} title="ThermoSync" status={readinessStatus(thermosyncReadiness, readinessErrors.thermosync_readiness)} kind={measuredKind(thermosyncReadiness)} detail={readinessDetail(thermosyncReadiness, readinessErrors.thermosync_readiness)} onClick={() => onNavigate('thermosync')}/><Readiness icon={Activity} title="Demand forecast" status={capabilityLabel('boiler_demand_forecasting')} kind={capabilityKind('boiler_demand_forecasting')} detail={capability('boiler_demand_forecasting')?.operational_status ?? 'Audit capability evidence unavailable'} onClick={() => onNavigate('forecasting')}/><Readiness icon={Zap} title="Optimisation" status={readinessStatus(optimisationReadiness, readinessErrors.optimisation_readiness)} kind={measuredKind(optimisationReadiness)} detail={readinessDetail(optimisationReadiness, readinessErrors.optimisation_readiness)} onClick={() => onNavigate('optimisation')}/></div></Panel>
    </div>
      <Panel title="Audited data & model status" subtitle="Verified source series · static historical records, not live plant telemetry"><div className="quality-notes"><p><Database size={15}/> {datasets.length || '—'} dataset groups in the local audited catalogue.</p>{sourceObservations.map((row: AnyRecord) => <p key={`${row.dataset_id}/${row.field}`}><Clock3 size={15}/> Latest stored {row.meaning ?? row.field}: {number(row.value, 3)} {row.unit} at {row.timestamp} · {row.dataset_id} · {row.freshness_status ?? 'historical static'} · {row.source_file ?? 'source unavailable'}.</p>)}{!sourceObservations.length && <p><AlertTriangle size={15}/> No verified measured source observations are available for display.</p>}<p><Activity size={15}/> {modelExperiments.filter(x => x.status === 'TRAINED').length} source-specific trained models reported; none is a plant demand model.</p><p><CheckCircle2 size={15}/> {ready} capabilities marked REAL_DATA_READY in the evidence matrix.</p><p><Gauge size={15}/> API/database health: {health?.status ?? 'unavailable'} / {health?.database ?? 'unknown'}.</p></div></Panel>
    <div className="disclaimer-strip"><AlertTriangle size={16}/><span>{data?.limitations?.[0] ?? 'Verified plant measurements are unavailable; no operational values are substituted.'}</span><Status kind="unavailable">NO LIVE CONNECTION</Status></div>
  </>;
}
function Readiness({ icon: Icon, title, status, kind, detail, onClick }: { icon: typeof Shield; title: string; status: string; kind: any; detail: string; onClick: () => void }) { return <button className="readiness-row" onClick={onClick}><span className="readiness-icon"><Icon size={16}/></span><span className="readiness-text"><b>{title}<small>{detail}</small></b></span><Status kind={kind}>{status}</Status><ChevronRight size={15}/></button>; }
function SteamGuard({ anomalies, faults, variant, setVariant, errors }: { anomalies?: Envelope; faults?: Envelope; variant: string; setVariant: (value: 'completed' | 'uncompleted') => void; errors: Record<string, string> }) {
  const [signal, setSignal] = useState('all'); const [from, setFrom] = useState(''); const [to, setTo] = useState('');
  const [series, setSeries] = useState<AnyRecord | null>(null); const [seriesError, setSeriesError] = useState('');
  const chartSignal = signal === 'all' ? '' : signal;
  useEffect(() => { let active = true; setSeries(null); setSeriesError(''); if (!chartSignal) return () => { active = false; }; const filters = new URLSearchParams({ variant, limit: '120' }); if (from) filters.set('from_date', from); if (to) filters.set('to_date', to); get(`/steamguard/series/${encodeURIComponent(chartSignal)}?${filters}`).then(x => active && setSeries(x.data)).catch(e => active && setSeriesError(e.message)); return () => { active = false; }; }, [chartSignal, variant, from, to]);
  const anomalyReportValid = isVerifiedSteamGuardReport(anomalies, variant, 'anomalies');
  const faultReportValid = isVerifiedSteamGuardReport(faults, variant, 'sensor_faults');
  const anomalyData = anomalies?.data ?? {}; const faultData = faults?.data ?? {};
  const rawEvents = anomalyReportValid ? anomalyData.events : []; const rawFaults = faultReportValid ? faultData.events : [];
  const filter = (rows: AnyRecord[]) => rows.filter(e => (signal === 'all' || e.affected_signal === signal) && (!from || String(e.detection_timestamp ?? '') >= from) && (!to || String(e.detection_timestamp ?? '') <= `${to}T23:59:59`));
  const allSignals = useMemo(() => [...new Set([...rawEvents, ...rawFaults].filter((x: AnyRecord) => x.original_tag && x.original_tag !== 'unknown_signal' && x.original_tag !== 'timestamp_parsed').map((x: AnyRecord) => x.original_tag))] as string[], [rawEvents, rawFaults]);
  const events = useMemo(() => filter(rawEvents), [rawEvents, signal, from, to]);
  const faultEvents = useMemo(() => filter(rawFaults), [rawFaults, signal, from, to]);
  const trends = useMemo(() => {
    const count: Record<string, { day: string; anomalies: number; faults: number }> = {};
    for (const [rows, field] of [[events, 'anomalies'], [faultEvents, 'faults']] as const) for (const item of rows) {
      const date = String(item.detection_timestamp ?? '').slice(0, 10) || 'unknown';
      count[date] ??= { day: date, anomalies: 0, faults: 0 }; count[date][field]++;
    }
    return Object.values(count).sort((a, b) => a.day.localeCompare(b.day));
  }, [events, faultEvents]);
  return <><PageIntro kicker="STEAMGUARD · PHASE 5" title="Anomalies & sensor health" subtitle="Past-only statistical candidates from the separate measured boiler variants." right={<select className="select-control" value={variant} onChange={e => setVariant(e.target.value as any)}><option value="uncompleted">Uncompleted source</option><option value="completed">Completed source</option></select>}/>
    <div className="disclaimer-strip warning-strip"><AlertTriangle size={16}/><span>Candidate detections are not confirmed failures. Counts are candidate event rows for the selected 2025 Scientific Data variant, not unique equipment faults. Tag meanings and units remain unresolved; source timestamps are timezone-unspecified.</span><Status kind="warning">ADVISORY ONLY</Status></div>
    {(anomalies && !anomalyReportValid || faults && !faultReportValid) && <ErrorNotice message="SteamGuard event provenance, selected variant, source file, or summary count did not validate. Affected counts and events are suppressed."/>}
    <div className="metric-grid three"><Metric label="Anomaly candidate events" value={anomalyReportValid ? anomalyData.total_count : 'Unavailable'} unit={anomalyReportValid ? 'events' : ''} note={anomalyReportValid ? `REAL_MEASURED · extracted xinan_${variant}_data.csv · source ZIP checksum and extraction match audited · ${anomalyData.summary?.range?.[0] ?? 'time range unavailable'} to ${anomalyData.summary?.range?.[1] ?? 'time range unavailable'} · naive source time` : 'Provenance or summary mismatch; count suppressed'} icon={Activity} tone="gold"/><Metric label="Sensor fault candidate events" value={faultReportValid ? faultData.total_count : 'Unavailable'} unit={faultReportValid ? 'events' : ''} note={faultReportValid ? `REAL_MEASURED · extracted xinan_${variant}_data.csv · source ZIP checksum and extraction match audited · heuristic rows, not unique faults` : 'Provenance or summary mismatch; count suppressed'} icon={Shield} tone="blue"/><Metric label="Signals quality" value="Unverified" unit="" note="No tag-to-equipment map" icon={CircleHelp} tone="green"/></div>
    <div className="content-grid"><Panel title="Selected operational signal" subtitle={`${variant} · ${chartSignal || 'choose a signal filter to display a matching series'} · same REAL_MEASURED dataset as the event reports`}><ErrorNotice message={seriesError}/>{series?.records ? <><div className="dataset-stat"><span>{series.dataset_id} · original tag {series.original_tag} · {series.timestamp_field} · {series.sampling_interval_seconds}s · {series.source_file}</span><Status kind="warning">UNIT {series.unit_status}</Status></div><Suspense fallback={<div className="chart-wrap"/>}><HistoryChart data={series.records.map((r: AnyRecord) => ({timestamp: r.timestamp, value: r.value}))} unit={series.unit ?? 'unit unverified'}/></Suspense></> : !seriesError && <Empty title="Select a signal to chart" body="The series chart uses only the selected original tag from the same completed/uncompleted variant as the event lists." kind="neutral"/>}</Panel><Panel title="Recent candidate trend" subtitle="Filtered daily counts from returned candidate event rows (tail limit 1,000 per detector) · source-local timestamps are timezone-unspecified · not live">{trends.length ? <Suspense fallback={<div className="chart-wrap"/>}><TrendChart data={trends}/></Suspense> : <Empty title="No event trend available" body="No provenance-validated candidate events matched these filters." kind="neutral"/>}</Panel>
      <Panel title="Detection interpretation" subtitle="How to read these reports"><div className="method-card"><div className="method-icon warning"><Activity size={17}/></div><div><b>Process anomaly candidates</b><p>Each reading is compared with a window of prior samples. Scores are screening statistics, not fault probabilities.</p></div></div><div className="method-card"><div className="method-icon blue"><Shield size={17}/></div><div><b>Sensor-quality candidates</b><p>Stuck, sudden-change and drift flags can also reflect real process behaviour.</p></div></div><div className="method-foot">Source: 2025 Scientific Data boiler archive · {variant} variant · REAL_MEASURED historical source dataset, not this plant</div></Panel></div>
    <Panel title="Event filters" subtitle={`Filter ${variant} ${anomalyReportValid ? anomalyData.events?.[0]?.source_dataset ?? 'scidata_boiler' : 'unverified source'} advisory events; selected signal also drives the chart`}><div className="suggestion-row"><select className="select-control" value={signal} onChange={e => setSignal(e.target.value)}><option value="all">All signals (chart paused)</option>{allSignals.map(x => <option key={x}>{x}</option>)}</select><label className="field-label">From <input className="select-control" type="date" value={from} onChange={e => setFrom(e.target.value)}/></label><label className="field-label">To <input className="select-control" type="date" value={to} onChange={e => setTo(e.target.value)}/></label><button onClick={() => { setSignal('all'); setFrom(''); setTo(''); }}>Clear filters</button></div></Panel>
    <div className="content-grid tables-grid"><EventTable title="Anomaly candidates · selected operational source" events={events} error={errors.anomalies}/><EventTable title="Sensor-quality candidates · selected operational source" events={faultEvents} error={errors.faults}/></div>
  </>;
}
function EventTable({ title, events, error }: { title: string; events: AnyRecord[]; error?: string }) {
  const [expanded, setExpanded] = useState<string | null>(null);
  return <Panel title={title} subtitle={`${events.length} matching heuristic candidates · select source evidence for details`}><ErrorNotice message={error}/>{events.length ? <div className="table-scroll"><table><thead><tr><th>Time</th><th>Original tag</th><th>Type</th><th>Candidate level</th><th>Evidence score (not probability)</th></tr></thead><tbody>{events.slice(-30).reverse().map((event, i) => {
    const id = `${event.source_row_number}-${i}`;
    return <Fragment key={id}><tr onClick={() => setExpanded(expanded === id ? null : id)}><td>{event.detection_timestamp ?? '—'}</td><td><code>{event.original_tag ?? event.affected_signal ?? 'unattributed'}</code></td><td>{label(event.detection_type ?? event.category ?? 'candidate')}</td><td><Status kind={event.severity === 'high' ? 'critical' : 'warning'}>{event.severity ?? 'candidate'}</Status></td><td>{event.observed_evidence?.standardized_deviation_score !== undefined && event.observed_evidence?.standardized_deviation_score !== null ? `score ${number(event.observed_evidence.standardized_deviation_score, 2)}` : event.method ?? 'Heuristic rule'}</td></tr>{expanded === id && <tr><td colSpan={5}><div className="quality-notes"><p>Source dataset: {event.source_dataset ?? 'unavailable'} · source file: {event.source_file ?? 'unavailable'} · SHA-256: <code>{event.source_sha256 ?? 'unavailable'}</code></p><p>Original tag: <code>{event.original_tag ?? 'unattributed'}</code> · verified meaning: {event.verified_meaning ?? 'unverified'} · meaning status: {event.meaning_status ?? 'unverified'} · unit status: {event.unit_status ?? 'unverified'}</p><p>Timestamp: {event.source_timestamp ?? event.detection_timestamp ?? 'unavailable'} · provenance: {event.provenance_label ?? 'unavailable'} · variant: {event.variant ?? 'unavailable'}</p><p>Method: {event.method ?? 'Not specified'}</p><p>Evidence: <code>{JSON.stringify(event.observed_evidence ?? {})}</code></p><p>Limitations: {event.data_limitations ?? (Array.isArray(event.limitations) ? event.limitations.join('; ') : event.limitations ?? 'Heuristic candidate only; not a confirmed failure or probability.')}</p></div></td></tr>}</Fragment>;
  })}</tbody></table></div> : <Empty title="No events returned" body="The selected report has no rows or could not be loaded." kind="neutral"/>}</Panel>;
}
function ThermoSync({ measured, errors }: { measured?: Envelope; errors: Record<string, string> }) {
  const report = measured?.data ?? {};
  return <><PageIntro kicker="THERMOSYNC · PHASE 6" title="Heat source-to-load matching" subtitle="Measured inventories include only verified source and load records."/><ErrorNotice message={errors.measured_thermosync}/>
    <Panel title="Measured inventory" subtitle="Each included quantity requires independent field-level provenance and validated units"><div className="dataset-stat"><span>{measured?.status ?? 'MEASURED INPUT STATUS UNAVAILABLE'}</span><Status kind="unavailable">{report.source_inventory?.length ?? 0} verified sources · {report.load_inventory?.length ?? 0} verified loads</Status></div><p className="table-note">Only audited measured records are eligible. No twin or benchmark values are substituted.</p><div className="content-grid thermo-grid"><div><h4>Verified heat sources</h4>{report.source_inventory?.length ? report.source_inventory.map((x: AnyRecord) => <div className="dataset-stat" key={x.source_id}><span>{x.source_id}</span><small>{x.equipment_id} · {x.provenance_label}</small></div>) : <Empty title="No verified measured heat sources" body="Required: identified source boundary, timestamped temperatures, supported flow and heat capacity or measured power, operating schedule, quality status and provenance." kind="neutral"/>}</div><div><h4>Verified thermal loads</h4>{report.load_inventory?.length ? report.load_inventory.map((x: AnyRecord) => <div className="dataset-stat" key={x.load_id}><span>{x.load_id}</span><small>{x.equipment_id} · {x.provenance_label}</small></div>) : <Empty title="No verified measured thermal loads" body="Required: identified load boundary, timestamped demand, required temperatures, operating schedule, quality status and provenance." kind="neutral"/>}</div></div></Panel>
    <Panel title="Measured pair audit" subtitle="Rejected candidates show missing or incompatible evidence; no recovery calculation is run">{report.rejected_pairs?.length ? <div className="table-scroll"><table><thead><tr><th>Candidate pair</th><th>Status</th><th>Calculation</th><th>Missing measurements / rejection evidence</th></tr></thead><tbody>{report.rejected_pairs.map((pair: AnyRecord) => <tr key={pair.pair_id}><td><code>{pair.pair_id}</code></td><td><Status kind="unavailable">{pair.status}</Status></td><td>{pair.calculation_performed ? 'Performed' : 'Not performed'}</td><td><ul>{(pair.missing_measurements ?? []).map((item: string) => <li key={item}>{item}</li>)}</ul></td></tr>)}</tbody></table></div> : <Empty title="No validated source-load pairs" body="No measured source and load pair currently satisfies the identity, unit, temporal, temperature and capacity requirements." kind="neutral"/>}</Panel>
    <Panel title="Plant recovery potential" subtitle="Measured mode only"><div className="dataset-stat"><span>Status</span><Status kind="unavailable">{report.plant_recovery_potential?.status ?? 'INSUFFICIENT_VERIFIED_DATA'}</Status></div><p className="table-note">Power: unavailable · Energy: unavailable. No recovery value is calculated from synthetic inputs.</p><p className="table-note">Required constraints include temperature compatibility, timestamp and schedule overlap, heat-capacity rate or thermal power, exchanger effectiveness, source depletion, and verified provenance.</p></Panel>
  </>;
}

function Forecasting({ report, plantDemand, models, registry, horizon, setHorizon, error, modelId, setModelId, evaluation, inference, evaluationError, inferenceError, loading }: { report?: Envelope; plantDemand?: Envelope; models?: AnyRecord; registry: AnyRecord[]; horizon: number; setHorizon: (n: number) => void; error?: string; modelId: string; setModelId: (id: string) => void; evaluation?: AnyRecord; inference?: AnyRecord; evaluationError?: string; inferenceError?: string; loading: boolean }) {
  const plantData = plantDemand?.data ?? {};
  const plantHorizon = plantData.horizons?.[String(horizon)];
  const plantTest = plantHorizon?.metrics_by_partition?.test ?? {};
  const plantRows = plantTest.test_predictions ?? [];
  const plantReady = plantDemand?.status === 'TRAINED'
    && plantDemand.provenance_label === 'REAL_MEASURED'
    && typeof plantData.target_field === 'string'
    && typeof plantData.target_unit === 'string'
    && typeof plantData.dataset_id === 'string';
  const experiments = models?.experiments ?? {};
  const item = experiments[modelId];
  const operationalRegistry = registry.filter(isOperationalSourceModel);
  const evaluationIsMeasured = isVerifiedMeasuredEvaluation(evaluation);
  const rows = evaluationIsMeasured ? evaluation?.historical_test_predictions ?? [] : [];
  const metrics = evaluationIsMeasured ? evaluation?.test_metrics ?? {} : {};
  return <><PageIntro kicker="PHASE 7" title="Thermal demand forecasting" subtitle="Forecast horizons are available only after a verified demand target is registered." right={<select className="select-control" value={horizon} onChange={e => setHorizon(Number(e.target.value))}><option value={15}>15 minutes</option><option value={30}>30 minutes</option><option value={60}>60 minutes</option></select>}/><ErrorNotice message={error}/>
    <div className="forecast-gate"><div className="gate-mark"><AlertTriangle size={23}/></div><div><Status kind={plantReady ? 'good' : 'unavailable'}>{plantDemand?.status ?? report?.status ?? 'INSUFFICIENT_VERIFIED_TARGET'}</Status><h3>{plantReady ? 'Verified plant-demand model evaluated' : 'No verified plant-demand forecast is available'}</h3><p>{plantReady ? `Target: ${plantData.target_field} · ${plantData.target_unit} · dataset ${plantData.dataset_id}. The values below are chronological held-out evaluation results, not live predictions.` : 'No canonical field is explicitly registered and verified as plant thermal demand with known units and suitable timestamps. Boiler steam output and UCI electrical consumption remain separate source-specific models.'}</p></div></div>
    <div className="metric-grid three">{[15, 30, 60].map((minutes, index) => { const item = plantData.horizons?.[String(minutes)]; return <Metric key={minutes} label={`${minutes}-minute horizon`} value={item?.horizon_steps ?? 'Unavailable'} unit={item?.horizon_steps ? 'samples' : ''} note={item?.sampling_interval_seconds ? `${item.sampling_interval_seconds} s target cadence` : 'No verified target / sample offset'} icon={Clock3} tone={['gold', 'blue', 'green'][index]}/>; })}</div>
    <Panel title="Plant-specific thermal-demand evaluation" subtitle={`Verified target · ${horizon}-minute horizon · chronological test partition`}>
      {plantReady && plantHorizon ? <><div className="dataset-stat"><span>Target {plantData.target_field} · {plantData.target_unit} · {plantData.dataset_id} · {plantHorizon.horizon_steps} samples at {plantHorizon.sampling_interval_seconds}s</span><Status kind="good">REAL_MEASURED</Status></div>{plantRows.length ? <Suspense fallback={<div className="chart-wrap"/>}><PredictionChart data={plantRows.map((row: AnyRecord) => ({ prediction_timestamp: row.target_timestamp, actual: row.actual, prediction: row.predictions?.random_forest }))} unit={plantData.target_unit}/></Suspense> : <Empty title="No test predictions available" body="The registered target has no held-out prediction rows for this horizon." kind="neutral"/>}<div className="quality-notes">{Object.entries(plantTest).filter(([name, value]) => name !== 'test_predictions' && typeof value === 'object' && value !== null).map(([name, metric]: [string, any]) => <p key={name}><Activity size={15}/> {label(name)} · n={metric.n ?? 0} · MAE {number(metric.mae, 4)} · RMSE {number(metric.rmse, 4)} · R² {number(metric.r_squared, 4)} · MAPE {number(metric.mape_pct, 3)}%</p>)}</div><p className="table-note">Past-only features through prediction origin. Test rows are ordered chronologically. No live demand prediction is implied.</p></> : <Empty title={plantDemand?.status ?? 'INSUFFICIENT_VERIFIED_TARGET'} body={plantData.reason ?? plantDemand?.limitations?.join(' ') ?? 'A target must be explicitly registered and verified in canonical_real_fields.json before any plant-specific model or metrics are produced.'}/>}</Panel>
    <Panel title="Source-specific one-step forecasting" subtitle="Select one audited source model. This selector does not change the plant-demand gate." action={<select className="select-control" aria-label="Source forecast dataset and model" value={modelId} onChange={e => setModelId(e.target.value)}>{Object.entries(SOURCE_FORECAST_MODELS as Record<string, { label: string; horizonMinutes: number }>).map(([id, option]) => <option key={id} value={id}>{option.label}</option>)}</select>}>
      <ErrorNotice message={item?.status !== 'TRAINED' ? `${item?.status ?? 'Model status unavailable'}${item?.reason ? `: ${item.reason}` : ''}` : undefined}/>
      {loading && !inference && !evaluation && <div className="loading-card">Loading selected source model…</div>}
      {inferenceError && <ErrorNotice message={`Latest one-step inference unavailable: ${inferenceError}`}/>}
      {evaluationError && <ErrorNotice message={`Held-out evaluation unavailable: ${evaluationError}`}/>}
      {isVerifiedMeasuredPrediction(inference) && inference && <div className="dataset-stat"><span>Last stored observation: {inference.origin_timestamp} · next one-step prediction: {number(inference.prediction, 3)} {inference.unit} · prediction time {inference.prediction_timestamp}</span><Status kind="good">REAL_MEASURED</Status></div>}
      <div className="dataset-stat"><span>Target: {evaluation?.target ?? item?.target ?? 'Unavailable'} · {evaluation?.unit ?? item?.target_unit ?? 'unit unavailable'} · {evaluation?.sampling_interval_seconds ?? item?.sampling_interval_seconds ?? '—'} s per sample</span><Status kind={evaluation?.provenance_label === 'REAL_MEASURED' ? 'good' : 'neutral'}>{evaluation?.provenance_label ?? item?.provenance_label ?? 'UNAVAILABLE'}</Status></div>
      <div className="dataset-stat"><span>Model: {evaluation?.model_type ?? item?.model_type ?? 'Unavailable'} · version {evaluation?.model_version ?? item?.model_version ?? '—'} · dataset {evaluation?.dataset_id ?? item?.dataset_id ?? '—'}</span><Status kind={evaluation?.status === 'COMPLETED' ? 'good' : 'neutral'}>{evaluation?.status ?? item?.status ?? 'UNAVAILABLE'}</Status></div>
      {rows.length ? <Suspense fallback={<div className="chart-wrap"/>}><PredictionChart data={rows} unit={evaluation?.unit}/></Suspense> : <Empty title={evaluationError ? 'Evaluation unavailable' : 'No held-out evaluation observations'} body={evaluationError ?? 'Actual versus predicted values are shown only for stored chronological test-partition records.'} kind="neutral"/>}
      {Object.keys(metrics).length ? <div className="quality-notes">{Object.entries(metrics).filter(([, vals]) => typeof vals === 'object' && vals !== null && ('mae' in vals || 'rmse' in vals)).map(([name, vals]: [string, any]) => <p key={name}><Activity size={15}/> {evaluation?.evaluation_split ?? 'chronological_test'} · {label(name)} · MAE {number(vals?.mae, 3)} · RMSE {number(vals?.rmse, 3)} · R² {number(vals?.r_squared, 3)} · target {evaluation?.target_field ?? '—'} · {evaluation?.unit ?? ''}</p>)}</div> : <p className="table-note">Evaluation metrics unavailable.</p>}
      <p className="table-note">One sample ahead only: {SOURCE_FORECAST_MODELS[modelId as keyof typeof SOURCE_FORECAST_MODELS]?.horizonMinutes} minute(s) at the model’s source cadence. No multi-horizon support. This source series is not plant steam demand or thermal demand. Timestamp timezone is not assigned.</p>
    </Panel>
    <Panel title="Model registry and readiness" subtitle="Artifact-backed real measured source models and the gated plant target"><div className="table-scroll"><table><thead><tr><th>Model</th><th>Task / target</th><th>Dataset / provenance</th><th>Version</th><th>Readiness</th></tr></thead><tbody>{operationalRegistry.map((row: AnyRecord) => <tr key={row.model_id}><td>{row.model_name}<small>{row.model_id}</small></td><td>{row.task ?? row.target ?? 'Unavailable'}</td><td>{row.dataset_id ?? 'Not registered'}<small>{row.provenance_label ?? row.dataset_type ?? 'unresolved'}</small></td><td>{row.version ?? '—'}</td><td>{row.readiness ?? row.status}</td></tr>)}</tbody></table></div>{!operationalRegistry.length && <Empty title="No verified source model registry rows" body="Operational model status is unavailable for real measured source datasets." kind="neutral"/>}<p className="table-note">OpenML steam-output and UCI electricity models remain source-specific; neither is plant thermal demand. Plant demand remains gated until a verified target is registered.</p></Panel>
  </>;
}

function Optimisation({ measured, errors }: { measured?: Envelope; errors?: string }) {
  const [measuredResult, setMeasuredResult] = useState<AnyRecord | null>(null); const [measuredBusy, setMeasuredBusy] = useState(false); const [measuredError, setMeasuredError] = useState('');
  const measuredSources = measured?.data?.source_inventory ?? []; const measuredLoads = measured?.data?.load_inventory ?? [];
  const measuredCanRun = measured?.data?.available === true && measuredSources.length > 0 && measuredLoads.length > 0;
  const runMeasured = async () => { setMeasuredBusy(true); setMeasuredError(''); setMeasuredResult(null); try { const response = await requestJson<AnyRecord>('/optimisation/measured', { base: API, method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ source_ids: measuredSources.map((row: AnyRecord) => row.source_id), load_ids: measuredLoads.map((row: AnyRecord) => row.load_id) }) }); setMeasuredResult(response.data); } catch (e) { setMeasuredError(e instanceof Error ? e.message : 'Measured optimisation unavailable'); } finally { setMeasuredBusy(false); } };
  return <><PageIntro kicker="PHASE 8" title="Joint thermal optimisation" subtitle="Constraint-checked allocation is available only with verified measured source and load inputs." right={<Status kind="unavailable">MEASURED INPUTS REQUIRED</Status>}/><ErrorNotice message={errors}/>
    <Panel title="Real-measured optimisation" subtitle="Uses validated ThermoSync records and verified engineering constraints; no synthetic fallback"><div className="dataset-stat"><span>{measured?.status ?? 'MEASURED INPUT STATUS UNAVAILABLE'}</span><Status kind={measuredCanRun ? 'good' : 'unavailable'}>{measuredCanRun ? 'READY FOR VALIDATION' : 'SOLVE BLOCKED'}</Status></div><p className="table-note">Outputs are calculated estimates based on measured inputs. They are not observed savings.</p>{measured?.data?.missing_requirements?.map((item: string) => <div className="dataset-stat" key={item}><span>Required</span><small>{item}</small></div>)}<button className="primary-button" disabled={!measuredCanRun || measuredBusy} onClick={() => void runMeasured()}>{measuredBusy ? 'Validating and solving…' : 'Run measured optimisation'}<Zap size={15}/></button><ErrorNotice message={measuredError}/>{measuredResult && <div className="whatif-result"><b>{measuredResult.solver_status ?? measuredResult.status} · {measuredResult.result_classification ?? 'CALCULATED_ESTIMATE_BASED_ON_MEASURED_INPUTS'}</b><span>Solver invoked: {measuredResult.solver_invoked ? 'yes' : 'no'}</span><span>Constraint validation: {(measuredResult.measured_validation?.valid ?? measuredResult.constraint_validation?.valid) ? 'passed' : 'blocked'}</span><span>{measuredResult.interpretation ?? measuredResult.missing_requirements?.join('; ')}</span>{measuredResult.measured_validation?.load_energy_balance && Object.entries(measuredResult.measured_validation.load_energy_balance).map(([id, row]: [string, any]) => <span key={id}>{id} energy residual: {number(row.residual_kwh, 5)} kWh</span>)}</div>}</Panel>
    <div className="disclaimer-strip"><AlertTriangle size={16}/><span>Scenario allocations and savings are not shown in this operational view. No verified plant demand and heat-source/load inputs are currently available.</span><Status kind="unavailable">NO VERIFIED INDUSTRIAL INPUTS</Status></div>
    <Panel title="Required measured inputs" subtitle="The optimisation solve is blocked until audited source and load records satisfy engineering constraints"><Empty title="Measured optimisation unavailable" body={(measured?.data?.missing_requirements ?? ['Verified source capacity and availability', 'Verified load demand and temperature requirements', 'Aligned timestamps and operating schedules', 'Validated units and engineering constraints']).join(' · ')} kind="neutral"/></Panel>
  </>;
}

function DataQuality({ report, catalog, capabilities, error }: { report?: Envelope; catalog?: AnyRecord; capabilities?: AnyRecord; error?: string }) {
  const datasets = report?.data?.datasets ?? []; const capabilityRows = report?.data?.capabilities ?? capabilities?.data?.features ?? capabilities?.data?.capabilities ?? [];
  const realReady = capabilityRows.filter((item: AnyRecord) => item.status === 'REAL_DATA_READY').length; const catalogRows = catalog?.data?.datasets ?? [];
  const stagedRegistrations = catalog?.data?.staged_registrations ?? [];
  const [datasetId, setDatasetId] = useState(''); const [field, setField] = useState(''); const [series, setSeries] = useState<AnyRecord | null>(null); const [seriesError, setSeriesError] = useState('');
  const selected = catalogRows.find((x: AnyRecord) => x.dataset_id === datasetId) ?? catalogRows[0]; const fields = selected?.verified_fields ?? [];
  useEffect(() => { if (selected?.dataset_id && selected.dataset_id !== datasetId) { setDatasetId(selected.dataset_id); setField(selected.verified_fields?.[0]?.canonical_field ?? ''); } }, [selected?.dataset_id]);
  useEffect(() => { if (!selected?.dataset_id || !field) { setSeries(null); return; } let active = true; setSeries(null); setSeriesError(''); get(`/data-integration/datasets/${selected.dataset_id}/series/${field}/tail?limit=40`).then((x: AnyRecord) => active && setSeries(x.data)).catch(e => active && setSeriesError(e.message)); return () => { active = false; }; }, [selected?.dataset_id, field]);
  return <><PageIntro kicker="DATA GOVERNANCE" title="Data quality & provenance" subtitle="Source class, audit status, missingness, mappings, and freshness limits."/><ErrorNotice message={error}/><div className="data-summary"><div><b>{report?.data?.phase7_forecasting_status ?? '—'}</b><span>Forecast target status</span></div><div><b>{report?.data?.phase6_real_data_status ?? '—'}</b><span>Measured recovery status</span></div><div><b>{report?.data?.source_classes?.length ?? 0}</b><span>Tracked provenance classes</span></div></div>
  <Panel title="Inspect a verified variable" subtitle="Variables are limited to fields registered with the audited series API"><div className="suggestion-row"><select className="select-control" value={selected?.dataset_id ?? ''} onChange={e => { const next = catalogRows.find((x: AnyRecord) => x.dataset_id === e.target.value); setDatasetId(e.target.value); setField(next?.verified_fields?.[0]?.canonical_field ?? ''); }}><option value="">Choose dataset</option>{catalogRows.map((x: AnyRecord) => <option key={x.dataset_id} value={x.dataset_id}>{x.dataset_id}</option>)}</select><select className="select-control" value={field} onChange={e => setField(e.target.value)}><option value="">Choose verified variable</option>{fields.map((x: AnyRecord) => <option key={x.canonical_field} value={x.canonical_field}>{x.canonical_field} · {x.source_unit}</option>)}</select></div><ErrorNotice message={seriesError}/>{series && <><div className="dataset-stat"><span>{series.meaning} · {series.source_path} · {series.sampling_interval_seconds} s · timezone {series.timezone ?? 'unassigned'}</span><Status kind={series.provenance_label === 'REAL_MEASURED' ? 'good' : 'neutral'}>{series.provenance_label}</Status></div><Suspense fallback={<div className="chart-wrap"/>}><HistoryChart data={(series.records ?? []).map((r: AnyRecord) => ({timestamp:r.timestamp,value:r.value}))} unit={series.source_unit}/></Suspense><div className="table-scroll"><table><thead><tr><th>Timestamp</th><th>Value ({series.source_unit})</th><th>Missing</th></tr></thead><tbody>{(series.records ?? []).slice(-12).map((r: AnyRecord,i:number) => <tr key={i}><td>{r.timestamp}</td><td>{number(r.value,4)}</td><td>{String(r.missing)}</td></tr>)}</tbody></table></div></>}</Panel>
  <div className="dataset-grid">{datasets.map((dataset: AnyRecord) => <article className="dataset-card" key={dataset.dataset_id}><div className="dataset-top"><span className="dataset-icon"><Database size={17}/></span><Status kind={dataset.origin === 'REAL_MEASURED' ? 'good' : dataset.origin === 'SIMULATED_BENCHMARK' ? 'synthetic' : 'neutral'}>{dataset.origin}</Status></div><h3>{dataset.dataset_id.replaceAll('_', ' ')}</h3><p>{dataset.freshness}</p><div className="dataset-stat"><span>Missing cells in audited file</span><b>{Object.values(dataset.missing_cells_by_file ?? {}).reduce((sum: number, value: any) => sum + Number(value), 0)}</b></div><div className="dataset-stat"><span>Mapping status</span><b className="mapping-status">{label(dataset.mappings ?? 'unknown')}</b></div><div className="dataset-files">{(dataset.source_files ?? []).map((file: AnyRecord) => <div key={file.name}><code>{file.name}</code><small>SHA-256 · {String(file.sha256 ?? '').slice(0, 14)}…</small></div>)}</div></article>)}</div>
  {stagedRegistrations.length > 0 && <Panel title="Staged dataset audits" subtitle="New registrations are visible for review but do not affect production capabilities"><div className="table-scroll"><table><thead><tr><th>Dataset</th><th>Audit state</th><th>Provenance class</th><th>Field mapping</th><th>Capability eligible</th></tr></thead><tbody>{stagedRegistrations.map((item: AnyRecord) => <tr key={item.dataset_id}><td>{item.dataset_id}</td><td>{item.status}</td><td>{item.origin}</td><td>{item.mapping_status}</td><td>{item.capability_eligible ? 'Yes' : 'No · review and promote first'}</td></tr>)}</tbody></table></div></Panel>}
  <Panel title="Interpretation" subtitle="Data freshness and measured-data boundaries"><div className="quality-notes"><p><CheckCircle2 size={15}/> {datasets.length} audited local dataset groups are reported with source hashes and provenance.</p><p><AlertTriangle size={15}/> {realReady} of {capabilityRows.length} capabilities are marked fully real-data ready; unresolved measurements remain gated.</p><p><Clock3 size={15}/> Source histories are static; no live telemetry or freshness service is configured.</p><p><Database size={15}/> Capability states are derived from audited source availability and mapping evidence; numeric shape alone does not verify a field.</p><p><Database size={15}/> Provenance classes are not presented as plant savings.</p></div>{capabilityRows.slice(0,12).map((x: AnyRecord) => <div className="dataset-stat" key={x.feature_id ?? x.capability ?? x.name}><span>{x.feature_id ?? x.capability ?? x.name}: {x.status}</span><small>{x.missing_requirements?.length ? `Missing evidence: ${x.missing_requirements.join('; ')}. ` : ''}{x.operational_status ?? x.reason ?? x.limitation}</small></div>)}</Panel></>;
}
function Performance({ benchmarks, runtime, error }: { benchmarks?: AnyRecord; runtime?: AnyRecord; error?: string }) {
  const historical = benchmarks?.data;
  const apiRows = historical?.api_latency ?? [];
  const modelRows = historical?.model_inference ?? [];
  const dashboard = historical?.dashboard_loading;
  const modelCache = runtime?.data?.model_cache;
  const seriesCache = runtime?.data?.series_parse_cache;
  const runtimeTime = runtime?.data?.collected_at_utc ?? 'collection time unavailable';
  const runtimeEnvironment = runtime?.data?.environment?.label ?? 'environment unavailable';
  const runtimeEnvironmentDetail = `${runtimeEnvironment} · Python ${runtime?.data?.environment?.python_version ?? 'version unavailable'}`;
  const apiLive = runtime?.data?.api_latency;
  const memoryLive = runtime?.data?.process_memory;
  return <><PageIntro kicker="PHASE 16 · MEASURED EFFICIENCY" title="Performance monitoring" subtitle="Historical local benchmarks are separated from measurements available in this API worker." right={<Status kind="neutral">HISTORICAL + LIVE COUNTERS</Status>}/><ErrorNotice message={error}/>
    <div className="disclaimer-strip"><Clock3 size={16}/><span>Historical comparisons come from the Phase 16 benchmark report. Live cards use only runtime endpoint measurements; unsupported metrics are unavailable.</span><Status kind="neutral">HISTORICAL + LIVE</Status></div>
    <div className="metric-grid">
      <Metric label="Live API latency" value={apiLive?.status === 'AVAILABLE' ? apiLive.value : 'UNAVAILABLE'} unit={apiLive?.unit ?? 'ms'} note={`${apiLive?.reason ?? 'Request-duration instrumentation status'} · ${runtimeTime} · ${runtimeEnvironmentDetail} · sample count ${apiLive?.sample_count ?? 0}`} icon={Activity}/>
      <Metric label="Live process memory" value={memoryLive?.status === 'AVAILABLE' ? memoryLive.value : 'UNAVAILABLE'} unit={memoryLive?.unit ?? 'MB'} note={`${memoryLive?.reason ?? 'Process-memory instrumentation status'} · ${runtimeTime} · ${runtimeEnvironmentDetail} · sample count ${memoryLive?.sample_count ?? 0}`} icon={Gauge} tone="gold"/>
      <Metric label="Live model cache bundles" value={modelCache?.status === 'AVAILABLE' ? modelCache.cached_model_bundle_count : 'UNAVAILABLE'} unit="bundles" note={`${modelCache?.counter_event_count ?? 0} cache events · ${runtimeTime} · ${runtimeEnvironmentDetail} · sample count ${modelCache?.sample_count ?? 'unavailable'}`} icon={Zap} tone="green"/>
      <Metric label="Live parsed series cache" value={seriesCache?.status === 'AVAILABLE' ? seriesCache.cached_series_count : 'UNAVAILABLE'} unit="series" note={`${seriesCache?.counter_event_count ?? 0} cache events · ${runtimeTime} · ${runtimeEnvironmentDetail} · sample count ${seriesCache?.sample_count ?? 'unavailable'}`} icon={Database} tone="blue"/>
    </div>
    <div className="content-grid tables-grid">
      <Panel title="API performance · historical benchmark" subtitle="Before and after Phase 16 · warm median, milliseconds">
        {apiRows.length ? <Suspense fallback={<div className="chart-wrap"/>}><PerformanceComparisonChart data={apiRows} unit="ms"/></Suspense> : <Empty title="Historical benchmark unavailable" body="The Phase 16 benchmark report could not be loaded."/>}
        <p className="table-note">Captured {historical?.captured_at ?? 'timestamp unavailable'} · {historical?.environment?.backend ?? 'environment unavailable'} · sample counts are listed per row.</p><div className="table-scroll"><table><thead><tr><th>Measurement</th><th>Before</th><th>After</th><th>Improvement</th><th>Samples</th></tr></thead><tbody>{apiRows.map((row: AnyRecord) => <tr key={row.id}><td>{row.label}</td><td>{number(row.before, 2)} ms</td><td>{number(row.after, 2)} ms</td><td>{number(row.before / row.after, 1)}×</td><td>{row.sample_count ?? 'UNAVAILABLE'}</td></tr>)}</tbody></table></div>
        <p className="table-note">Current live API latency: <Status kind="unavailable">LIVE MEASUREMENT UNAVAILABLE</Status>. Request-duration metrics are not retained by this API.</p>
      </Panel>
      <Panel title="Model inference · historical benchmark" subtitle="Warm API medians; model and source-specific results">
        {modelRows.length ? <Suspense fallback={<div className="chart-wrap"/>}><PerformanceComparisonChart data={modelRows.map((row: AnyRecord) => ({ ...row, label: row.label.replace(' source model', '') }))} unit="ms"/></Suspense> : <Empty title="Historical benchmark unavailable" body="The Phase 16 model timing report could not be loaded."/>}
        <p className="table-note">Captured {historical?.captured_at ?? 'timestamp unavailable'} · {historical?.environment?.backend ?? 'environment unavailable'} · sample counts are listed per row.</p><div className="table-scroll"><table><thead><tr><th>Measurement</th><th>Before</th><th>After</th><th>Improvement</th><th>Samples</th></tr></thead><tbody>{modelRows.map((row: AnyRecord) => <tr key={row.id}><td>{row.label}</td><td>{number(row.before, 2)} ms</td><td>{number(row.after, 2)} ms</td><td>{number(row.before / row.after, 1)}×</td><td>{row.sample_count ?? 'UNAVAILABLE'}</td></tr>)}</tbody></table></div>
        <div className="quality-notes"><p><Clock3 size={15}/> Cold inference: {historical?.cold_inference?.range_seconds ? `${historical.cold_inference.range_seconds.minimum.toFixed(1)}–${historical.cold_inference.range_seconds.maximum.toFixed(1)} seconds` : 'unavailable'}; captured {historical?.captured_at ?? 'timestamp unavailable'} · {historical?.environment?.backend ?? 'environment unavailable'} · sample count {historical?.cold_inference?.sample_count_status === 'NOT_RECORDED_IN_PHASE16_REPORT' ? 'UNAVAILABLE (not recorded)' : historical?.cold_inference?.sample_count ?? 'UNAVAILABLE'}. No comparable cold-only baseline was established.</p><p><CheckCircle2 size={15}/> Repeated predictions remained identical after model caching.</p><p><AlertTriangle size={15}/> Cache occupancy does not confirm model health or identify which model is loaded.</p></div>
      </Panel>
    </div>
    <div className="content-grid tables-grid">
      <Panel title="Dashboard loading · historical local benchmark" subtitle="Chrome measurements in the local Vite development setup; not production load testing">
        {dashboard && <><p className="table-note">Captured {historical?.captured_at ?? 'timestamp unavailable'} · {dashboard.environment} · sample count {dashboard.sample_count_status === 'NOT_RECORDED_IN_PHASE16_REPORT' ? 'UNAVAILABLE (not recorded)' : dashboard.sample_count ?? 'UNAVAILABLE'}.</p><Suspense fallback={<div className="chart-wrap"/>}><PerformanceComparisonChart unit="requests" data={[{ label: 'Initial API requests', before: dashboard.initial_api_requests.before, after: dashboard.initial_api_requests.after }]}/></Suspense><Suspense fallback={<div className="chart-wrap"/>}><PerformanceComparisonChart unit="seconds" data={[{ label: 'Chrome load to networkidle', before: dashboard.load_to_networkidle_seconds.before, after: dashboard.load_to_networkidle_seconds.after }]}/></Suspense></>}
      </Panel>
      <Panel title="Live runtime metrics" subtitle={runtime?.data?.scope ?? 'Current API worker; runtime values are not historical'}>
        <div className="quality-notes"><p><Database size={15}/> Model cache: {modelCache?.status === 'AVAILABLE' ? `${modelCache.cached_model_bundle_count} cached bundles of ${modelCache.capacity} capacity` : 'Live measurement unavailable'} ({modelCache?.hits ?? '—'} hits, {modelCache?.misses ?? '—'} misses).</p><p><Database size={15}/> Series parse cache: {seriesCache?.status === 'AVAILABLE' ? `${seriesCache.cached_series_count} cached series of ${seriesCache.capacity} capacity` : 'Live measurement unavailable'} ({seriesCache?.hits ?? '—'} hits, {seriesCache?.misses ?? '—'} misses).</p><p><Activity size={15}/> Live API latency: <Status kind="unavailable">{runtime?.data?.api_latency?.status === 'UNAVAILABLE' ? 'UNAVAILABLE' : 'NOT REPORTED'}</Status></p><p><Gauge size={15}/> Live process memory: <Status kind="unavailable">{runtime?.data?.process_memory?.status === 'UNAVAILABLE' ? 'UNAVAILABLE' : 'NOT REPORTED'}</Status></p></div>
        <div className="disclaimer-strip warning-strip"><AlertTriangle size={15}/><span>Historical cache-capacity run: maximum {historical?.memory_and_cache?.model_cache_capacity ?? 'UNAVAILABLE'} model bundles; worker working set rose {historical?.memory_and_cache?.additional_worker_working_set_mb_after_two_models_and_series_caches ?? 'UNAVAILABLE'} MB · captured {historical?.memory_and_cache?.captured_at ?? 'timestamp unavailable'} · {historical?.memory_and_cache?.environment ?? 'environment unavailable'} · sample count {historical?.memory_and_cache?.sample_count ?? 'UNAVAILABLE'}. This is not the current worker’s memory.</span></div>
      </Panel>
    </div>
    <Panel title="Performance summary" subtitle="Measured Phase 16 outcomes and boundaries"><div className="quality-notes"><p><CheckCircle2 size={15}/> API series retrieval and warm inference improved in the recorded local benchmark.</p><p><CheckCircle2 size={15}/> Dashboard initial request count and load-to-networkidle time decreased in the measured Vite development run.</p><p><CheckCircle2 size={15}/> Phase 16 recorded CSS at {historical?.unchanged_assets?.production_css_kb?.toFixed(2) ?? 'UNAVAILABLE'} kB and the lazy chart chunk at {historical?.unchanged_assets?.lazy_chart_chunk_kb?.toFixed(2) ?? 'UNAVAILABLE'} kB. Current live build asset sizes are reported separately in the Phase 16.1 report.</p><p><AlertTriangle size={15}/> No controlled production throughput, stable P95, or live process-memory monitoring is available.</p></div></Panel>
  </>;
}

function Copilot({ question, setQuestion, ask, busy, result }: { question: string; setQuestion: (s: string) => void; ask: (e: FormEvent) => void; busy: boolean; result: AnyRecord | null }) {
  const safeResult = result && isEvidenceSupportedCopilotResult(result) ? result : null;
  return <><PageIntro kicker="READ-ONLY ASSISTANT" title="ThermoGuard Copilot" subtitle="Answers are retrieved from audited local reports and documentation. Numerical results require verified evidence." right={<Status kind="good">NO CONTROL COMMANDS</Status>}/>
    <div className="copilot-layout"><Panel title="Ask about your reports" subtitle="Grounded retrieval · no external LLM"><div className="suggestion-row"><button onClick={() => setQuestion('Explain the latest sensor fault candidates')}>Explain fault candidates</button><button onClick={() => setQuestion('Compare optimization scenarios')}>Compare scenarios</button><button onClick={() => setQuestion('Why is demand forecasting unavailable?')}>Forecast data gap</button></div><form onSubmit={ask}><label className="field-label" htmlFor="copilot-question">Question</label><textarea id="copilot-question" value={question} onChange={e => setQuestion(e.target.value)} maxLength={1200} required placeholder="Ask about anomalies, heat matching, scenarios, or data quality"/><button className="primary-button" disabled={busy || !question.trim()}>{busy ? 'Checking reports…' : 'Ask Copilot'}<Send size={15}/></button></form></Panel>
      <Panel title="Response" subtitle="With source references and limitations">{busy ? <div className="loading-card">Searching local reports…</div> : safeResult ? safeResult.error ? <ErrorNotice message={safeResult.error}/> : <div className="copilot-response"><div className="response-mark"><Bot size={18}/></div><p>{safeResult.answer}</p><Status kind={safeResult.mode === 'INSUFFICIENT_VERIFIED_DATA' ? 'unavailable' : 'neutral'}>{safeResult.mode ?? safeResult.provenance_label ?? 'AUDIT RETRIEVAL'}</Status>{safeResult.sources?.length > 0 && <div className="response-sources"><b>Sources</b>{safeResult.sources.map((source: string) => <code key={source}>{source}</code>)}</div>}{safeResult.evidence?.length > 0 && <div className="response-sources"><b>Evidence details</b>{safeResult.evidence.map((item: AnyRecord, i: number) => <code key={`${item.source ?? item.model_id ?? item.dataset_id ?? 'evidence'}-${i}`}>{[item.dataset_id, item.field ?? item.target ?? item.model_id, `unit: ${item.unit ?? 'not applicable'}`, `time range: ${Array.isArray(item.time_range) ? item.time_range.join(' to ') : item.time_range ?? 'unavailable'}`, `provenance: ${item.provenance ?? item.origin ?? 'unavailable'}`, `source: ${item.source ?? item.evaluation_report ?? 'see source list'}`, item.source_sha256 ? `SHA-256: ${item.source_sha256}` : '', item.metrics ? `metrics: ${JSON.stringify(item.metrics)}` : ''].filter(Boolean).join(' · ')}</code>)}</div>}{safeResult.missing_fields?.length > 0 && <div className="response-limit"><AlertTriangle size={14}/><span>Missing fields: {safeResult.missing_fields.join('; ')}</span></div>}{safeResult.ingestion_action && <div className="response-limit"><Database size={14}/><span>Ingestion action: {safeResult.ingestion_action}</span></div>}{safeResult.limitations?.map((item: string, i: number) => <div className="response-limit" key={i}><AlertTriangle size={14}/>{item}</div>)}</div> : <Empty title="Ready to help" body="Ask a question to retrieve relevant facts from ThermoGuard reports. Synthetic or benchmark results are not shown here." kind="neutral"/>}</Panel></div>
    <div className="copilot-safety"><Shield size={16}/><span>Copilot is read-only. It cannot connect to equipment or issue control commands. Answers are limited to available audited evidence; unavailable measurements are reported as missing.</span></div>
  </>;
}

function Twin({ measured, error }: { measured?: AnyRecord; error?: string }) {
  const isScopedHistoricalSource = isHistoricalDatasetTelemetry(measured);
  const telemetry = isScopedHistoricalSource ? measured?.data?.telemetry ?? [] : [];
  const equipment = isScopedHistoricalSource ? measured?.data?.equipment ?? [] : [];
  return <><PageIntro kicker="PHASE 2 DIGITAL TWIN" title="Historical measured source records" subtitle="Read-only public dataset records. No simulator values are shown, and these records are not connected-plant telemetry."/><ErrorNotice message={error}/>
      <div className="disclaimer-strip"><Activity size={16}/><span>No verified live plant telemetry connection. Values below are historical records from dataset-scoped equipment roles, not customer-plant assets. Dataset {measured?.data?.source_dataset ?? 'unavailable'} · registry v{measured?.data?.registry_version ?? '—'}.</span><Status kind="unavailable">{measured?.status ?? 'UNAVAILABLE'}</Status></div>
      <Panel title="Historical dataset equipment and tag records" subtitle="Original source timestamps, source units and quality flags are retained"><div className="table-scroll"><table><thead><tr><th>Equipment / tag</th><th>Measurement</th><th>Value</th><th>Timestamp</th><th>Freshness</th><th>Quality</th></tr></thead><tbody>{telemetry.map((item: AnyRecord) => <tr key={`${item.equipment_id}/${item.tag}`}><td>{equipment.find((row: AnyRecord) => row.equipment_id === item.equipment_id)?.name ?? item.equipment_id}<small>{item.tag}</small></td><td>{item.meaning}<small>{item.unit} · {item.unit_status}</small></td><td>{item.value === null ? 'MISSING' : `${number(item.value, 3)} ${item.unit}`}</td><td>{item.timestamp ?? 'Unavailable'}<small>Timezone: {item.timestamp_timezone ?? 'unspecified'} · row {item.source_row_number ?? '—'}</small></td><td>{item.freshness_status}<small>{item.age_days_estimate === null ? 'Age unavailable' : `~${item.age_days_estimate} days`}</small></td><td>{item.quality_flags.join(' · ')}</td></tr>)}</tbody></table></div>{!telemetry.length && <Empty title="Measured telemetry unavailable" body={(measured?.limitations ?? ['No registry-backed measurements are available.']).join(' ')} kind="neutral"/>}</Panel>
      <Panel title="Missing sensors and source limitations" subtitle="Missing readings are never filled from simulated values"><div className="quality-notes">{(measured?.data?.missing_sensors ?? []).length ? measured?.data?.missing_sensors.map((item: AnyRecord) => <p key={`${item.equipment_id}/${item.tag}`}><AlertTriangle size={15}/>{item.equipment_id} · {item.tag}: {item.reason}</p>) : <p><AlertTriangle size={15}/>Verified telemetry is unavailable; sensor completeness cannot be established.</p>}{(measured?.limitations ?? []).map((item: string) => <p key={item}><Database size={15}/>{item}</p>)}</div></Panel>
  </>;
}
