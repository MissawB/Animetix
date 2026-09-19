import { useEffect, useRef, useState, useCallback } from 'react';
import { useAuthStore } from '../store/authStore';
import { firebaseIdToken } from '../utils/bearerToken';

/** Shape of every SSE JSON event coming from the server. */
export interface SSEEvent {
  type: string;
  data?: unknown;
  content?: unknown;
  [key: string]: unknown;
}

export interface UseSSEOptions {
  /**
   * Full URL to the SSE endpoint, fetched with the Firebase token as a Bearer header.
   * Example: `/api/v1/stream/tot/?q=${encodeURIComponent(query)}`
   */
  url: string;

  /**
   * Called for every `data:` frame after JSON.parse.
   * Return `'close'` from this handler to close the stream.
   */
  onEvent: (event: SSEEvent) => void | 'close';

  /**
   * If true, require authentication before opening the stream.
   * When the user is not logged-in, `error` will be set and the stream won't start.
   * @default true
   */
  requireAuth?: boolean;

  /** Custom message shown when the user is not authenticated. */
  authErrorMessage?: string;

  /** Fallback message for a 402 whose body carries no readable error. */
  paymentErrorMessage?: string;
}

export interface UseSSEReturn {
  /** Start (or restart) the SSE stream. */
  start: () => void;
  /** Manually stop the stream. */
  stop: () => void;
  /** Whether the stream is currently open. */
  isStreaming: boolean;
  /** Error message (auth / payment / generic). */
  error: string | null;
  /** Discriminator for the error. */
  errorKind: 'auth' | 'payment' | 'generic' | null;
}

/** The server's own message from a JSON error body, when there is one. */
async function serverMessage(response: Response): Promise<string | undefined> {
  try {
    const body = (await response.json()) as { error?: unknown; detail?: unknown };
    const msg = body.error ?? body.detail;
    return typeof msg === 'string' && msg ? msg : undefined;
  } catch {
    return undefined;
  }
}

/**
 * Shared SSE hook — the streaming equivalent of `useSocket.ts`.
 *
 * The stream is read with `fetch`, not `EventSource`: the app authenticates by
 * Firebase token on every request and never opens a Django session, and
 * `EventSource` cannot carry a header. Measured in production on 2026-09-19:
 * every logged-in visitor got 402 « Vous devez être connecté » on Expert Nexus
 * and Tree of Thoughts. Reading the response ourselves also gives us the real
 * status and body, so a 402 shows the server's reason instead of a guess.
 */
export function useSSE({
  url,
  onEvent,
  requireAuth = true,
  authErrorMessage = "Ce mode utilise l'IA (GPU) et coûte des Berrix. Connecte-toi d'abord.",
  paymentErrorMessage = 'Requête refusée. Vérifie ton solde de Berrix (ce mode IA en consomme) puis réessaie.',
}: UseSSEOptions): UseSSEReturn {
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [errorKind, setErrorKind] = useState<'auth' | 'payment' | 'generic' | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  // Keep the latest callback in a ref so we don't restart the stream
  // when only the handler identity changes.
  const onEventRef = useRef(onEvent);
  useEffect(() => {
    onEventRef.current = onEvent;
  }, [onEvent]);

  const stop = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
  }, []);

  const start = useCallback(() => {
    if (requireAuth && !useAuthStore.getState().isAuthenticated) {
      setError(authErrorMessage);
      setErrorKind('auth');
      return;
    }

    // Close any previous stream.
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setError(null);
    setErrorKind(null);
    setIsStreaming(true);

    const finish = () => {
      if (abortRef.current === controller) abortRef.current = null;
      setIsStreaming(false);
    };

    const fail = (kind: 'auth' | 'payment' | 'generic', message: string) => {
      setError(message);
      setErrorKind(kind);
      finish();
    };

    void (async () => {
      try {
        const token = await firebaseIdToken();
        const headers: Record<string, string> = { Accept: 'text/event-stream' };
        if (token) headers.Authorization = `Bearer ${token}`;

        const response = await fetch(url, { headers, signal: controller.signal });

        if (response.status === 401) {
          fail('auth', (await serverMessage(response)) ?? authErrorMessage);
          return;
        }
        if (response.status === 402) {
          fail('payment', (await serverMessage(response)) ?? paymentErrorMessage);
          return;
        }
        if (!response.ok || !response.body) {
          fail('generic', (await serverMessage(response)) ?? `Flux refusé (${response.status}).`);
          return;
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          // Frames are separated by a blank line; a partial frame stays in the buffer.
          let cut = buffer.indexOf('\n\n');
          while (cut !== -1) {
            const frame = buffer.slice(0, cut);
            buffer = buffer.slice(cut + 2);
            cut = buffer.indexOf('\n\n');
            const data = frame
              .split('\n')
              .filter((line) => line.startsWith('data:'))
              .map((line) => line.slice(5).trim())
              .join('\n');
            if (!data) continue;
            let parsed: SSEEvent;
            try {
              parsed = JSON.parse(data) as SSEEvent;
            } catch (e) {
              console.error('[useSSE] Failed to parse event data', e);
              continue;
            }
            if (onEventRef.current(parsed) === 'close') {
              await reader.cancel();
              finish();
              return;
            }
          }
        }
        finish();
      } catch (e) {
        if (controller.signal.aborted) return; // stopped on purpose
        console.error('[useSSE] Stream failed', e);
        fail('generic', 'Le flux a été interrompu. Réessaie.');
      }
    })();
  }, [url, requireAuth, authErrorMessage, paymentErrorMessage]);

  // Close the stream when the component unmounts.
  useEffect(() => {
    return () => {
      abortRef.current?.abort();
      abortRef.current = null;
    };
  }, []);

  return { start, stop, isStreaming, error, errorKind };
}
