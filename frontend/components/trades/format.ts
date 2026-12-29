const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
const dateTime = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
const timeOnly = new Intl.DateTimeFormat('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' });

export const DASH = '—';

export function money(value: number | null | undefined) {
  return value == null || !Number.isFinite(value) ? DASH : usd.format(value);
}

/** Prices below $1 (some crypto) need more digits to be meaningful. */
export function price(value: number | null | undefined) {
  if (value == null || !Number.isFinite(value)) return DASH;
  return value >= 1 ? usd.format(value) : `$${value.toPrecision(3)}`;
}

export function signedMoney(value: number | null | undefined) {
  if (value == null || !Number.isFinite(value)) return DASH;
  return `${value < 0 ? '−' : '+'}${usd.format(Math.abs(value))}`;
}

export function signedPercent(value: number | null | undefined, digits = 1) {
  if (value == null || !Number.isFinite(value)) return DASH;
  return `${value < 0 ? '−' : '+'}${Math.abs(value * 100).toFixed(digits)}%`;
}

export function percent(value: number | null | undefined, digits = 0) {
  return value == null || !Number.isFinite(value) ? DASH : `${(value * 100).toFixed(digits)}%`;
}

export function units(value: number) {
  return value.toLocaleString('en-US', { maximumFractionDigits: 6 });
}

export function tone(value: number | null | undefined) {
  if (value == null || value === 0) return 'text-slate-700';
  return value > 0 ? 'text-green-700' : 'text-rose-700';
}

export function formatDateTime(iso: string | null | undefined) {
  return iso ? dateTime.format(new Date(iso)) : DASH;
}

export function formatTime(iso: string | null | undefined) {
  return iso ? timeOnly.format(new Date(iso)) : DASH;
}

export function formatDuration(fromIso: string | null | undefined, toIso?: string | null) {
  if (!fromIso) return DASH;
  const seconds = Math.max(0, Math.round(((toIso ? new Date(toIso).getTime() : Date.now()) - new Date(fromIso).getTime()) / 1000));
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  return minutes > 0 ? `${minutes}m` : `${seconds}s`;
}

export function countdown(targetIso: string, now: number) {
  const seconds = Math.max(0, Math.round((new Date(targetIso).getTime() - now) / 1000));
  return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, '0')}s`;
}

export function csvCell(value: string | number | null) {
  const text = value == null ? '' : String(value);
  const safe = /^[=+\-@]/.test(text) ? `'${text}` : text;
  return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}
