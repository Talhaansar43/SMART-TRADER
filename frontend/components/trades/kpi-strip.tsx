'use client';

import type { BotStatus } from '@/lib/paper-bot';
import { Kpi } from './desk-ui';
import { money, percent, signedMoney, signedPercent, tone } from './format';

function Stat({ label, value, valueClass = 'text-slate-900' }: { label: string; value: string; valueClass?: string }) {
  return (
    <div className="min-w-0">
      <dt className="truncate text-xs text-slate-500">{label}</dt>
      <dd className={`mt-0.5 truncate text-sm font-semibold ${valueClass}`}>{value}</dd>
    </div>
  );
}

export function KpiStrip({ status }: { status: BotStatus }) {
  const { stats } = status;
  const totalPnl = status.realizedPnl + status.unrealizedPnl;
  const closed = stats.closed ?? 0;

  return (
    <section className="card overflow-hidden" aria-label="Account summary">
      <div className="grid grid-cols-1 divide-y divide-slate-200 sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-4 lg:divide-x">
        <Kpi
          label="Account equity"
          value={money(status.equity)}
          sub={
            <>
              <span className={`font-medium ${tone(status.returnPct)}`}>{signedPercent(status.returnPct, 2)}</span> since the {money(status.startingCash)} start
            </>
          }
        />
        <Kpi label="Cash available" value={money(status.cash)} sub={`${percent(status.exposurePct)} of equity invested`} />
        <Kpi
          label="Total P&L"
          value={signedMoney(totalPnl)}
          valueClass={tone(totalPnl)}
          sub={`${signedMoney(status.realizedPnl)} realized · ${signedMoney(status.unrealizedPnl)} open`}
        />
        <Kpi
          label="Max drawdown"
          value={status.maxDrawdownPct === 0 ? '0.0%' : signedPercent(status.maxDrawdownPct)}
          valueClass={status.maxDrawdownPct < -0.001 ? 'text-rose-700' : 'text-slate-900'}
          sub={`Peak equity ${money(status.peakEquity || status.startingCash)}`}
        />
      </div>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3 border-t border-slate-200 bg-slate-50 px-5 py-3 sm:grid-cols-4 xl:grid-cols-8">
        <Stat label="Open positions" value={`${status.positions.length} of ${status.maxPositions}`} />
        <Stat label="Closed trades" value={String(closed)} />
        <Stat label="Win rate" value={closed ? `${percent(stats.winRate)} (${stats.wins}W · ${stats.losses}L)` : '—'} />
        <Stat label="Profit factor" value={stats.profitFactor != null ? stats.profitFactor.toFixed(2) : '—'} />
        <Stat label="Average win" value={signedMoney(stats.avgWin)} valueClass={tone(stats.avgWin)} />
        <Stat label="Average loss" value={signedMoney(stats.avgLoss)} valueClass={tone(stats.avgLoss)} />
        <Stat label="Best trade" value={stats.best ? `${stats.best.symbol} ${signedMoney(stats.best.pnl)}` : '—'} valueClass={tone(stats.best?.pnl)} />
        <Stat label="Worst trade" value={stats.worst ? `${stats.worst.symbol} ${signedMoney(stats.worst.pnl)}` : '—'} valueClass={tone(stats.worst?.pnl)} />
      </dl>
    </section>
  );
}
