import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/lib/api-client';

export type AssetType = 'STOCK' | 'CRYPTO';

export interface BotTrade {
  id: number;
  runId: number;
  symbol: string;
  assetType: AssetType;
  side: 'BUY' | 'SELL';
  quantity: number;
  price: number;
  total: number;
  fee: number;
  realizedPnl: number | null;
  reason: string;
  signalDate: string;
  createdAt: string;
}

export interface BotPosition {
  symbol: string;
  assetType: AssetType;
  quantity: number;
  averageEntryPrice: number;
  lastPrice: number;
  stopPrice: number;
  marketValue: number;
  unrealizedPnl: number;
  unrealizedPct: number | null;
  allocationPct: number | null;
  stopDistancePct: number | null;
  daysHeld: number | null;
  entryDate: string;
  reason: string;
}

export interface BotStats {
  trades?: number;
  closed?: number;
  wins?: number;
  losses?: number;
  winRate?: number | null;
  avgWin?: number | null;
  avgLoss?: number | null;
  profitFactor?: number | null;
  best?: { symbol: string; pnl: number } | null;
  worst?: { symbol: string; pnl: number } | null;
}

export interface BotStatus {
  running: boolean;
  stockMarketOpen: boolean;
  runId: number | null;
  runCount: number;
  persistence: { path: string; saved: boolean };
  riskPolicy: {
    maxOrderPct: number;
    maxPositionPct: number;
    cashBufferPct: number;
    maxOrdersPerDay: number;
    minOrderUsd: number;
    blockedSymbols: string[];
  };
  strategyInfo: { name: string; rules: string[] };
  checking: boolean;
  checks: number;
  startedAt: string | null;
  lastCheckedAt: string | null;
  nextCheckAt: string | null;
  intervalSeconds: number;
  maxPositions: number;
  startingCash: number;
  cash: number;
  equity: number;
  returnPct: number | null;
  realizedPnl: number;
  unrealizedPnl: number;
  exposurePct: number | null;
  peakEquity: number;
  maxDrawdownPct: number;
  stats: BotStats;
  regime: Record<string, { symbol: string; on: boolean; close: number; sma200: number }>;
  universe: {
    total: number;
    stocks: number;
    crypto: number;
    pass: number;
    scannedThisPass: number;
    batchSize: number;
    lastPassSeconds: number | null;
    currentBatch: string[];
    uptrend: number;
    downtrend: number;
    unavailable: number;
  };
  positions: BotPosition[];
  lastError: string | null;
}

export interface BotEvent {
  time: string;
  level: 'info' | 'warn' | 'trade';
  message: string;
}

export interface EquityPoint {
  time: string;
  equity: number;
  cash: number;
}

export interface BotRun {
  id: number;
  status: 'running' | 'stopped';
  startedAt: string;
  endedAt: string | null;
  startingCash: number;
  equity: number;
  returnPct: number | null;
  realizedPnl: number;
  openPositions: number;
  trades: number;
  closed: number;
  wins: number;
  includeStocks: boolean;
  includeCrypto: boolean;
  maxPositions: number;
}

export interface TradeFilters {
  q: string;
  side: '' | 'BUY' | 'SELL';
  assetType: '' | AssetType;
  currentRunOnly: boolean;
}

export interface TradePage {
  items: BotTrade[];
  total: number;
}

export interface StartRunInput {
  initialCash: number;
  maxPositions: number;
  intervalSeconds: number;
  includeStocks: boolean;
  includeCrypto: boolean;
  blockedSymbols: string[];
}

export const TRADES_PAGE_SIZE = 25;
const BASE = '/api/trades/bot';

export function tradeParams(filters: TradeFilters, runId: number | null) {
  return {
    q: filters.q.trim() || undefined,
    side: filters.side || undefined,
    assetType: filters.assetType || undefined,
    runId: filters.currentRunOnly && runId != null ? runId : undefined,
  };
}

export function useBotStatus() {
  return useQuery({
    queryKey: ['bot', 'status'],
    queryFn: async () => (await apiClient.get<BotStatus>(`${BASE}/status`)).data,
    refetchInterval: 3000,
    staleTime: 0,
    retry: 5,
  });
}

export function useBotEquity(runId: number | null, running: boolean) {
  return useQuery({
    queryKey: ['bot', 'equity', runId],
    queryFn: async () => (await apiClient.get<EquityPoint[]>(`${BASE}/equity`, { params: { runId: runId ?? undefined } })).data,
    enabled: runId != null,
    refetchInterval: running ? 15000 : false,
    staleTime: 0,
  });
}

export function useBotTrades(filters: TradeFilters, page: number, runId: number | null) {
  return useQuery({
    queryKey: ['bot', 'trades', filters, page, runId],
    queryFn: async () =>
      (
        await apiClient.get<TradePage>(`${BASE}/trades`, {
          params: { ...tradeParams(filters, runId), limit: TRADES_PAGE_SIZE, offset: page * TRADES_PAGE_SIZE },
        })
      ).data,
    placeholderData: keepPreviousData,
    refetchInterval: 5000,
    staleTime: 0,
  });
}

export function useBotEvents(enabled: boolean) {
  return useQuery({
    queryKey: ['bot', 'events'],
    queryFn: async () => (await apiClient.get<BotEvent[]>(`${BASE}/events`, { params: { limit: 300 } })).data,
    enabled,
    refetchInterval: 3000,
    staleTime: 0,
  });
}

export function useBotRuns(enabled: boolean) {
  return useQuery({
    queryKey: ['bot', 'runs'],
    queryFn: async () => (await apiClient.get<BotRun[]>(`${BASE}/runs`)).data,
    enabled,
    refetchInterval: 15000,
    staleTime: 0,
  });
}

export function useStartBot() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: StartRunInput) => (await apiClient.post<BotStatus>(`${BASE}/start`, input)).data,
    onSuccess: (data) => {
      queryClient.setQueryData(['bot', 'status'], data);
      void queryClient.invalidateQueries({ queryKey: ['bot'] });
    },
  });
}

export function useStopBot() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => (await apiClient.post<BotStatus>(`${BASE}/stop`)).data,
    onSuccess: (data) => {
      queryClient.setQueryData(['bot', 'status'], data);
      void queryClient.invalidateQueries({ queryKey: ['bot'] });
    },
  });
}

export async function fetchAllTrades(filters: TradeFilters, runId: number | null) {
  return (await apiClient.get<TradePage>(`${BASE}/trades`, { params: { ...tradeParams(filters, runId), limit: 5000 } })).data.items;
}

export function errorMessage(error: unknown, fallback: string) {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === 'string' ? detail : fallback;
}
