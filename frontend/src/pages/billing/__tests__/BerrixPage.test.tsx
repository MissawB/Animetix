import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import BerrixPage from '../BerrixPage';

/**
 * La page dit ce que sont les Berrix, comment on en gagne, ce que ça coûte (lu
 * sur l'API) et tient le carnet. Ce qu'elle ne fait plus : la « recharge
 * active » (15 s d'attente sans pub, refusée par le backend hors DEBUG), le
 * Boost sans effet, les dons vers un Patreon inexistant.
 */

vi.mock('../../../features/billing/components/PassiveAdMiner', () => ({
  PassiveAdMiner: () => null,
}));

let mockAuth: { user: Record<string, unknown> | null; refetchUser: () => Promise<void> } = {
  user: null,
  refetchUser: vi.fn().mockResolvedValue(undefined),
};
vi.mock('../../../store/authStore', () => ({
  useAuthStore: (selector: (s: typeof mockAuth) => unknown) => selector(mockAuth),
}));

const mockMining = {
  isEnabled: true,
  setEnabled: vi.fn(),
  timeLeft: 125,
  totalMined: 30,
  status: 'ONLINE',
};
vi.mock('../../../store/passiveMiningStore', () => ({
  usePassiveMiningStore: () => mockMining,
}));

const mockApi = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (...args: unknown[]) => mockApi(...args),
}));

const COSTS = {
  feature_costs: { vision_clip: 6, paradox: 8, vs_battle: 12, akinetix_rl: 12, manga_voice: 200 },
  daily_grant_bx: 1000,
  daily_grant_cooldown_hours: 24,
  mining_reward_bx: 10,
  mining_cooldown_seconds: 180,
};
const LEDGER = {
  history: [
    {
      amount: 1000,
      type: 'daily_grant',
      description: 'Recharge de secours',
      date: '2026-09-12T08:00:00Z',
    },
    {
      amount: -6,
      type: 'ai_usage',
      description: 'Vision Quest — analyse CLIP',
      date: '2026-09-12T08:30:00Z',
    },
  ],
  pagination: { total_pages: 3, page: 1 },
};

const routeApi = (url: string, opts?: { method?: string }) => {
  if (url.startsWith('/api/v1/billing/costs/')) return Promise.resolve(COSTS);
  if (url.startsWith('/api/v1/billing/wallet/balance/')) return Promise.resolve(LEDGER);
  if (url.startsWith('/api/v1/profiles/refill_quota/') && opts?.method === 'POST')
    return Promise.resolve({ status: 'refilled', new_balance: 2250 });
  return Promise.reject(new Error(`unexpected ${url}`));
};

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <BerrixPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('BerrixPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockApi.mockImplementation(routeApi);
    mockAuth = {
      user: { username: 'Tester', wallet_balance: 1250 },
      refetchUser: vi.fn().mockResolvedValue(undefined),
    };
  });

  it('dit que les Berrix ne s’achètent pas et montre le solde', () => {
    renderPage();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/ne s’achètent pas/i);
    expect(document.body.textContent).toMatch(/1.?250 Bx/);
  });

  it('lit les prix sur l’API et n’affiche pas ce qui n’est pas facturé', async () => {
    renderPage();
    expect(await screen.findByText(/Vision Quest, une analyse/)).toBeInTheDocument();
    expect(document.body.textContent).toMatch(/Le Paradoxe, une partie/);
    expect(document.body.textContent).toMatch(/200 Bx/);
    // `akinetix_rl` est dans la table mais son prélèvement a été retiré.
    expect(document.body.textContent).not.toMatch(/akinetix_rl/i);
    expect(document.body.textContent).toMatch(/1.?000 Bx, une fois par 24 h/);
    expect(document.body.textContent).toMatch(/10 Bx toutes les 3 minutes/);
  });

  it('tient le carnet : lignes traduites, montants signés, pagination en phrase', async () => {
    renderPage();
    expect(await screen.findByText('Crédit du jour')).toBeInTheDocument();
    expect(screen.getByText('Usage de l’IA')).toBeInTheDocument();
    expect(document.body.textContent).toMatch(/\+1.?000 Bx/);
    expect(document.body.textContent).toMatch(/-6 Bx/);
    expect(document.body.textContent).toMatch(/page 1 sur 3/);
    expect(document.body.textContent).not.toMatch(/ad_passive|ai_usage|daily_grant/);
  });

  it('prend le crédit du jour sur l’API des profils, et jamais sur watch-ad', async () => {
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: /prendre mon crédit/i }));
    await waitFor(() =>
      expect(mockApi).toHaveBeenCalledWith(
        '/api/v1/profiles/refill_quota/',
        expect.objectContaining({ method: 'POST' }),
      ),
    );
    expect(await screen.findByRole('status')).toHaveTextContent(/1.?000 Bx, crédités/);
    expect(mockAuth.refetchUser).toHaveBeenCalled();
    const urls = mockApi.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes('watch-ad'))).toBe(false);
  });

  it('dit « déjà pris » quand le backend répond 429', async () => {
    mockApi.mockImplementation((url: string, opts?: { method?: string }) => {
      if (url.startsWith('/api/v1/profiles/refill_quota/')) {
        const err = new Error('Prochain crédit possible le 13/09/2026 à 08:00 UTC.') as Error & {
          status?: number;
        };
        err.status = 429;
        return Promise.reject(err);
      }
      return routeApi(url, opts);
    });
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: /prendre mon crédit/i }));
    expect(await screen.findByRole('status')).toHaveTextContent(/Déjà pris/);
  });

  it('sans compte : les prix restent lisibles, le carnet demande de se connecter', async () => {
    mockAuth = { user: null, refetchUser: vi.fn() };
    renderPage();
    expect(await screen.findByText(/Vision Quest, une analyse/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /prendre mon crédit/i })).not.toBeInTheDocument();
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs).toContain('/auth/login/');
    const urls = mockApi.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes('wallet/balance'))).toBe(false);
  });
});

describe('BerrixPage translations', () => {
  const files = [
    path.resolve(__dirname, '../BerrixPage.tsx'),
    path.resolve(__dirname, '../components/BerrixLedger.tsx'),
  ];
  const source = files.map((f) => fs.readFileSync(f, 'utf-8')).join('\n');
  const used = [...source.matchAll(/'billing\.berrix\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).billing
          ?.berrix,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(30);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
