import { describe, it, expect, vi, beforeEach } from 'vitest';
import type { AudioLabState, VoiceProfile } from '../../../../types';
import { apiClient } from '../../../../utils/apiClient';
import { audioLabService } from '../audioLabService';

vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

const mocked = vi.mocked(apiClient);

const makeState = (): AudioLabState => ({}) as AudioLabState;
const makeProfile = (): VoiceProfile => ({}) as VoiceProfile;

describe('audioLabService', () => {
  beforeEach(() => vi.clearAllMocks());

  it('getState fetches the base endpoint', async () => {
    const state = makeState();
    mocked.mockResolvedValue(state);

    const result = await audioLabService.getState();

    expect(mocked).toHaveBeenCalledWith('/api/v1/labs/audio/');
    expect(result).toBe(state);
  });

  /**
   * Audit du 2026-09-10. `process` postait sur `/api/v1/labs/audio/process/`,
   * une route qui n'a JAMAIS ete enregistree — la vue de metadonnees du labo
   * audio ne liste d'ailleurs que trois outils, et aucun ne s'appelle
   * « process ». Le travail que la page demande (un texte + un echantillon de
   * voix) est un clonage vocal, et il a une vraie route : `labs/voice-cloning/`.
   *
   * Le signe etait dans le code : la page construisait un `VoiceCloningPayload`
   * puis le faisait passer en force (`as unknown as AudioProcessPayload`). Le
   * cast masquait le fait que les deux formes n'ont aucun champ en commun.
   *
   * L'ancien test de ce fichier epinglait la route morte : ecrit apres coup, il
   * documentait le bug au lieu de l'attraper.
   */
  it('process envoie le clonage vocal sur la route qui le sert', async () => {
    mocked.mockResolvedValue({ status: 'success', audio_data: 'data:audio/wav;base64,AA' });
    const echantillon = new File(['x'], 'ref.wav', { type: 'audio/wav' });

    await audioLabService.process({ text: 'bonjour', audio_file: echantillon });

    const [url, options] = mocked.mock.calls[0];
    expect(url).toBe('/api/v1/labs/voice-cloning/');
    const corps = options?.body as FormData;
    expect(corps).toBeInstanceOf(FormData);
    expect(corps.get('target_text')).toBe('bonjour');
    expect(corps.get('reference_audio')).toBe(echantillon);
  });

  it("expose l'audio rendu sous la cle que la page lit", async () => {
    mocked.mockResolvedValue({ status: 'success', audio_data: 'data:audio/wav;base64,AA' });
    const echantillon = new File(['x'], 'ref.wav', { type: 'audio/wav' });

    const state = await audioLabService.process({ text: 'bonjour', audio_file: echantillon });

    // La vue rend `audio_data`, la page joue `data.audio_url` : sans cette
    // traduction, la route corrigee resterait muette a l'ecran.
    expect(state.audio_url).toBe('data:audio/wav;base64,AA');
  });

  it('searchSeiyuu encodes the query only', async () => {
    const res = { query: 'a b', results: [] as VoiceProfile[] };
    mocked.mockResolvedValue(res);

    const result = await audioLabService.searchSeiyuu('a b');

    expect(mocked).toHaveBeenCalledWith('/api/v1/labs/audio/seiyuu/?q=a%20b');
    expect(result).toBe(res);
  });

  it('searchSeiyuu appends language and origin when provided', async () => {
    mocked.mockResolvedValue({ query: 'k', results: [] as VoiceProfile[] });

    await audioLabService.searchSeiyuu('k', 'ja', 'JP');

    expect(mocked).toHaveBeenCalledWith('/api/v1/labs/audio/seiyuu/?q=k&language=ja&origin=JP');
  });

  it('ingestVoice posts the payload', async () => {
    const res = { message: 'ok', profile: makeProfile() };
    mocked.mockResolvedValue(res);
    const payload = { name: 'Voice', language: 'ja', query: 'q' };

    const result = await audioLabService.ingestVoice(payload);

    expect(mocked).toHaveBeenCalledWith('/api/v1/labs/audio/seiyuu/ingest/', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    expect(result).toBe(res);
  });
});
