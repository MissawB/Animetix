import { AudioLabState, VoiceProfile } from '../../../types';
import { apiClient } from '../../../utils/apiClient';

const API_BASE = '/api/v1/labs/audio';

/**
 * Ce que le formulaire du labo audio produit reellement : un texte a dire et
 * un echantillon de voix a imiter. L'ancien `AudioProcessPayload`
 * (`media_id`/`source_lang`/`target_lang`) decrivait une route de doublage qui
 * n'a jamais existe, et la page devait passer en force (`as unknown as`) pour
 * l'alimenter.
 */
export interface VoiceCloningRequest {
  text: string;
  audio_file: File | null;
  /** Demi-tons, transmis tel quel a `VoiceCloningLabView` (defaut 0). */
  pitch?: number;
}

export interface IngestVoicePayload {
  name: string;
  language: string;
  query: string;
  definition?: string;
  roles?: string;
}

export const audioLabService = {
  getState: async (): Promise<AudioLabState> => {
    return apiClient(`${API_BASE}/`);
  },
  process: async (data: VoiceCloningRequest): Promise<AudioLabState> => {
    const formData = new FormData();
    formData.append('target_text', data.text);
    if (data.audio_file) formData.append('reference_audio', data.audio_file);
    formData.append('pitch', String(data.pitch ?? 0));

    const reponse = await apiClient<{ status?: string; audio_data?: string }>(
      '/api/v1/labs/voice-cloning/',
      {
        long: true,
        method: 'POST',
        body: formData,
        isFormData: true,
      },
    );
    // La vue rend `audio_data` (une data-URI), la page joue `audio_url`.
    return { status: reponse.status, audio_url: reponse.audio_data };
  },
  searchSeiyuu: async (
    query: string,
    language?: string,
    origin?: string,
  ): Promise<{ query: string; results: VoiceProfile[] }> => {
    let url = `${API_BASE}/seiyuu/?q=${encodeURIComponent(query)}`;
    if (language) url += `&language=${language}`;
    if (origin) url += `&origin=${origin}`;
    return apiClient(url);
  },
  ingestVoice: async (
    payload: IngestVoicePayload,
  ): Promise<{ message: string; profile: VoiceProfile }> => {
    return apiClient(`${API_BASE}/seiyuu/ingest/`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
};
