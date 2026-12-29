'use client';

import { useEffect, useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { errorMessage, useBotEquity, useBotStatus, useStartBot, useStopBot } from '@/lib/paper-bot';
import { ActivityLog } from './activity-log';
import { EmptyState, Panel, SkeletonRows } from './desk-ui';
import { EquityChart } from './equity-chart';
import { KpiStrip } from './kpi-strip';
import { PositionsTable } from './positions-table';
import { RunStatusBar } from './run-status-bar';
import { RunsTable } from './runs-table';
import { StartRunForm } from './start-run-form';
import { StrategyPanel } from './strategy-panel';
import { TradeHistory } from './trade-history';

type TabKey = 'positions' | 'history' | 'activity' | 'runs' | 'strategy';

export function TradingDesk() {
  const statusQuery = useBotStatus();
  const status = statusQuery.data;
  const equityQuery = useBotEquity(status?.runId ?? null, Boolean(status?.running));
  const start = useStartBot();
  const stop = useStopBot();
  const [tab, setTab] = useState<TabKey>('positions');
  const [newRunOpen, setNewRunOpen] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  if (statusQuery.isPending) {
    return (
      <div className="space-y-5" aria-busy="true">
        <div className="card h-24 animate-pulse bg-slate-100" />
        <div className="card h-32 animate-pulse bg-slate-100" />
        <div className="card"><SkeletonRows rows={4} /></div>
      </div>
    );
  }

  if (!status) {
    return (
      <div className="card">
        <EmptyState
          title="Cannot reach the trading backend"
          action={<button type="button" className="btn-secondary" onClick={() => void statusQuery.refetch()}>Try again</button>}
        >
          Your saved trades are stored on disk and will reappear as soon as the backend is back. If it is restarting, this page reconnects by itself.
        </EmptyState>
      </div>
    );
  }

  const hasRun = status.runId != null;
  const startRun = (input: Parameters<typeof start.mutate>[0]) =>
    start.mutate(input, { onSuccess: () => { setNewRunOpen(false); setTab('positions'); } });
  const startError = start.isError ? errorMessage(start.error, 'The run could not be started.') : undefined;

  const tabs: { key: TabKey; label: string; count?: number }[] = [
    { key: 'positions', label: 'Open positions', count: status.positions.length },
    { key: 'history', label: 'Trade history' },
    { key: 'activity', label: 'Activity log' },
    { key: 'runs', label: 'Runs', count: status.runCount },
    { key: 'strategy', label: 'Strategy' },
  ];

  return (
    <div className="space-y-5">
      {statusQuery.isError && (
        <div role="alert" className="flex items-center gap-2 rounded-md border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-900">
          <AlertTriangle className="h-4 w-4 flex-none" aria-hidden="true" />
          Connection to the backend was lost. Showing the last known data; trades are saved on disk and the page reconnects automatically.
        </div>
      )}

      {hasRun ? (
        <>
          <RunStatusBar
            status={status}
            now={now}
            stopping={stop.isPending}
            newRunOpen={newRunOpen}
            onStop={() => stop.mutate()}
            onToggleNewRun={() => setNewRunOpen((open) => !open)}
          />

          {newRunOpen && !status.running && (
            <Panel title="Start a new run" subtitle="A new run begins with fresh cash. Open positions from the last run stay recorded with that run.">
              <StartRunForm
                busy={start.isPending}
                error={startError}
                note={status.positions.length > 0 ? `Run #${status.runId} still holds ${status.positions.length} open position(s). They are not sold when a new run starts.` : undefined}
                onSubmit={startRun}
              />
            </Panel>
          )}

          <KpiStrip status={status} />

          <Panel title="Equity curve" subtitle={`Run #${status.runId} · dashed line marks the starting balance`}>
            <EquityChart points={equityQuery.data ?? []} startingCash={status.startingCash} />
          </Panel>

          <section className="card overflow-hidden" aria-label="Positions, history and strategy">
            <div role="tablist" aria-label="Trading sections" className="flex gap-1 overflow-x-auto border-b border-slate-200 px-3">
              {tabs.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  role="tab"
                  id={`tab-${item.key}`}
                  aria-selected={tab === item.key}
                  aria-controls={`panel-${item.key}`}
                  onClick={() => setTab(item.key)}
                  className={`-mb-px whitespace-nowrap border-b-2 px-3 py-3 text-sm font-medium transition-colors ${
                    tab === item.key ? 'border-green-700 text-green-800' : 'border-transparent text-slate-500 hover:text-slate-800'
                  }`}
                >
                  {item.label}
                  {item.count != null && <span className="ml-1.5 rounded-full bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-600">{item.count}</span>}
                </button>
              ))}
            </div>
            <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
              {tab === 'positions' && <PositionsTable positions={status.positions} maxPositions={status.maxPositions} running={status.running} />}
              {tab === 'history' && <TradeHistory currentRunId={status.runId} />}
              {tab === 'activity' && <ActivityLog />}
              {tab === 'runs' && <RunsTable currentRunId={status.runId} />}
              {tab === 'strategy' && <StrategyPanel status={status} />}
            </div>
          </section>
        </>
      ) : (
        <>
          <Panel title="Start your paper trading account" subtitle="Practice the strategy with simulated money. Nothing is sent to a broker.">
            <StartRunForm busy={start.isPending} error={startError} onSubmit={startRun} />
          </Panel>
          <Panel title="How it works">
            <StrategyPanel status={status} />
          </Panel>
        </>
      )}
    </div>
  );
}
