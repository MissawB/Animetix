import { apiClient } from '../../../utils/apiClient';

export interface CompanionResponse {
  response: string;
  history: { role: string; content: string }[];
}

export const companionService = {
  interact: async (
    mentorId: string,
    message: string,
    contextUrl = '',
    customPersona?: string,
  ): Promise<CompanionResponse> => {
    // Appel long : un tour au 27B prend jusqu'à 200 s au réveil du brain,
    // au-delà des 125 s du Worker Cloudflare (« Erreur 524 », prod 2026-10-01).
    return apiClient('/api/v1/companion/interact/', {
      method: 'POST',
      long: true,
      body: JSON.stringify({
        mentor_id: mentorId,
        user_message: message,
        context_url: contextUrl,
        custom_persona: customPersona,
      }),
    });
  },
};
