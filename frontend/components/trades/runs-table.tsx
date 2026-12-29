'use client';

import { useBotRuns } from '@/lib/paper-bot';
import { Badge, EmptyState, SkeletonRows, TD, TH } from './desk-ui';
import { formatDateTime, formatDuration, money, percent, signedMoney, signedPercent, tone } from './format';

export function RunsTable({ currentRunId }: { currentRunId: number | null }) {
  const query = useBotRuns(true);

  if (query.isPending) return <SkeletonRows rows={3} />;
  if (!query.data?.length) return <EmptyState title="No runs yet">Each time you start the bot, a run is saved here with its result.</EmptyState>;

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[820px] text-left">
        <caption className="sr-only">All saved runs, newest first</caption>
        <thead className="border-b border-slate-200 bg-slate-50">
          <tr>
            <th className={TH} scope="col">Run</th>
            <th className={TH} scope="col">Status</th>
            <th className={TH} scope="col">Started</th>
            <th className={TH} scope="col">Duration</th>
            <th className={TH} scope="col">Markets</th>
            <th className={`${TH} text-right`} scope="col">Start</th>
            <th className={`${TH} text-right`} scope="col">Equity</th>
            <th className={`${TH} text-right`} scope="col">Return</th>
            <th className={`${TH} text-right`} scope="col">Realized</th>
            <th className={`${TH} text-right`} scope="col">Trades</th>
            <th className={`${TH} text-right`} scope="col">Win rate</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {query.data.map((run) => (
            <tr key={run.id} className={run.id === currentRunId ? 'bg-green-50/50' : 'hover:bg-slate-50'}>
              <td className={`${TD} font-semibold`}>#{run.id}{run.id === currentRunId && <span className="ml-2 text-xs font-normal text-green-700">current</span>}</td>
              <td className={TD}><Badge tone={run.status === 'running' ? 'positive' : 'neutral'}>{run.status === 'running' ? 'RUNNING' : 'STOPPED'}</Badge></td>
              <td className={`${TD} whitespace-nowrap text-xs text-slate-600`}>{formatDateTime(run.startedAt)}</td>
              <td className={`${TD} text-xs text-slate-600`}>{formatDuration(run.startedAt, run.endedAt)}</td>
              <td className={`${TD} text-xs text-slate-600`}>{[run.includeStocks && 'Stocks', run.includeCrypto && 'Crypto'].filter(Boolean).join(' + ')}</td>
              <td className={`${TD} text-right tabular-nums`}>{money(run.startingCash)}</td>
              <td className={`${TD} text-right tabular-nums`}>{money(run.equity)}</td>
              <td className={`${TD} text-right font-medium tabular-nums ${tone(run.returnPct)}`}>{signedPercent(run.returnPct, 2)}</td>
              <td className={`${TD} text-right tabular-nums ${tone(run.realizedPnl)}`}>{signedMoney(run.realizedPnl)}</td>
              <td className={`${TD} text-right tabular-nums`}>{run.trades}{run.openPositions > 0 && <span className="text-xs text-slate-500"> ({run.openPositions} open)</span>}</td>
              <td className={`${TD} text-right tabular-nums`}>{run.closed ? `${percent(run.wins / run.closed)} of ${run.closed}` : '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
