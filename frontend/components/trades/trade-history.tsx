'use client';

import { Fragment, useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Download, Search } from 'lucide-react';
import { fetchAllTrades, TRADES_PAGE_SIZE, useBotTrades, type TradeFilters } from '@/lib/paper-bot';
import { Badge, EmptyState, Segmented, SkeletonRows, TD, TH } from './desk-ui';
import { csvCell, formatDateTime, price, signedMoney, tone, units, money } from './format';

const DEFAULT_FILTERS: TradeFilters = { q: '', side: '', assetType: '', currentRunOnly: false };

export function TradeHistory({ currentRunId }: { currentRunId: number | null }) {
  const [filters, setFilters] = useState<TradeFilters>(DEFAULT_FILTERS);
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(0);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState('');
  const query = useBotTrades(filters, page, currentRunId);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setFilters((previous) => (previous.q === search ? previous : { ...previous, q: search }));
      setPage(0);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [search]);

  const update = (patch: Partial<TradeFilters>) => {
    setFilters((previous) => ({ ...previous, ...patch }));
    setPage(0);
    setExpanded(null);
  };

  const total = query.data?.total ?? 0;
  const items = query.data?.items ?? [];
  const pages = Math.max(1, Math.ceil(total / TRADES_PAGE_SIZE));
  const first = total === 0 ? 0 : page * TRADES_PAGE_SIZE + 1;
  const last = Math.min(total, (page + 1) * TRADES_PAGE_SIZE);
  const filtered = Boolean(filters.q || filters.side || filters.assetType || filters.currentRunOnly);

  const exportCsv = async () => {
    setExporting(true);
    setExportError('');
    try {
      const trades = await fetchAllTrades(filters, currentRunId);
      const header = ['time', 'run', 'symbol', 'asset', 'side', 'quantity', 'price', 'value', 'fee', 'realized_pnl', 'reason'];
      const rows = trades.map((trade) =>
        [trade.createdAt, trade.runId, trade.symbol, trade.assetType, trade.side, trade.quantity, trade.price, trade.total, trade.fee, trade.realizedPnl, trade.reason]
          .map(csvCell)
          .join(','),
      );
      const url = URL.createObjectURL(new Blob([[header.join(','), ...rows].join('\n')], { type: 'text/csv' }));
      const link = document.createElement('a');
      link.href = url;
      link.download = `paper-trades-${new Date().toISOString().slice(0, 10)}.csv`;
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      setExportError('The export failed. Try again in a moment.');
    } finally {
      setExporting(false);
    }
  };

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 px-4 py-3">
        <label className="relative">
          <span className="sr-only">Search by symbol</span>
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" aria-hidden="true" />
          <input
            className="input-field w-44 !py-1.5 !pl-8"
            placeholder="Search symbol"
            value={search}
            maxLength={12}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <Segmented label="Side" value={filters.side} onChange={(side) => update({ side })} options={[{ value: '', label: 'All' }, { value: 'BUY', label: 'Buys' }, { value: 'SELL', label: 'Sells' }]} />
        <Segmented label="Market" value={filters.assetType} onChange={(assetType) => update({ assetType })} options={[{ value: '', label: 'All markets' }, { value: 'STOCK', label: 'Stocks' }, { value: 'CRYPTO', label: 'Crypto' }]} />
        <label className="inline-flex items-center gap-2 text-xs text-slate-700">
          <input type="checkbox" checked={filters.currentRunOnly} onChange={(event) => update({ currentRunOnly: event.target.checked })} />
          Current run only
        </label>
        {filtered && (
          <button type="button" className="text-xs font-medium text-green-700 hover:underline" onClick={() => { setSearch(''); update({ ...DEFAULT_FILTERS }); }}>
            Clear filters
          </button>
        )}
        <button type="button" className="btn-secondary ml-auto gap-2 !py-1.5 text-xs" onClick={() => void exportCsv()} disabled={exporting || total === 0}>
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
          {exporting ? 'Exporting…' : 'Export CSV'}
        </button>
      </div>
      {exportError && <p role="alert" className="px-4 pt-2 text-xs text-rose-700">{exportError}</p>}

      {query.isPending ? (
        <SkeletonRows rows={5} />
      ) : query.isError ? (
        <EmptyState title="Could not load the trade history">The saved history is safe on disk. It will load again once the backend responds.</EmptyState>
      ) : items.length === 0 ? (
        <EmptyState title={filtered ? 'No trades match these filters' : 'No trades yet'}>
          {filtered ? 'Try a different symbol or clear the filters.' : 'Every buy and sell, with the reason behind it, is saved here permanently.'}
        </EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[860px] text-left">
            <caption className="sr-only">Saved paper trades, newest first</caption>
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <th className={TH} scope="col">Time</th>
                <th className={TH} scope="col">Run</th>
                <th className={TH} scope="col">Symbol</th>
                <th className={TH} scope="col">Side</th>
                <th className={`${TH} text-right`} scope="col">Quantity</th>
                <th className={`${TH} text-right`} scope="col">Price</th>
                <th className={`${TH} text-right`} scope="col">Value</th>
                <th className={`${TH} text-right`} scope="col">Realized P&amp;L</th>
                <th className={TH} scope="col"><span className="sr-only">Reason</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((trade) => {
                const open = expanded === trade.id;
                return (
                  <Fragment key={trade.id}>
                    <tr className="hover:bg-slate-50">
                      <td className={`${TD} whitespace-nowrap text-xs text-slate-600`}>{formatDateTime(trade.createdAt)}</td>
                      <td className={`${TD} text-xs text-slate-500`}>#{trade.runId}</td>
                      <td className={`${TD} font-semibold`}>
                        {trade.symbol} {trade.assetType === 'CRYPTO' && <Badge tone="info">CRYPTO</Badge>}
                      </td>
                      <td className={TD}><Badge tone={trade.side === 'BUY' ? 'positive' : 'negative'}>{trade.side}</Badge></td>
                      <td className={`${TD} text-right tabular-nums`}>{units(trade.quantity)}</td>
                      <td className={`${TD} text-right tabular-nums`}>{price(trade.price)}</td>
                      <td className={`${TD} text-right tabular-nums`}>{money(trade.total)}</td>
                      <td className={`${TD} text-right font-medium tabular-nums ${trade.realizedPnl == null ? 'text-slate-400' : tone(trade.realizedPnl)}`}>
                        {trade.realizedPnl == null ? '—' : signedMoney(trade.realizedPnl)}
                      </td>
                      <td className={`${TD} text-right`}>
                        <button type="button" className="text-xs font-medium text-green-700 hover:underline" aria-expanded={open} onClick={() => setExpanded(open ? null : trade.id)}>
                          {open ? 'Hide reason' : 'Why?'}
                        </button>
                      </td>
                    </tr>
                    {open && (
                      <tr className="bg-slate-50">
                        <td colSpan={9} className="px-4 py-3 text-xs leading-relaxed text-slate-700">{trade.reason}</td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {total > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-4 py-2.5 text-xs text-slate-600">
          <span>Showing {first}–{last} of {total} trade{total === 1 ? '' : 's'}</span>
          <div className="flex items-center gap-2">
            <button type="button" className="btn-secondary !px-2 !py-1" onClick={() => setPage((value) => Math.max(0, value - 1))} disabled={page === 0} aria-label="Previous page">
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
            <span>Page {page + 1} of {pages}</span>
            <button type="button" className="btn-secondary !px-2 !py-1" onClick={() => setPage((value) => Math.min(pages - 1, value + 1))} disabled={page >= pages - 1} aria-label="Next page">
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
