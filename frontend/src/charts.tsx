import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

type Row = Record<string, any>;
function display(value: unknown) {
  return typeof value === 'number' && Number.isFinite(value)
    ? new Intl.NumberFormat('en', { maximumFractionDigits: 1 }).format(value)
    : String(value ?? '—');
}

export function EnergyChart({ data }: { data: Row[] }) {
  return data.length ? <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><BarChart data={data} margin={{ top: 8, right: 8, left: -15, bottom: 32 }}><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#edf0f1"/><XAxis dataKey="name" tick={{ fontSize: 9, fill: '#7e898d' }} interval={0} angle={-15} textAnchor="end"/><YAxis tick={{ fontSize: 9, fill: '#7e898d' }}/><Tooltip formatter={(value: unknown) => [`${display(value)} kWh`]}/><Legend wrapperStyle={{ display: 'none' }}/><Bar dataKey="external" name="External supply" fill="#1f6d6a" radius={[4, 4, 0, 0]}/><Bar dataKey="recovered" name="Waste heat" fill="#e6a440" radius={[4, 4, 0, 0]}/></BarChart></ResponsiveContainer></div> : <div className="empty-state">Scenario chart unavailable: optimization report data could not be loaded.</div>;
}

export function TrendChart({ data }: { data: Row[] }) {
  return <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><BarChart data={data}><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#edf0f1"/><XAxis dataKey="day" tick={{ fontSize: 9 }}/><YAxis tick={{ fontSize: 9 }}/><Tooltip/><Bar dataKey="anomalies" fill="#d89a39" radius={[3, 3, 0, 0]}/><Bar dataKey="faults" fill="#477a88" radius={[3, 3, 0, 0]}/></BarChart></ResponsiveContainer></div>;
}

export function HistoryChart({ data, unit }: { data: Row[]; unit?: string }) {
  return data.length ? <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><LineChart data={data}><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#edf0f1"/><XAxis dataKey="timestamp" tick={{ fontSize: 9, fill: '#7e898d' }} minTickGap={32}/><YAxis tick={{ fontSize: 9, fill: '#7e898d' }}/><Tooltip formatter={(value: unknown) => [`${display(value)} ${unit ?? ''}`]}/><Line type="monotone" dataKey="value" name="Observed" stroke="#1f6d6a" dot={false} isAnimationActive={false}/></LineChart></ResponsiveContainer></div> : <div className="empty-state">No verified historical observations are available.</div>;
}

export function PredictionChart({ data, unit }: { data: Row[]; unit?: string }) {
  return data.length ? <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><LineChart data={data}><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#edf0f1"/><XAxis dataKey="prediction_timestamp" tick={{ fontSize: 9, fill: '#7e898d' }} minTickGap={32}/><YAxis tick={{ fontSize: 9, fill: '#7e898d' }}/><Tooltip formatter={(value: unknown) => [`${display(value)} ${unit ?? ''}`]}/><Legend/><Line type="monotone" dataKey="actual" name="Actual" stroke="#1f6d6a" dot={false} isAnimationActive={false}/><Line type="monotone" dataKey="prediction" name="Model prediction" stroke="#e6a440" dot={false} isAnimationActive={false}/></LineChart></ResponsiveContainer></div> : <div className="empty-state">No historical evaluation rows are available.</div>;
}

export function PerformanceComparisonChart({ data, unit }: { data: Row[]; unit: string }) {
  return <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><BarChart data={data} layout="vertical" margin={{ top: 6, right: 12, left: 8, bottom: 4 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#edf0f1"/><XAxis type="number" tick={{ fontSize: 9, fill: '#7e898d' }} unit={` ${unit}`}/><YAxis type="category" dataKey="label" width={158} tick={{ fontSize: 9, fill: '#7e898d' }}/><Tooltip formatter={(value: unknown) => [`${display(value)} ${unit}`]}/><Legend/><Bar dataKey="before" name="Before Phase 16" fill="#477a88" radius={[0, 3, 3, 0]}/><Bar dataKey="after" name="After Phase 16" fill="#1f6d6a" radius={[0, 3, 3, 0]}/></BarChart></ResponsiveContainer></div>;
}
