import React, { useState, useEffect, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import { ChevronLeft, Calendar, Clock, MapPin, Users, Send, CheckCircle } from 'lucide-react';
import { socialService } from '../../features/social/services/socialService';
import { ClubEvent } from '../../types';
import { useToastStore } from '../../store/toastStore';
import { Button } from '../../components/ui/Button';
import { useTranslation } from 'react-i18next';

const ClubEventPage: React.FC = () => {
  const { t } = useTranslation();
  const { id, eventId } = useParams<{ id: string; eventId: string }>();
  const [event, setEvent] = useState<ClubEvent | null>(null);
  const [clubName, setClubName] = useState(t('social.club_event.loading', 'Chargement...'));
  const [timeLeft, setTimeLeft] = useState({ days: 0, hours: 0, minutes: 0, seconds: 0 });
  const [isEventPast, setIsEventPast] = useState(false);
  const [isParticipating, setIsParticipating] = useState(false);
  const [participantsCount, setParticipantsCount] = useState(0);
  const [chatMessages, setChatMessages] = useState<
    { sender: string; text: string; time: string }[]
  >([
    {
      sender: 'IA Guide',
      text: t(
        'social.club_event.welcome_chat',
        "Bienvenue dans l'événement ! N'hésitez pas à poser vos questions ici.",
      ),
      time: t('social.club_event.system', 'Système'),
    },
  ]);
  const [newMessage, setNewMessage] = useState('');
  // Seuls les officiers du club peuvent annoncer le lancement de l'événement.
  const [isOfficer, setIsOfficer] = useState(false);
  const [isStarting, setIsStarting] = useState(false);

  const fetchEventData = useCallback(async () => {
    if (!eventId || !id) return;
    try {
      const eventData = await socialService.getClubEventDetails(Number(eventId));
      setEvent(eventData);
      setIsParticipating(!!eventData.is_participant);
      setParticipantsCount(eventData.participants_count || 0);

      const clubData = await socialService.getClubDetails(Number(id));
      setClubName(clubData.name);
      setIsOfficer(clubData.my_role === 'Officer');
    } catch (err) {
      console.error('Erreur de récupération :', err);
      useToastStore
        .getState()
        .addToast(
          t('social.club_event.fetch_error', "Impossible de récupérer l'événement."),
          'error',
        );
    }
  }, [id, eventId, t]);

  useEffect(() => {
    let isMounted = true;
    const load = async () => {
      if (isMounted) {
        await fetchEventData();
      }
    };
    load();
    return () => {
      isMounted = false;
    };
  }, [fetchEventData]);

  // Countdown timer logic
  useEffect(() => {
    if (!event) return;

    const timer = setInterval(() => {
      const difference = +new Date(event.event_date) - +new Date();
      if (difference <= 0) {
        setIsEventPast(true);
        clearInterval(timer);
      } else {
        setIsEventPast(false);
        setTimeLeft({
          days: Math.floor(difference / (1000 * 60 * 60 * 24)),
          hours: Math.floor((difference / (1000 * 60 * 60)) % 24),
          minutes: Math.floor((difference / 1000 / 60) % 60),
          seconds: Math.floor((difference / 1000) % 60),
        });
      }
    }, 1000);

    return () => clearInterval(timer);
  }, [event]);

  const handleStartEvent = async () => {
    if (!eventId || !id) return;
    setIsStarting(true);
    try {
      await socialService.triggerClubEvent(Number(id), Number(eventId));
      useToastStore
        .getState()
        .addToast(
          t('social.club_event.start_done', 'Les membres connectés ont été prévenus.'),
          'success',
        );
    } catch (err) {
      console.error('Erreur de lancement :', err);
      useToastStore
        .getState()
        .addToast(t('social.club_event.start_error', "Impossible de lancer l'événement."), 'error');
    } finally {
      setIsStarting(false);
    }
  };

  const handleToggleParticipation = async () => {
    if (!eventId) return;
    try {
      const response = await socialService.toggleEventParticipation(Number(eventId));
      setIsParticipating(response.status === 'joined');
      setParticipantsCount(response.participants_count);
      useToastStore
        .getState()
        .addToast(
          response.status === 'joined'
            ? t('social.club_event.registered_success', 'Votre inscription a été enregistrée !')
            : t(
                'social.club_event.unregistered_success',
                'Vous ne participez plus à cet événement.',
              ),
          response.status === 'joined' ? 'success' : 'info',
        );
    } catch (err) {
      const error = err as { error?: string; message?: string };
      useToastStore
        .getState()
        .addToast(
          error.error ||
            t('social.club_event.action_error', 'Action impossible. Êtes-vous membre du club ?'),
          'error',
        );
    }
  };

  const handleSendMessage = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newMessage.trim()) return;

    setChatMessages((prev) => [
      ...prev,
      {
        sender: t('social.club_event.me', 'Moi'),
        text: newMessage,
        time: new Date().toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }),
      },
    ]);
    setNewMessage('');
  };

  if (!event) {
    return (
      <div className="min-h-screen animate-pulse bg-surface-bg p-20 text-center font-black uppercase tracking-[0.3em] text-surface-text">
        {t('social.club_event.details_loading', "Chargement des détails de l'événement...")}
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-surface-bg px-6 py-12 pt-20 text-surface-text">
      <div className="mx-auto max-w-5xl space-y-8">
        {/* Back Link */}
        <Link
          to={`/clubs/${id}/`}
          className="inline-flex items-center gap-2 text-xs font-black uppercase tracking-widest text-surface-muted no-underline transition-colors hover:text-accent-ink"
        >
          <ChevronLeft className="w-4 h-4" />{' '}
          {t('social.club_event.back_to_club', 'Retour au club : {{name}}', { name: clubName })}
        </Link>

        {/* Hero Section */}
        <section className="relative flex flex-col items-start justify-between gap-8 overflow-hidden rounded-2xl border border-surface-text/10 bg-surface-card p-8 md:flex-row md:items-center md:p-12">
          <span
            className="font-manga pointer-events-none absolute -bottom-14 -right-4 text-[11rem] font-black italic leading-none text-accent-ink/[0.05]"
            aria-hidden
          >
            部
          </span>
          <div className="relative max-w-xl space-y-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-shu/25 bg-shu/10 px-3 py-1 text-[10px] font-black uppercase tracking-widest text-accent-ink">
              <Calendar className="w-3.5 h-3.5" />{' '}
              {t('social.club_event.event_badge', 'Événement du Club')}
            </div>
            <h1 className="font-manga text-4xl font-black uppercase italic leading-none tracking-tighter text-surface-text md:text-5xl">
              {event.title}
            </h1>
            <p className="text-sm font-medium leading-relaxed text-surface-muted">
              {event.description}
            </p>

            <div className="flex flex-wrap gap-4 text-xs font-bold uppercase tracking-wider text-surface-muted">
              <span className="flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-warning-ink" />
                {new Date(event.event_date).toLocaleDateString('fr-FR', {
                  day: 'numeric',
                  month: 'long',
                  year: 'numeric',
                  hour: '2-digit',
                  minute: '2-digit',
                })}
              </span>
              <span className="flex items-center gap-1.5">
                <MapPin className="w-4 h-4 text-accent-ink" />{' '}
                {t('social.club_event.voice_salon', "Salon Vocal de l'App")}
              </span>
              <span className="flex items-center gap-1.5">
                <Users className="w-4 h-4 text-warning-ink" />{' '}
                {t('social.club_event.registered_count', '{{count}} inscrits', {
                  count: participantsCount,
                })}
              </span>
            </div>
          </div>

          {/* Countdown / Status Box */}
          <div className="relative w-full space-y-4 rounded-2xl border border-surface-text/10 bg-surface-bg p-6 text-center md:w-80">
            {isEventPast ? (
              <div className="space-y-2">
                <span className="inline-flex items-center gap-1 rounded-full bg-shu/10 px-3 py-1 text-[10px] font-black uppercase tracking-widest text-accent-ink">
                  {t('social.club_event.past', 'Terminé')}
                </span>
                <p className="text-sm font-bold text-surface-muted">
                  {t('social.club_event.past_desc', 'Cet événement est passé.')}
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <span className="inline-flex items-center gap-1 rounded-full bg-kin/10 px-3 py-1 text-[10px] font-black uppercase tracking-widest text-warning-ink">
                  {t('social.club_event.upcoming', 'À venir')}
                </span>

                {/* Timer Grid */}
                <div className="grid grid-cols-4 gap-2">
                  <div className="rounded-xl border border-surface-text/10 bg-surface-card p-2.5">
                    <span className="font-manga block text-xl font-black italic text-warning-ink">
                      {timeLeft.days}
                    </span>
                    <span className="text-[8px] font-black uppercase text-surface-muted">
                      {t('social.club_event.days', 'Jours')}
                    </span>
                  </div>
                  <div className="rounded-xl border border-surface-text/10 bg-surface-card p-2.5">
                    <span className="font-manga block text-xl font-black italic text-warning-ink">
                      {timeLeft.hours}
                    </span>
                    <span className="text-[8px] font-black uppercase text-surface-muted">
                      {t('social.club_event.hours', 'Heures')}
                    </span>
                  </div>
                  <div className="rounded-xl border border-surface-text/10 bg-surface-card p-2.5">
                    <span className="font-manga block text-xl font-black italic text-warning-ink">
                      {timeLeft.minutes}
                    </span>
                    <span className="text-[8px] font-black uppercase text-surface-muted">
                      {t('social.club_event.min', 'Min')}
                    </span>
                  </div>
                  <div className="rounded-xl border border-surface-text/10 bg-surface-card p-2.5">
                    <span className="font-manga block text-xl font-black italic text-warning-ink">
                      {timeLeft.seconds}
                    </span>
                    <span className="text-[8px] font-black uppercase text-surface-muted">
                      {t('social.club_event.sec', 'Sec')}
                    </span>
                  </div>
                </div>

                <Button
                  onClick={handleToggleParticipation}
                  className={`flex w-full items-center justify-center gap-2 rounded-xl border-none py-4 font-manga font-black uppercase italic tracking-widest transition-colors cursor-pointer ${
                    isParticipating
                      ? '!bg-kin !text-on-accent hover:!bg-kin-dark'
                      : '!bg-shu !text-on-accent hover:!bg-shu-bright'
                  }`}
                >
                  {isParticipating ? (
                    <>
                      <CheckCircle className="w-4 h-4" />{' '}
                      {t('social.club_event.registered_badge', 'Inscrit(e) !')}
                    </>
                  ) : (
                    t('social.club_event.join_event', "Rejoindre l'événement")
                  )}
                </Button>
              </div>
            )}
            {isOfficer && (
              <Button
                onClick={handleStartEvent}
                disabled={isStarting}
                className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl border border-surface-text/15 !bg-surface-card py-3 font-manga font-black uppercase italic tracking-widest !text-surface-text transition-colors cursor-pointer hover:!bg-surface-text/5 disabled:opacity-60"
              >
                {isStarting
                  ? t('social.club_event.starting', 'Annonce en cours…')
                  : t('social.club_event.start_event', "Lancer l'événement")}
              </Button>
            )}
          </div>
        </section>

        {/* Dual Panel - Info & Discussion */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          {/* Left / Center Column: Chat & Discussion */}
          <div className="flex h-[500px] flex-col space-y-6 overflow-hidden rounded-2xl border border-surface-text/10 bg-surface-card p-6 md:col-span-2">
            <h3 className="flex items-center gap-2 border-b border-surface-text/10 pb-4 text-sm font-black uppercase tracking-wider text-surface-muted">
              {t('social.club_event.chat_title', "Fil de discussion de l'événement")}
            </h3>

            {/* Messages */}
            <div className="flex-1 space-y-4 overflow-y-auto pr-2">
              {chatMessages.map((msg, i) => (
                <div
                  key={i}
                  className={`flex max-w-[80%] flex-col space-y-1 ${
                    msg.sender === t('social.club_event.me', 'Moi')
                      ? 'ml-auto items-end'
                      : 'mr-auto items-start'
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] font-bold text-surface-muted">{msg.sender}</span>
                    <span className="text-[9px] text-surface-muted">{msg.time}</span>
                  </div>
                  <div
                    className={`rounded-2xl p-3.5 text-xs font-bold ${
                      msg.sender === t('social.club_event.me', 'Moi')
                        ? 'rounded-tr-none bg-shu text-on-accent'
                        : 'rounded-tl-none bg-surface-bg text-surface-text'
                    }`}
                  >
                    {msg.text}
                  </div>
                </div>
              ))}
            </div>

            {/* Input Form */}
            <form
              onSubmit={handleSendMessage}
              className="flex gap-2 border-t border-surface-text/10 pt-4"
            >
              <input
                type="text"
                aria-label={t('social.club_event.chat_aria', 'Votre message')}
                placeholder={t(
                  'social.club_event.chat_placeholder',
                  'Posez vos questions ou discutez du concept...',
                )}
                value={newMessage}
                onChange={(e) => setNewMessage(e.target.value)}
                className="flex-1 rounded-xl border border-surface-text/15 bg-surface-bg p-4 text-xs font-medium text-surface-text outline-none transition-colors placeholder:text-surface-muted focus:border-warning-ink"
              />
              <button
                type="submit"
                className="flex items-center justify-center rounded-xl border-none bg-shu p-4 text-on-accent transition-colors hover:bg-shu-bright cursor-pointer"
              >
                <Send className="w-4 h-4" />
              </button>
            </form>
          </div>

          {/* Right Column: Info & Status */}
          <div className="space-y-6 rounded-2xl border border-surface-text/10 bg-surface-card p-6">
            <h3 className="flex items-center gap-2 border-b border-surface-text/10 pb-4 text-sm font-black uppercase tracking-wider text-surface-muted">
              {t('social.club_event.ai_stats', "Statistiques de l'IA")}
            </h3>

            <div className="space-y-4">
              <div className="rounded-2xl border border-surface-text/10 bg-surface-bg p-4">
                <p className="mb-1 text-[10px] font-black uppercase tracking-widest text-surface-muted">
                  {t('social.club_event.expected_impact', 'Impact prévu')}
                </p>
                <p className="font-manga text-lg font-black italic text-warning-ink">+250 XP</p>
              </div>
              <div className="rounded-2xl border border-surface-text/10 bg-surface-bg p-4">
                <p className="mb-1 text-[10px] font-black uppercase tracking-widest text-surface-muted">
                  {t('social.club_event.vibe_detected', 'Vibe détectée')}
                </p>
                <p className="font-manga text-lg font-black italic text-accent-ink">
                  {t('social.club_event.vibe_value', 'Social / Débat')}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ClubEventPage;
