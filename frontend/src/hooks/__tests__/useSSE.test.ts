import { renderHook, act, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { useSSE, type SSEEvent } from '../useSSE';
import { useAuthStore } from '../../store/authStore';

// Mesuré en prod le 2026-09-19 : `EventSource` ne porte aucun en-tête, et le
// serveur (vues Django async, session inexistante) répondait 402 « Vous devez
// être connecté » à tout visiteur pourtant connecté — Expert Nexus et Tree of
// Thoughts étaient morts. Le flux passe désormais par `fetch` avec le jeton
// Firebase en `Authorization: Bearer`, ce qui rend aussi les 401/402 lisibles
// (EventSource ne donnait ni statut ni corps).

let token: string | undefined = 'jeton-firebase';
vi.mock('../../utils/bearerToken', () => ({
  firebaseIdToken: () => Promise.resolve(token),
}));

function sseBody(frames: string[]): ReadableStream<Uint8Array> {
  const enc = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const f of frames) controller.enqueue(enc.encode(f));
      controller.close();
    },
  });
}

function respond(status: number, body: BodyInit | null, type = 'text/event-stream') {
  return new Response(body, { status, headers: { 'content-type': type } });
}

describe('useSSE', () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    token = 'jeton-firebase';
    fetchMock.mockReset();
    vi.stubGlobal('fetch', fetchMock);
    useAuthStore.setState({ isAuthenticated: true } as never);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('carries the Firebase token as a Bearer header and parses every data: frame', async () => {
    fetchMock.mockResolvedValue(
      respond(
        200,
        sseBody([
          'data: {"type":"thought","content":"a"}\n\n',
          'data: {"type":"tok',
          'en","content":"b"}\n\ndata: {"type":"done"}\n\n',
        ]),
      ),
    );
    const events: SSEEvent[] = [];
    const { result } = renderHook(() =>
      useSSE({ url: '/api/v1/stream/tot/?q=x', onEvent: (e) => void events.push(e) }),
    );

    await act(async () => result.current.start());
    await waitFor(() => expect(result.current.isStreaming).toBe(false));

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/v1/stream/tot/?q=x');
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer jeton-firebase');
    // Un cadre coupé entre deux morceaux de flux est recollé avant le JSON.parse.
    expect(events.map((e) => e.type)).toEqual(['thought', 'token', 'done']);
    expect(result.current.error).toBeNull();
  });

  it("returning 'close' from the handler stops reading", async () => {
    let cancelled = false;
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(new TextEncoder().encode('data: {"type":"token","content":"x"}\n\n'));
      },
      cancel() {
        cancelled = true;
      },
    });
    fetchMock.mockResolvedValue(respond(200, body));
    const { result } = renderHook(() => useSSE({ url: '/s', onEvent: () => 'close' }));

    await act(async () => result.current.start());
    await waitFor(() => expect(result.current.isStreaming).toBe(false));
    expect(cancelled).toBe(true);
  });

  it('reads the 402 body instead of guessing: payment error with the server message', async () => {
    fetchMock.mockResolvedValue(
      respond(
        402,
        JSON.stringify({ error: 'Solde insuffisant (3 Bx requis).' }),
        'application/json',
      ),
    );
    const { result } = renderHook(() => useSSE({ url: '/s', onEvent: () => undefined }));

    await act(async () => result.current.start());
    await waitFor(() => expect(result.current.errorKind).toBe('payment'));
    expect(result.current.error).toBe('Solde insuffisant (3 Bx requis).');
    expect(result.current.isStreaming).toBe(false);
  });

  it('a 401 is an auth error, not a payment one', async () => {
    fetchMock.mockResolvedValue(
      respond(401, JSON.stringify({ detail: 'expired' }), 'application/json'),
    );
    const { result } = renderHook(() => useSSE({ url: '/s', onEvent: () => undefined }));

    await act(async () => result.current.start());
    await waitFor(() => expect(result.current.errorKind).toBe('auth'));
  });

  it('does not open the stream when the store says the visitor is not logged in', async () => {
    useAuthStore.setState({ isAuthenticated: false } as never);
    const { result } = renderHook(() => useSSE({ url: '/s', onEvent: () => undefined }));

    await act(async () => result.current.start());
    expect(fetchMock).not.toHaveBeenCalled();
    expect(result.current.errorKind).toBe('auth');
  });

  it('opens without a header when no token is available and auth is not required', async () => {
    token = undefined;
    fetchMock.mockResolvedValue(respond(200, sseBody(['data: {"type":"done"}\n\n'])));
    const { result } = renderHook(() =>
      useSSE({ url: '/s', onEvent: () => undefined, requireAuth: false }),
    );

    await act(async () => result.current.start());
    await waitFor(() => expect(result.current.isStreaming).toBe(false));
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect((init.headers as Record<string, string>).Authorization).toBeUndefined();
  });

  it('ignores SSE comment frames (the server keepalive) without breaking the stream', async () => {
    fetchMock.mockResolvedValue(
      respond(
        200,
        sseBody([': keepalive\n\n', ': keepalive\n\ndata: {"type":"token","content":"x"}\n\n']),
      ),
    );
    const events: SSEEvent[] = [];
    const { result } = renderHook(() => useSSE({ url: '/s', onEvent: (e) => void events.push(e) }));

    await act(async () => result.current.start());
    await waitFor(() => expect(result.current.isStreaming).toBe(false));
    expect(events).toEqual([{ type: 'token', content: 'x' }]);
    expect(result.current.error).toBeNull();
  });

  it('a network failure before any event is a generic error', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'));
    const { result } = renderHook(() => useSSE({ url: '/s', onEvent: () => undefined }));

    await act(async () => result.current.start());
    await waitFor(() => expect(result.current.errorKind).toBe('generic'));
  });
});
