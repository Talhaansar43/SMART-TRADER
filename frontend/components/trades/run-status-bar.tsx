'use client';

import { Plus, Square } from 'lucide-react';
import type { BotStatus } from '@/lib/paper-bot';
import { Badge } from './desk-ui';
import { countdown, formatDuration, formatTime, price } from './format';

export function RunStatusBar({
  status,
  now,
  stopping,
  newRunOpen,
  onStop,
  onToggleNewRun,
}: {
  status: BotStatus;
  now: number;
  stopping: boolean;
  newRunOpen: boolean;
  onStop: () => void;
  onToggleNewRun: () => void;
}) {
  const { universe } = status;
  const progress = universe.total ? (universe.scannedThisPass / universe.total) * 100 : 0;

  let activity = 'Idle';
  if (status.running) {
    if (universe.total === 0) activity = 'Loading the symbol list…';
    else if (status.checking) {
      const names = universe.currentBatch;
      activity = `Reading ${names.length} symbols (${names.slice(0, 4).join(', ')}${names.length > 4 ? ', …' : ''})`;
    } else
      activity = `Last scan ${formatTime(status.lastCheckedAt)}${status.nextCheckAt ? ` · next in ${countdown(status.nextCheckAt, now)}` : ''}`;
  }

  return (
    <section className="card px-5 py-4" aria-label="Run status">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="flex items-center gap-2">
            <span className={`h-2.5 w-2.5 rounded-full ${status.running ? 'animate-pulse bg-green-600' : 'bg-slate-400'}`} aria-hidden="true" />
            <span className="text-sm font-semibold text-slate-900">{status.running ? 'Running' : 'Stopped'}</span>
          </div>
          <span className="text-sm text-slate-600">
            Run #{status.runId} of {status.runCount} · {status.running ? `up ${formatDuration(status.startedAt)}` : `started ${formatDuration(status.startedAt)} ago`}
          </span>
          <Badge tone="warning" title="Orders are simulated. Nothing is sent to a broker.">PAPER</Badge>
          <Badge tone="positive" title={status.persistence.path}>HISTORY SAVED</Badge>
        </div>
        <div className="flex items-center gap-2">
          {status.running ? (
            <button type="button" className="btn-secondary gap-2 !py-1.5 text-sm" onClick={onStop} disabled={stopping}>
              <Square className="h-3.5 w-3.5" aria-hidden="true" />
              {stopping ? 'Stopping…' : 'Stop'}
            </button>
          ) : (
            <button type="button" className="btn-primary gap-2 !py-1.5 text-sm" onClick={onToggleNewRun} aria-expanded={newRunOpen}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              New run
            </button>
          )}
        </div>
      </div>

      {status.running && (
        <div className="mt-3 space-y-1.5" role="status" aria-live="polite">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <span className={status.checking ? 'text-amber-700' : ''}>{activity}</span>
            <span>
              Pass {universe.pass} · {universe.scannedThisPass} of {universe.total} symbols · {universe.unavailable} unavailable
              {universe.lastPassSeconds != null && ` · last pass ${Math.round(universe.lastPassSeconds)}s`}
            </span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full rounded-full bg-green-600 transition-all duration-500" style={{ width: `${progress}%` }} />
          </div>
        </div>
      )}

      {Object.keys(status.regime).length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
          {status.regime.STOCK && (
            <Badge
              tone={status.stockMarketOpen ? 'positive' : 'warning'}
              title="Stock orders are only simulated while the US session (9:30–16:00 ET) is open, so fills never use a stale closing price. Crypto trades around the clock."
            >
              US market {status.stockMarketOpen ? 'open' : 'closed · stock trades paused'}
            </Badge>
          )}
          {Object.entries(status.regime).map(([kind, regime]) => (
            <Badge
              key={kind}
              tone={regime.on ? 'positive' : 'negative'}
              title={`New ${kind === 'STOCK' ? 'stock' : 'crypto'} buys are ${regime.on ? 'allowed' : 'paused'} while ${regime.symbol} is ${regime.on ? 'above' : 'below'} its 200-day average.`}
            >
              {kind === 'STOCK' ? 'Stocks' : 'Crypto'} market filter {regime.on ? 'ON' : 'OFF'} · {regime.symbol} {price(regime.close)} vs 200d {price(regime.sma200)}
            </Badge>
          ))}
        </div>
      )}

      {status.lastError && (
        <p role="status" className="mt-3 text-xs text-amber-800">
          {status.lastError}
        </p>
      )}
    </section>
  );
}
