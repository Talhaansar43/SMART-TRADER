'use client';

import { useMemo } from 'react';
import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { EquityPoint } from '@/lib/paper-bot';
import { EmptyState } from './desk-ui';
import { money, signedPercent } from './format';

interface ChartPoint {
  t: number;
  equity: number;
}

function EquityTooltip({ active, payload, startingCash }: { active?: boolean; payload?: { payload: ChartPoint }[]; startingCash: number }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="rounded-md border border-slate-200 bg-white px-3 py-2 text-xs shadow-md">
      <p className="text-slate-500">{new Date(point.t).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}</p>
      <p className="mt-0.5 text-sm font-semibold text-slate-900">{money(point.equity)}</p>
      <p className="text-slate-500">{signedPercent(point.equity / startingCash - 1, 2)} vs start</p>
    </div>
  );
}

export function EquityChart({ points, startingCash }: { points: EquityPoint[]; startingCash: number }) {
  const data = useMemo<ChartPoint[]>(() => points.map((point) => ({ t: new Date(point.time).getTime(), equity: point.equity })), [points]);

  if (data.length < 2) {
    return <EmptyState title="Building the equity curve">A point is saved after every trade, every scan pass and about once a minute. The curve appears after the first few.</EmptyState>;
  }

  const rising = data[data.length - 1].equity >= startingCash;
  const color = rising ? '#197849' : '#bd4c49';
  const shortSpan = data[data.length - 1].t - data[0].t < 2 * 86_400_000;
  const tick = (value: number) =>
    new Date(value).toLocaleString('en-US', shortSpan ? { hour: '2-digit', minute: '2-digit' } : { month: 'short', day: 'numeric' });

  return (
    <div className="px-2 pb-3 pt-4 sm:px-4" role="img" aria-label={`Equity curve, currently ${money(data[data.length - 1].equity)}`}>
      <ResponsiveContainer width="100%" height={260}>
        <AreaChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="equityFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={color} stopOpacity={0.22} />
              <stop offset="95%" stopColor={color} stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="#e3ebe6" vertical={false} />
          <XAxis dataKey="t" type="number" scale="time" domain={['dataMin', 'dataMax']} tickFormatter={tick} tick={{ fontSize: 11, fill: '#687b6d' }} tickLine={false} axisLine={false} minTickGap={56} />
          <YAxis domain={['auto', 'auto']} width={64} tickFormatter={(value: number) => `$${Math.round(value).toLocaleString('en-US')}`} tick={{ fontSize: 11, fill: '#687b6d' }} tickLine={false} axisLine={false} />
          <ReferenceLine y={startingCash} stroke="#8fa294" strokeDasharray="4 4" label={{ value: 'Start', position: 'insideTopLeft', fontSize: 11, fill: '#687b6d' }} />
          <Tooltip content={<EquityTooltip startingCash={startingCash} />} />
          <Area type="monotone" dataKey="equity" stroke={color} strokeWidth={2} fill="url(#equityFill)" isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
