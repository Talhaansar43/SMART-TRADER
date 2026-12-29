'use client';

import type { BotStatus } from '@/lib/paper-bot';

const PARAMETERS = [
  ['Risk per trade', '1.5% of equity'],
  ['Protective stop', '2 × ATR(20) below entry'],
  ['Entry breakout', '55-day high'],
  ['Trend exit', '20-day low'],
  ['Trend filter', '200-day average'],
  ['Simulated fee', '0.1% per side'],
  ['Leverage / shorting', 'None'],
];

export function StrategyPanel({ status }: { status: BotStatus }) {
  const { universe } = status;
  const parameters = [
    ...PARAMETERS,
    ['Max order size', `${(status.riskPolicy.maxOrderPct * 100).toFixed(0)}% of equity`],
    ['Largest position', `${(status.riskPolicy.maxPositionPct * 100).toFixed(0)}% of equity`],
  ];
  return (
    <div className="grid gap-6 px-5 py-5 lg:grid-cols-[1.4fr_1fr]">
      <div>
        <h3 className="text-sm font-semibold text-slate-900">{status.strategyInfo.name}</h3>
        <ol className="mt-3 space-y-2.5 text-[13px] leading-relaxed text-slate-700">
          {status.strategyInfo.rules.map((rule, index) => (
            <li key={rule} className="flex gap-3">
              <span className="mt-0.5 flex h-5 w-5 flex-none items-center justify-center rounded-full bg-slate-100 text-[11px] font-semibold text-slate-600">{index + 1}</span>
              <span>{rule}</span>
            </li>
          ))}
        </ol>
        <p className="mt-4 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs leading-relaxed text-amber-900">
          Trend systems lose most individual trades and make money from a few large winners. Historical tests were positive but included drawdowns of 30–45%, and past results do not predict future returns.
          This is a paper account: no orders reach a broker and prices come from Yahoo Finance, which can be delayed.
        </p>
      </div>
      <div className="space-y-5">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Parameters</h3>
          <dl className="mt-2 divide-y divide-slate-100 rounded-md border border-slate-200 text-[13px]">
            {parameters.map(([label, value]) => (
              <div key={label} className="flex justify-between gap-4 px-3 py-2">
                <dt className="text-slate-500">{label}</dt>
                <dd className="font-medium text-slate-900">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Pre-trade risk gate</h3>
          <dl className="mt-2 divide-y divide-slate-100 rounded-md border border-slate-200 text-[13px]">
            {[
              ['Protected cash', `${(status.riskPolicy.cashBufferPct * 100).toFixed(0)}% of starting balance`],
              ['Max orders per UTC day', String(status.riskPolicy.maxOrdersPerDay)],
              ['Minimum order', `$${status.riskPolicy.minOrderUsd.toFixed(2)}`],
              ['Blocked symbols', status.riskPolicy.blockedSymbols.length ? status.riskPolicy.blockedSymbols.join(', ') : 'None configured'],
              ['Sell orders', 'Reduce-only; cannot short or exceed holdings'],
            ].map(([label, value]) => (
              <div key={label} className="flex justify-between gap-4 px-3 py-2">
                <dt className="flex-none text-slate-500">{label}</dt>
                <dd className="min-w-0 break-all text-right font-medium text-slate-900">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Scan coverage</h3>
          <dl className="mt-2 divide-y divide-slate-100 rounded-md border border-slate-200 text-[13px]">
            {[
              ['Universe', universe.total ? `${universe.stocks} stocks · ${universe.crypto} crypto` : '—'],
              ['Batch', `Up to ${universe.batchSize} symbols every ${status.intervalSeconds}s, plus open positions`],
              ['Last full pass', universe.lastPassSeconds != null ? `${Math.round(universe.lastPassSeconds)} seconds` : '—'],
              ['Above 200-day average', universe.total ? `${universe.uptrend} symbols` : '—'],
              ['Below 200-day average', universe.total ? `${universe.downtrend} symbols` : '—'],
              ['History stored in', status.persistence.path],
              ['Risk checks', 'PASS/BLOCK logged before every buy'],
            ].map(([label, value]) => (
              <div key={label} className="flex justify-between gap-4 px-3 py-2">
                <dt className="flex-none text-slate-500">{label}</dt>
                <dd className="min-w-0 break-all text-right font-medium text-slate-900">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </div>
  );
}
