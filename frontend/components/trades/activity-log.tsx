'use client';

import { useState } from 'react';
import { useBotEvents } from '@/lib/paper-bot';
import { EmptyState, Segmented, SkeletonRows } from './desk-ui';
import { formatDateTime } from './format';

type Filter = 'all' | 'trade' | 'warn';

const DOT: Record<string, string> = { trade: 'bg-green-600', warn: 'bg-amber-500', info: 'bg-slate-300' };

export function ActivityLog() {
  const [filter, setFilter] = useState<Filter>('all');
  const query = useBotEvents(true);
  const events = (query.data ?? []).filter((event) => filter === 'all' || event.level === filter);

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
        <Segmented<Filter>
          label="Filter activity"
          value={filter}
          onChange={setFilter}
          options={[{ value: 'all', label: 'All' }, { value: 'trade', label: 'Trades' }, { value: 'warn', label: 'Warnings' }]}
        />
        <p className="text-xs text-slate-500">Current run · newest first · updates every 3 seconds</p>
      </div>
      {query.isPending ? (
        <SkeletonRows rows={5} />
      ) : events.length === 0 ? (
        <EmptyState title="Nothing to show">Scan results, market filter changes and every trade decision are logged here.</EmptyState>
      ) : (
        <ul className="max-h-[520px] divide-y divide-slate-100 overflow-y-auto">
          {events.map((event, index) => (
            <li key={`${event.time}-${index}`} className="flex gap-3 px-4 py-2.5 text-[13px]">
              <span className={`mt-1.5 h-2 w-2 flex-none rounded-full ${DOT[event.level] ?? DOT.info}`} aria-hidden="true" />
              <span className="w-28 flex-none text-xs text-slate-500">{formatDateTime(event.time)}</span>
              <span className={`min-w-0 break-words ${event.level === 'trade' ? 'font-medium text-slate-900' : event.level === 'warn' ? 'text-amber-800' : 'text-slate-700'}`}>
                {event.message}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
