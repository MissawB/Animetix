import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { supportService } from '../../features/support/services/supportService';
import { useAuthStore } from '../../store/authStore';
import { SupportTicket } from '../../types';

/**
 * Support : le bureau du courrier des lecteurs. La page Contact est l'adresse
 * où écrire ; ici on retrouve ses demandes et leurs réponses.
 *
 * Les réponses sont écrites À LA MAIN dans l'admin Django et le support est
 * GRATUIT (arbitrage du 2026-09-10, `api/social/support.py`) : la page ne
 * parle donc ni de « diagnostic IA » ni de « protocole » — une demande est une
 * lettre, la réponse porte le tampon 返信. L'API exige un compte alors que la
 * route est publique : sans compte, on n'appelle pas l'API, on dit quoi faire.
 */

const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';
const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-6 py-3 font-manga text-base font-black uppercase italic text-on-accent hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink disabled:cursor-not-allowed disabled:opacity-50';
const quietButton =
  'inline-flex items-center justify-center rounded-[2px] border-2 border-surface-text px-5 py-2.5 font-manga text-sm font-black uppercase italic text-surface-text hover:bg-surface-text hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink disabled:cursor-not-allowed disabled:opacity-50';
const field =
  'w-full rounded-[2px] border-2 border-surface-text/30 bg-surface-card px-4 py-3 text-[15px] text-surface-text placeholder:text-surface-muted focus:border-surface-text focus:outline-none';

const SupportDashboardPage: React.FC = () => {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const authLoading = useAuthStore((s) => s.isLoading);

  const [selectedTicketId, setSelectedTicketId] = useState<number | null>(null);
  const [writing, setWriting] = useState(false);
  const [subject, setSubject] = useState('');
  const [queryText, setQueryText] = useState('');

  const {
    data: tickets,
    isLoading,
    isError,
  } = useQuery<SupportTicket[]>({
    queryKey: ['support-tickets'],
    enabled: isAuthenticated,
    queryFn: async () => {
      // L'endpoint est paginé DRF : la liste est dans `results`. Même
      // normalisation que `ClubDiscoveryPage`, pour que la page tienne quelle
      // que soit la pagination côté serveur.
      const data = (await supportService.getTickets()) as
        SupportTicket[] | { results?: SupportTicket[] };
      return Array.isArray(data) ? data : (data?.results ?? []);
    },
  });

  const createTicket = useMutation({
    mutationFn: (payload: { subject: string; query: string }) =>
      supportService.createTicket(payload),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['support-tickets'] });
      setWriting(false);
      setSubject('');
      setQueryText('');
      // La demande qu'on vient d'écrire s'ouvre : on voit ce qu'on a envoyé,
      // et l'endroit où la réponse arrivera.
      setSelectedTicketId(created.id);
    },
  });

  const rateTicket = useMutation({
    mutationFn: ({ id, score }: { id: number; score: number }) =>
      supportService.rateTicket(id, score),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['support-tickets'] }),
  });

  const selectedTicket = tickets?.find((ticket) => ticket.id === selectedTicketId);
  // Le ticket créé n'est dans la liste qu'après le refetch : en attendant, le
  // détail s'affiche depuis la réponse de création.
  const shownTicket =
    selectedTicket ??
    (createTicket.data && createTicket.data.id === selectedTicketId
      ? createTicket.data
      : undefined);

  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium' });
  const longDateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'long' });
  const statusLabel: Record<SupportTicket['status'], string> = {
    open: t('support.status.open', 'ouvert'),
    resolved: t('support.status.resolved', 'résolu'),
    closed: t('support.status.closed', 'fermé'),
  };

  const openForm = () => {
    setWriting(true);
    setSelectedTicketId(null);
  };

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <div className="flex items-start gap-4">
                <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                  係
                </span>
                <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl leading-[0.95] text-surface-text">
                  {t('support.title', 'Vos demandes')}
                </h1>
              </div>
              <p className="mt-4 max-w-[62ch] text-lg leading-[1.55] text-surface-muted font-medium">
                {t('support.intro', 'Réponse à la main, gratuite, en général sous 48 heures.')}
              </p>
            </div>
            {isAuthenticated && (
              <button type="button" className={primaryButton} onClick={openForm}>
                {t('support.write', 'Écrire une demande')}
              </button>
            )}
          </header>

          {!isAuthenticated && !authLoading ? (
            <p className="mt-14 max-w-[62ch] text-[17px] leading-[1.65]">
              {t('support.anonymous.lead', 'Les demandes sont liées à un compte.')}{' '}
              <Link to="/auth/login/" className={inlineLink}>
                {t('support.anonymous.login', 'Connectez-vous')}
              </Link>
              {t('support.anonymous.mid', ', ou écrivez directement à')}{' '}
              <Link to="/contact/" className={inlineLink}>
                {t('support.anonymous.contact', 'la page contact')}
              </Link>
              .
            </p>
          ) : (
            <div className="mt-12 grid gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] lg:gap-14">
              {/* La liste : des titres, pas des cartes. La demande ouverte porte
                  un filet gauche shu ; l'état est un mot, pas une pastille. */}
              <section aria-labelledby="support-list">
                <h2 id="support-list" className="sr-only">
                  {t('support.list.heading', 'Liste des demandes')}
                </h2>
                {isLoading || authLoading ? (
                  <p className="text-[15px] text-surface-muted">
                    {t('support.list.loading', 'Chargement des demandes…')}
                  </p>
                ) : isError ? (
                  <p className="text-[15px] leading-relaxed">
                    {t(
                      'support.list.error',
                      'Les demandes n’ont pas pu être chargées. Rechargez la page ; si ça persiste, écrivez à',
                    )}{' '}
                    <Link to="/contact/" className={inlineLink}>
                      {t('support.list.error_link', 'la page contact')}
                    </Link>
                    .
                  </p>
                ) : tickets && tickets.length === 0 ? (
                  <p className="text-[15px] leading-relaxed text-surface-muted">
                    {t(
                      'support.list.empty',
                      'Aucune demande pour l’instant. Un bug, une question sur un jeu : écrivez, on répond à la main.',
                    )}
                  </p>
                ) : (
                  <ul className="border-t-2 border-surface-text">
                    {tickets?.map((ticket) => {
                      const selected = ticket.id === selectedTicketId && !writing;
                      return (
                        <li
                          key={ticket.id}
                          className="border-b border-dotted border-surface-text/40"
                        >
                          <button
                            type="button"
                            aria-current={selected ? 'true' : undefined}
                            onClick={() => {
                              setSelectedTicketId(ticket.id);
                              setWriting(false);
                            }}
                            className={`block w-full py-3.5 pr-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink ${
                              selected
                                ? 'border-l-[3px] border-shu pl-3'
                                : 'border-l-[3px] border-transparent pl-3 hover:border-surface-text/30'
                            }`}
                          >
                            <span className="block font-semibold text-[15px] leading-snug text-surface-text">
                              {ticket.subject}
                            </span>
                            <span className="mt-1 block text-[13px] text-surface-muted">
                              {dateFmt.format(new Date(ticket.created_at))} —{' '}
                              {statusLabel[ticket.status]}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </section>

              <section aria-live="polite">
                {writing ? (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      createTicket.mutate({ subject: subject.trim(), query: queryText.trim() });
                    }}
                    className="space-y-6"
                  >
                    <h2 className={sectionTitle}>
                      {t('support.form.heading', 'Nouvelle demande')}
                    </h2>
                    <div>
                      <label
                        id="ticket-subject-label"
                        htmlFor="ticket-subject"
                        className="block text-[15px] font-semibold"
                      >
                        {t('support.form.subject', 'Sujet')}
                      </label>
                      <input
                        id="ticket-subject"
                        aria-labelledby="ticket-subject-label"
                        type="text"
                        className={`mt-2 ${field}`}
                        value={subject}
                        maxLength={255}
                        onChange={(e) => setSubject(e.target.value)}
                        placeholder={t('support.form.subject_hint', 'En une ligne')}
                      />
                    </div>
                    <div>
                      <label
                        id="ticket-query-label"
                        htmlFor="ticket-query"
                        className="block text-[15px] font-semibold"
                      >
                        {t('support.form.message', 'Votre message')}
                      </label>
                      <textarea
                        id="ticket-query"
                        aria-labelledby="ticket-query-label"
                        rows={8}
                        className={`mt-2 ${field}`}
                        value={queryText}
                        onChange={(e) => setQueryText(e.target.value)}
                        placeholder={t(
                          'support.form.message_hint',
                          'La page où vous étiez, ce que vous avez fait, ce que vous attendiez.',
                        )}
                      />
                    </div>
                    {createTicket.isError && (
                      <p role="alert" className="text-[15px] leading-relaxed text-accent-ink">
                        {t(
                          'support.form.error',
                          'L’envoi a échoué. Réessayez, ou écrivez à l’adresse de',
                        )}{' '}
                        <Link to="/contact/" className={inlineLink}>
                          {t('support.form.error_link', 'la page contact')}
                        </Link>
                        .
                      </p>
                    )}
                    <div className="flex flex-wrap gap-3">
                      <button
                        type="submit"
                        className={primaryButton}
                        disabled={createTicket.isPending || !subject.trim() || !queryText.trim()}
                      >
                        {createTicket.isPending
                          ? t('support.form.sending', 'Envoi…')
                          : t('support.form.send', 'Envoyer la demande')}
                      </button>
                      <button
                        type="button"
                        className={quietButton}
                        onClick={() => setWriting(false)}
                      >
                        {t('support.form.cancel', 'Annuler')}
                      </button>
                    </div>
                  </form>
                ) : shownTicket ? (
                  <article>
                    <h2 className={sectionTitle}>{shownTicket.subject}</h2>
                    <p className="mt-2 text-[15px] text-surface-muted">
                      {t('support.detail.sent_on', 'Envoyée le {{date}}', {
                        date: longDateFmt.format(new Date(shownTicket.created_at)),
                      })}
                    </p>
                    <p className="mt-6 max-w-[62ch] whitespace-pre-line text-[17px] leading-[1.65]">
                      {shownTicket.query}
                    </p>

                    {/* « Réponse de l'équipe », et non « Réponse du Protocole
                        Cyber » sous une icône de cerveau : les réponses sont
                        écrites À LA MAIN dans l'admin Django (arbitrage du
                        2026-09-10). Annoncer une IA là où quelqu'un a répondu
                        lui-même est un mensonge gratuit. */}
                    <div className="mt-10 border-t-[3px] border-double border-surface-text pt-6">
                      {shownTicket.response ? (
                        <>
                          <h3 className="flex items-center gap-3">
                            <span className="explore-stamp -rotate-2" aria-hidden>
                              返信
                            </span>
                            <span className="font-manga font-black italic uppercase tracking-tight text-lg">
                              {t('support.detail.reply', 'Réponse de l’équipe')}
                            </span>
                          </h3>
                          <p className="mt-5 max-w-[62ch] whitespace-pre-line text-[17px] leading-[1.65]">
                            {shownTicket.response}
                          </p>

                          <div className="mt-8 flex flex-wrap items-center gap-4 text-[15px]">
                            {shownTicket.feedback_score === null ||
                            shownTicket.feedback_score === undefined ? (
                              <>
                                <span className="text-surface-muted">
                                  {t('support.rate.question', 'Cette réponse vous a aidé ?')}
                                </span>
                                <button
                                  type="button"
                                  className={quietButton}
                                  disabled={rateTicket.isPending}
                                  onClick={() =>
                                    rateTicket.mutate({ id: shownTicket.id, score: 1 })
                                  }
                                >
                                  {t('support.rate.yes', 'Oui')}
                                </button>
                                <button
                                  type="button"
                                  className={quietButton}
                                  disabled={rateTicket.isPending}
                                  onClick={() =>
                                    rateTicket.mutate({ id: shownTicket.id, score: 0 })
                                  }
                                >
                                  {t('support.rate.no', 'Non')}
                                </button>
                              </>
                            ) : (
                              <span className="text-surface-muted">
                                {t('support.rate.thanks', 'Merci, c’est noté.')}
                              </span>
                            )}
                          </div>
                        </>
                      ) : (
                        <p className="text-[15px] text-surface-muted">
                          {t(
                            'support.detail.no_reply',
                            'Pas encore de réponse : elle s’affichera ici.',
                          )}
                        </p>
                      )}
                    </div>
                  </article>
                ) : (
                  <p className="hidden lg:block text-[15px] text-surface-muted">
                    {tickets && tickets.length > 0
                      ? t('support.detail.pick', 'Choisissez une demande, ou écrivez-en une.')
                      : ''}
                  </p>
                )}
              </section>
            </div>
          )}
        </div>
      </div>
    </AnimatedPage>
  );
};

export default SupportDashboardPage;
