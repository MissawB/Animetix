import React from 'react';
import { useTranslation } from 'react-i18next';
import { Mail, MessageSquare, Clock } from 'lucide-react';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { Link } from 'react-router-dom';

const CONTACT_EMAIL = 'missaw.redfox@gmail.com';

/**
 * Page "Contact" — page publique requise (AdSense : moyen de contact visible).
 * Texte FR par défaut inline; traductions EN dans les fragments i18n (legal.*).
 */
const ContactPage: React.FC = () => {
  const { t } = useTranslation();

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-2xl mx-auto px-6 py-16">
          <header className="mb-10 text-center">
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-shu/25 bg-shu/10 text-accent-ink text-[10px] font-black uppercase tracking-[0.25em] mb-5">
              <MessageSquare className="w-4 h-4" /> {t('legal.contact.badge', 'Contact')}
            </div>
            <h1 className="text-4xl md:text-5xl font-black italic font-manga tracking-tighter uppercase mb-4 text-surface-text">
              {t('legal.contact.title', 'Contactez-nous')}
            </h1>
            <p className="text-base text-surface-muted font-bold leading-relaxed">
              {t(
                'legal.contact.intro',
                'Une question, un bug, une demande relative à vos données personnelles ou un partenariat ? Écrivez-nous, nous répondons à chaque message.',
              )}
            </p>
          </header>

          <section className="rounded-2xl border border-surface-text/10 bg-surface-card p-6 sm:p-8 space-y-6 text-center">
            <div className="w-14 h-14 mx-auto rounded-2xl bg-shu/10 text-accent-ink flex items-center justify-center">
              <Mail className="w-7 h-7" />
            </div>
            <div className="space-y-1">
              <p className="text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted">
                {t('legal.contact.email_label', 'Adresse e-mail')}
              </p>
              <a
                href={`mailto:${CONTACT_EMAIL}`}
                className="text-lg md:text-xl font-black text-warning-ink underline hover:text-accent-ink break-all"
              >
                {CONTACT_EMAIL}
              </a>
            </div>

            <a
              href={`mailto:${CONTACT_EMAIL}`}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-shu px-8 py-4 font-manga text-base font-black uppercase italic text-on-accent no-underline transition-colors hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
            >
              {t('legal.contact.cta', 'Envoyer un e-mail')}
            </a>

            <p className="text-xs text-surface-muted font-bold inline-flex items-center justify-center gap-2 pt-2">
              <Clock className="w-3.5 h-3.5" />
              {t('legal.contact.response', 'Délai de réponse habituel : sous 48 heures.')}
            </p>
          </section>

          <p className="text-center text-xs text-surface-muted font-bold mt-6">
            {t('legal.contact.privacy_note', 'Vos échanges sont traités conformément à notre')}{' '}
            <Link to="/privacy/" className="text-warning-ink underline hover:text-accent-ink">
              {t('nav.privacy', 'Politique de confidentialité')}
            </Link>
            .
          </p>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default ContactPage;
