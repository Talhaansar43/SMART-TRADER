'use client';

import { FormEvent, useState } from 'react';
import { Play } from 'lucide-react';
import type { StartRunInput } from '@/lib/paper-bot';

export function StartRunForm({
  busy,
  error,
  note,
  onSubmit,
}: {
  busy: boolean;
  error?: string;
  note?: string;
  onSubmit: (input: StartRunInput) => void;
}) {
  const [initialCash, setInitialCash] = useState(1000);
  const [maxPositions, setMaxPositions] = useState(5);
  const [intervalSeconds, setIntervalSeconds] = useState(10);
  const [includeStocks, setIncludeStocks] = useState(true);
  const [includeCrypto, setIncludeCrypto] = useState(true);
  const [blockedSymbolsText, setBlockedSymbolsText] = useState('');

  const blockedSymbols = blockedSymbolsText.split(/[\s,]+/).map((symbol) => symbol.trim().toUpperCase()).filter((symbol, index, list) => Boolean(symbol) && list.indexOf(symbol) === index);

  const problem =
    !(includeStocks || includeCrypto)
      ? 'Select at least one market.'
      : !(initialCash >= 100 && initialCash <= 100_000_000)
        ? 'Starting cash must be between $100 and $100,000,000.'
        : !(Number.isInteger(maxPositions) && maxPositions >= 1 && maxPositions <= 50)
          ? 'Max positions must be a whole number from 1 to 50.'
          : blockedSymbols.length > 50
            ? 'Use at most 50 blocked symbols.'
            : blockedSymbols.some((symbol) => !/^[A-Z0-9][A-Z0-9.-]{0,11}$/.test(symbol))
              ? 'Blocked symbols may contain letters, numbers, dots, and hyphens.'
              : '';

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!problem) onSubmit({ initialCash, maxPositions, intervalSeconds, includeStocks, includeCrypto, blockedSymbols });
  };

  return (
    <form onSubmit={submit} className="space-y-4 px-5 py-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <label className="block text-sm">
          <span className="mb-1 block font-medium text-slate-700">Starting cash (USD)</span>
          <input className="input-field" type="number" min={100} step={100} value={initialCash} onChange={(event) => setInitialCash(Number(event.target.value))} />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block font-medium text-slate-700">Max open positions</span>
          <input className="input-field" type="number" min={1} max={50} step={1} value={maxPositions} onChange={(event) => setMaxPositions(Number(event.target.value))} />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block font-medium text-slate-700">Scan interval</span>
          <select className="input-field" value={intervalSeconds} onChange={(event) => setIntervalSeconds(Number(event.target.value))}>
            <option value={10}>Every 10 seconds</option>
            <option value={30}>Every 30 seconds</option>
            <option value={60}>Every minute</option>
            <option value={300}>Every 5 minutes</option>
          </select>
        </label>
        <fieldset className="text-sm">
          <legend className="mb-1 font-medium text-slate-700">Markets</legend>
          <div className="flex flex-col gap-1.5 pt-1">
            <label className="inline-flex items-center gap-2"><input type="checkbox" checked={includeStocks} onChange={(event) => setIncludeStocks(event.target.checked)} />S&amp;P 500 stocks</label>
            <label className="inline-flex items-center gap-2"><input type="checkbox" checked={includeCrypto} onChange={(event) => setIncludeCrypto(event.target.checked)} />Crypto (18 USD pairs)</label>
          </div>
        </fieldset>
        <label className="block text-sm sm:col-span-2 lg:col-span-1">
          <span className="mb-1 block font-medium text-slate-700">Blocked symbols (optional)</span>
          <input className="input-field" placeholder="TSLA, BTC-USD" value={blockedSymbolsText} onChange={(event) => setBlockedSymbolsText(event.target.value)} />
          <span className="mt-1 block text-xs text-slate-500">Comma or space separated. Buys only; exits remain enabled.</span>
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <button type="submit" className="btn-primary gap-2" disabled={busy || Boolean(problem)}>
          <Play className="h-4 w-4" aria-hidden="true" />
          {busy ? 'Starting…' : 'Start paper run'}
        </button>
        <p className="text-xs text-slate-500">
          Each buy passes a separate risk gate: 5% protected cash, 20% max order and position, 12 orders per UTC day. Sells only reduce held positions. Earlier runs stay saved.
        </p>
      </div>
      {note && <p className="text-xs text-amber-800">{note}</p>}
      {(problem || error) && <p role="alert" className="text-xs text-rose-700">{error || problem}</p>}
    </form>
  );
}
