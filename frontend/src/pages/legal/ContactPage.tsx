import React from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { AnimatedPage } from '../../components/ui/AnimatedPage';

const CONTACT_EMAIL = 'missaw.redfox@gmail.com';

/**
 * Page "Contact" — page publique requise (AdSense : moyen de contact visible).
 * Texte FR par défaut inline ; traductions EN dans `public/locales` (legal.contact.*).
 *
 * La page du courrier des lecteurs : l'adresse est le héros — composée à la
 * taille d'un titre, elle est le seul lien mailto (l'ancien bouton « Envoyer
 * un e-mail » doublait la même action). Le reste aiguille : les comptes ont
 * une page Support avec des tickets répondus à la main (décision du
 * 2026-09-10, `api/social/support.py`), les autres écrivent.
 */
const ContactPage: React.FC = () => {
  const { t } = useTranslation();

  const routes: { key: string; what: string; where: React.ReactNode }[] = [
    {
      key: 'bug',
      what: t('legal.contact.routes.bug.what', 'Un bug ou une question sur un jeu'),
      where: (
        <>
          <Link to="/support/" className={inlineLink}>
            {t('legal.contact.routes.bug.support', 'la page Support')}
          </Link>
          {t('legal.contact.routes.bug.rest', ' si vous avez un compte, sinon l’e-mail')}
        </>
      ),
    },
    {
      key: 'data',
      what: t('legal.contact.routes.data.what', 'Vos données personnelles'),
      where: t('legal.contact.routes.data.where', 'l’e-mail, avec le pseudo du compte'),
    },
    {
      key: 'press',
      what: t('legal.contact.routes.press.what', 'Presse, partenariat, droits'),
      where: t('legal.contact.routes.press.where', 'l’e-mail'),
    },
  ];

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header>
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                便
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-3xl md:text-4xl leading-[0.95] max-w-[22ch] text-surface-text">
                {t('legal.contact.title', 'Une question, un bug, une idée : écrivez.')}
              </h1>
            </div>

            {/* L'adresse-héros. `clamp` plutôt que des paliers : elle doit
                tenir sur une ligne dès 400 px sans jamais casser au milieu. */}
            <h2 className="mt-10 md:mt-14 font-manga font-black italic tracking-tighter leading-none text-[clamp(1.4rem,5.4vw,3.6rem)]">
              <a
                href={`mailto:${CONTACT_EMAIL}`}
                className="text-accent-ink no-underline hover:underline focus-visible:underline decoration-[0.06em] underline-offset-[0.12em] break-all"
              >
                {CONTACT_EMAIL}
              </a>
            </h2>
            <p
              className={`mt-5 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t('legal.contact.response', 'Réponse à la main, en général sous 48 heures.')}
            </p>
          </header>

          <div className="mt-16 space-y-14">
            <section aria-labelledby="contact-routes">
              <h2 id="contact-routes" className={sectionTitle}>
                {t('legal.contact.routes.heading', 'Selon ce que vous avez à dire')}
              </h2>
              <dl className="mt-6 max-w-3xl text-[15px] leading-snug">
                {routes.map((route) => (
                  <div
                    key={route.key}
                    className="sm:grid sm:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)] sm:gap-x-6 border-b border-dotted border-surface-text/40 py-3.5"
                  >
                    <dt className="font-semibold text-surface-text">{route.what}</dt>
                    <dd className="mt-1 sm:mt-0 text-surface-text">{route.where}</dd>
                  </div>
                ))}
              </dl>
            </section>

            <section aria-labelledby="contact-useful">
              <h2 id="contact-useful" className={sectionTitle}>
                {t('legal.contact.useful.heading', 'Pour une réponse utile')}
              </h2>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'legal.contact.useful.body',
                  'Dites la page où vous étiez, ce que vous avez fait et ce que vous attendiez. Une capture d’écran vaut dix lignes.',
                )}
              </p>
            </section>

            <p className={`${prose} text-[15px] text-surface-muted`}>
              {t(
                'legal.contact.privacy_note',
                'Vos messages sont gardés le temps d’y répondre ; le reste est dans',
              )}{' '}
              <Link to="/privacy/" className={inlineLink}>
                {t('legal.contact.privacy_link', 'la politique de confidentialité')}
              </Link>
              .
            </p>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';

export default ContactPage;
