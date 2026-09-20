import { describe, it, expect, vi } from 'vitest';

// --- Mock firebase app/auth instance (../utils/firebase) ---
// The store imports `{ auth }` from '../utils/firebase'. We expose a sentinel
// object so we can assert it is forwarded to the firebase/auth functions.
const fakeAuth = { __isFakeAuth: true };
vi.mock('../../utils/firebase', () => ({
  auth: fakeAuth,
}));

// --- Mock the firebase/auth SDK functions ---
vi.mock('firebase/auth', () => ({
  signInWithEmailAndPassword: vi.fn(),
  createUserWithEmailAndPassword: vi.fn(),
  sendPasswordResetEmail: vi.fn(),
  signOut: vi.fn(),
  onAuthStateChanged: vi.fn(),
  signInWithPopup: vi.fn(),
  signInWithRedirect: vi.fn(),
  getRedirectResult: vi.fn(),
  GoogleAuthProvider: vi.fn(function GoogleAuthProvider() {}),
  OAuthProvider: vi.fn(function OAuthProvider() {
    return { addScope: vi.fn() };
  }),
  TwitterAuthProvider: vi.fn(function TwitterAuthProvider() {}),
}));

// --- Mock the authService getAuthUser call ---
vi.mock('../../features/auth/services/authService', () => ({
  authService: {
    getAuthUser: vi.fn(),
  },
}));

// --- Mock the notification store (connect/disconnect are side effects) ---
const connect = vi.fn();
const disconnect = vi.fn();
vi.mock('../notificationStore', () => ({
  useNotificationStore: {
    getState: () => ({ connect, disconnect }),
  },
}));

// --- Mock the toast store (redirect-result errors surface as a toast: the
// user can land back on any route, so there is no login-page error banner
// to render into) ---
const addToast = vi.fn();
vi.mock('../toastStore', () => ({
  useToastStore: {
    getState: () => ({ addToast }),
  },
}));

// --- Mock the app's i18n singleton (../../i18n/config) ---
// By default this mirrors the old fallback-only behavior (return the
// provided fallback verbatim, ignoring the key) so every existing test in
// this file keeps observing the same French default strings baked into
// authErrors.ts. The dedicated localization test below swaps this mock out
// (via vi.doMock + vi.resetModules, same pattern as the "auth null" test)
// to prove the store actually calls through the singleton instead of a
// hardcoded-French shim.
vi.mock('../../i18n/config', () => ({
  default: { t: (key: string, fallback?: string) => fallback ?? key },
}));

describe('authStore — session e2e (garde a11y des écrans staff)', () => {
  it('checkAuth: auth null + session e2e posée sur window (dev seulement) => utilisateur staff simulé', async () => {
    // La garde a11y (Playwright, sans config Firebase) ne pouvait auditer aucun
    // écran d'administration : `RequireStaff` rend la page 403 sans session.
    // En développement, une session posée par `page.addInitScript` sur
    // `window.__ANIMETIX_E2E_USER__` devient l'utilisateur ; en production le
    // crochet n'existe pas.
    vi.resetModules();
    vi.doMock('../../utils/firebase', () => ({ auth: null }));
    vi.stubEnv('DEV', true);
    (window as unknown as Record<string, unknown>).__ANIMETIX_E2E_USER__ = {
      id: 1,
      username: 'staff-e2e',
      is_staff: true,
      wallet_balance: 0,
    };
    try {
      const { useAuthStore } = await import('../authStore');
      await useAuthStore.getState().checkAuth();
      const state = useAuthStore.getState();
      expect(state.isLoading).toBe(false);
      expect(state.isAuthenticated).toBe(true);
      expect(state.user?.is_staff).toBe(true);
      expect(state.user?.username).toBe('staff-e2e');
    } finally {
      delete (window as unknown as Record<string, unknown>).__ANIMETIX_E2E_USER__;
      vi.unstubAllEnvs();
      vi.doMock('../../utils/firebase', () => ({ auth: fakeAuth }));
    }
  });

  it('checkAuth: la session e2e prime aussi quand Firebase est configuré (poste de dev)', async () => {
    vi.resetModules();
    vi.doMock('../../utils/firebase', () => ({ auth: fakeAuth }));
    vi.stubEnv('DEV', true);
    (window as unknown as Record<string, unknown>).__ANIMETIX_E2E_USER__ = {
      id: 2,
      username: 'staff-dev',
      is_staff: true,
      wallet_balance: 0,
    };
    try {
      const { useAuthStore } = await import('../authStore');
      await useAuthStore.getState().checkAuth();
      expect(useAuthStore.getState().user?.username).toBe('staff-dev');
      expect(useAuthStore.getState().isAuthenticated).toBe(true);
    } finally {
      delete (window as unknown as Record<string, unknown>).__ANIMETIX_E2E_USER__;
      vi.unstubAllEnvs();
    }
  });

  it('checkAuth: la session e2e est ignorée hors développement', async () => {
    vi.resetModules();
    vi.doMock('../../utils/firebase', () => ({ auth: null }));
    vi.stubEnv('DEV', false);
    (window as unknown as Record<string, unknown>).__ANIMETIX_E2E_USER__ = { is_staff: true };
    try {
      const { useAuthStore } = await import('../authStore');
      await useAuthStore.getState().checkAuth();
      expect(useAuthStore.getState().user).toBeNull();
      expect(useAuthStore.getState().isAuthenticated).toBe(false);
    } finally {
      delete (window as unknown as Record<string, unknown>).__ANIMETIX_E2E_USER__;
      vi.unstubAllEnvs();
      vi.doMock('../../utils/firebase', () => ({ auth: fakeAuth }));
    }
  });
});
