'use client';

import { Fragment, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { BotPosition } from '@/lib/paper-bot';
import { Badge, EmptyState, TD, TH } from './desk-ui';
import { money, percent, price, signedMoney, signedPercent, tone, units } from './format';

export function PositionsTable({ positions, maxPositions, running }: { positions: BotPosition[]; maxPositions: number; running: boolean }) {
  const [expanded, setExpanded] = useState<string | null>(null);

  if (positions.length === 0) {
    return (
      <EmptyState title="No open positions">
        {running
          ? 'The bot buys only a confirmed breakout while its market filter is on. New positions appear here as soon as a scan pass finds one.'
          : 'Nothing is held. Start a new run to begin scanning.'}
      </EmptyState>
    );
  }

  const invested = positions.reduce((total, position) => total + position.marketValue, 0);
  const pnl = positions.reduce((total, position) => total + position.unrealizedPnl, 0);

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[820px] text-left">
        <caption className="sr-only">Open positions, {positions.length} of {maxPositions} slots used</caption>
        <thead className="border-b border-slate-200 bg-slate-50">
          <tr>
            <th className={TH} scope="col">Symbol</th>
            <th className={`${TH} text-right`} scope="col">Quantity</th>
            <th className={`${TH} text-right`} scope="col">Entry</th>
            <th className={`${TH} text-right`} scope="col">Last</th>
            <th className={`${TH} text-right`} scope="col">Stop (distance)</th>
            <th className={`${TH} text-right`} scope="col">Value</th>
            <th className={`${TH} text-right`} scope="col">Weight</th>
            <th className={`${TH} text-right`} scope="col">Held</th>
            <th className={`${TH} text-right`} scope="col">Unrealized P&amp;L</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {positions.map((position) => {
            const open = expanded === position.symbol;
            return (
              <Fragment key={position.symbol}>
                <tr className="hover:bg-slate-50">
                  <td className={TD}>
                    <button
                      type="button"
                      className="flex items-center gap-1.5 font-semibold text-slate-900"
                      aria-expanded={open}
                      onClick={() => setExpanded(open ? null : position.symbol)}
                    >
                      {open ? <ChevronDown className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" /> : <ChevronRight className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />}
                      {position.symbol}
                      {position.assetType === 'CRYPTO' && <Badge tone="info">CRYPTO</Badge>}
                    </button>
                  </td>
                  <td className={`${TD} text-right tabular-nums`}>{units(position.quantity)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{price(position.averageEntryPrice)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{price(position.lastPrice)}</td>
                  <td className={`${TD} text-right tabular-nums`}>
                    {price(position.stopPrice)} <span className="text-xs text-slate-500">({percent(position.stopDistancePct, 1)})</span>
                  </td>
                  <td className={`${TD} text-right tabular-nums`}>{money(position.marketValue)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{percent(position.allocationPct)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{position.daysHeld != null ? `${position.daysHeld}d` : '—'}</td>
                  <td className={`${TD} text-right font-medium tabular-nums ${tone(position.unrealizedPnl)}`}>
                    {signedMoney(position.unrealizedPnl)} <span className="text-xs font-normal">({signedPercent(position.unrealizedPct)})</span>
                  </td>
                </tr>
                {open && (
                  <tr className="bg-slate-50">
                    <td colSpan={9} className="px-4 py-3 text-xs leading-relaxed text-slate-600">
                      <span className="font-semibold text-slate-800">Why it was bought · </span>
                      {position.reason.replace(`BUY ${position.symbol}: `, '')}
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
        <tfoot className="border-t border-slate-200 bg-slate-50">
          <tr>
            <td className={`${TD} font-semibold`} colSpan={5}>
              {positions.length} of {maxPositions} positions
            </td>
            <td className={`${TD} text-right font-semibold tabular-nums`}>{money(invested)}</td>
            <td />
            <td />
            <td className={`${TD} text-right font-semibold tabular-nums ${tone(pnl)}`}>{signedMoney(pnl)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
