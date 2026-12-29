/**
 * File Purpose: Trading page - paper account performance, positions, saved trade history and bot controls
 * Last Updated: 3 November 2026
 * Dependencies: lib/paper-bot.ts, components/trades/*
 * Related Files: backend/app/api/routes/trades.py (bot endpoints)
 */

'use client';

import { TradingDesk } from '@/components/trades/trading-desk';

export default function TradesPage() {
  return (
    <div className="space-y-5">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Trading</h1>
        <p className="mt-1 text-sm text-slate-600">
          Paper account running the Trend Breakout strategy on S&amp;P 500 stocks and major crypto. Every trade is saved with the reason behind it.
        </p>
      </header>
      <TradingDesk />
    </div>
  );
}
