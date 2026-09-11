import React from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { AnimatedPage } from '../../components/ui/AnimatedPage';

const CONTACT_EMAIL = 'missaw.redfox@gmail.com';

/**
 * Politique de confidentialité — page publique requise (AdSense + RGPD).
 * Texte FR par défaut inline ; traductions EN dans `public/locales` (legal.privacy.*).
 *
 * La page est écrite comme le registre des traitements que le RGPD impose
 * (art. 30), en langage clair : un tableau — quelle donnée, pourquoi, combien
 * de temps, qui la voit — puis trois rubriques courtes. Chaque ligne du
 * registre correspond à quelque chose que le code fait vraiment : Firebase pour
 * la connexion, Sentry pour les plantages, Funding Choices pour le
 * consentement, les journaux Cloud Run pour l'IP. Pas de « mesure d'audience »
 * (aucun outil d'analytics n'est chargé) ni de « fournisseurs d'inférence »
 * (les modèles tournent sur les serveurs du site).
 */
const PrivacyPolicyPage: React.FC = () => {
  const { t } = useTranslation();

  const columns = [
    t('legal.privacy.register.col_what', 'Donnée'),
    t('legal.privacy.register.col_why', 'Pourquoi'),
    t('legal.privacy.register.col_kept', 'Gardée'),
    t('legal.privacy.register.col_who', 'Qui la voit'),
  ];

  const rows: { key: string; cells: [string, string, string, string] }[] = [
    {
      key: 'email',
      cells: [
        t('legal.privacy.register.rows.email.what', 'Adresse e-mail et identifiant de connexion'),
        t(
          'legal.privacy.register.rows.email.why',
          'Créer votre compte et vous y reconnecter (Google ou Firebase).',
        ),
        t('legal.privacy.register.rows.email.kept', 'Tant que le compte existe'),
        t('legal.privacy.register.rows.email.who', 'Vous, et Firebase pour la connexion'),
      ],
    },
    {
      key: 'profile',
      cells: [
        t('legal.privacy.register.rows.profile.what', 'Pseudo, niveau, scores'),
        t('legal.privacy.register.rows.profile.why', 'Classement, défi du jour, profil public.'),
        t('legal.privacy.register.rows.profile.kept', 'Tant que le compte existe'),
        t('legal.privacy.register.rows.profile.who', 'Tout le monde'),
      ],
    },
    {
      key: 'berrix',
      cells: [
        t('legal.privacy.register.rows.berrix.what', 'Solde de Berrix et parties jouées'),
        t('legal.privacy.register.rows.berrix.why', 'Faire tourner les jeux et les ateliers IA.'),
        t('legal.privacy.register.rows.berrix.kept', 'Tant que le compte existe'),
        t('legal.privacy.register.rows.berrix.who', 'Vous'),
      ],
    },
    {
      key: 'creations',
      cells: [
        t(
          'legal.privacy.register.rows.creations.what',
          'Créations des Labs (images, sons, textes)',
        ),
        t('legal.privacy.register.rows.creations.why', 'Vous les rendre quand vous revenez.'),
        t('legal.privacy.register.rows.creations.kept', 'Tant que le compte existe'),
        t('legal.privacy.register.rows.creations.who', 'Vous ; tout le monde si vous les publiez'),
      ],
    },
    {
      key: 'ip',
      cells: [
        t('legal.privacy.register.rows.ip.what', 'Adresse IP et type d’appareil'),
        t('legal.privacy.register.rows.ip.why', 'Sécurité et limitation de débit.'),
        t('legal.privacy.register.rows.ip.kept', '30 jours, dans les journaux du serveur'),
        t('legal.privacy.register.rows.ip.who', 'L’auteur du site'),
      ],
    },
    {
      key: 'crashes',
      cells: [
        t('legal.privacy.register.rows.crashes.what', 'Rapports de plantage'),
        t('legal.privacy.register.rows.crashes.why', 'Corriger les bugs (Sentry).'),
        t('legal.privacy.register.rows.crashes.kept', '90 jours'),
        t('legal.privacy.register.rows.crashes.who', 'L’auteur du site, Sentry'),
      ],
    },
    {
      key: 'ads',
      cells: [
        t('legal.privacy.register.rows.ads.what', 'Cookies publicitaires'),
        t(
          'legal.privacy.register.rows.ads.why',
          'Afficher des annonces, seulement avec votre consentement.',
        ),
        t('legal.privacy.register.rows.ads.kept', 'Durées fixées par Google'),
        t('legal.privacy.register.rows.ads.who', 'Google et ses partenaires'),
      ],
    },
  ];

  const sectionTitle =
    'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
  const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
  const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-12">
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                密
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t('legal.privacy.title', 'Ce que le site garde de vous, et pourquoi.')}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'legal.privacy.intro',
                'Cette page dit quelles données Animetix conserve, à quoi elles servent, combien de temps elles restent et qui peut les voir. Elle vaut politique de confidentialité au sens du RGPD.',
              )}
            </p>
            <p className="mt-3 text-[15px] text-surface-muted">
              {t('legal.privacy.updated', 'Mise à jour le 11 septembre 2026.')}
            </p>
          </header>

          {/* Le registre. Un <table> réel (lecteurs d'écran), qui se replie en
              blocs sous `md` : les en-têtes de colonne disparaissent et chaque
              cellule porte son libellé. `role="table"` est gardé explicite parce que
              `display:block` fait perdre à un tableau sa sémantique implicite. */}
          <table
            role="table"
            className="block md:table w-full border-collapse text-[14px] leading-snug"
          >
            <caption className="sr-only">
              {t(
                'legal.privacy.register.caption',
                'Registre des données conservées : donnée, pourquoi, durée, qui la voit',
              )}
            </caption>
            <thead className="hidden md:table-header-group">
              <tr>
                {columns.map((col) => (
                  <th
                    key={col}

                    scope="col"
                    className="text-left align-bottom pb-3 pr-6 font-manga font-black italic uppercase tracking-tight text-base text-surface-text border-b-2 border-surface-text"
                  >
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="block md:table-row-group border-t-2 border-surface-text md:border-t-0">
              {rows.map((row) => (
                <tr
                  key={row.key}

                  className="block md:table-row border-b border-dotted border-surface-text/40 py-4 md:py-0"
                >
                  {row.cells.map((cell, i) => (
                    <td
                      key={columns[i]}

                      className={`block md:table-cell align-top md:py-4 md:pr-6 ${
                        i === 0
                          ? 'font-semibold text-surface-text md:w-[26%]'
                          : 'mt-1 md:mt-0 text-surface-text'
                      }`}
                    >
                      {i > 0 && (
                        <span className="md:hidden text-surface-muted">{columns[i]} : </span>
                      )}
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>

          <div className="mt-16 space-y-14">
            <section aria-labelledby="privacy-ads">
              <h2 id="privacy-ads" className={sectionTitle}>
                {t('legal.privacy.ads.heading', 'Publicité et consentement')}
              </h2>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'legal.privacy.ads.p1',
                  'Le site affiche des annonces Google AdSense. Dans l’Espace économique européen et au Royaume-Uni, aucun cookie publicitaire n’est déposé avant votre réponse au bandeau de consentement : par défaut, tout est refusé.',
                )}
              </p>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'legal.privacy.ads.p2_lead',
                  'Vous pouvez changer d’avis à tout moment : « Gérer mon consentement », dans les réglages du site, rouvre le bandeau. Pour la publicité personnalisée chez Google, passez par',
                )}{' '}
                <a href="https://adssettings.google.com/" className={inlineLink} rel="noreferrer">
                  {t('legal.privacy.ads.google_settings', 'les paramètres des annonces Google')}
                </a>
                {t('legal.privacy.ads.p2_mid', ' ; pour les cookies des autres régies, par')}{' '}
                <a
                  href="https://www.aboutads.info/choices/"
                  className={inlineLink}
                  rel="noreferrer"
                >
                  aboutads.info
                </a>
                .
              </p>
            </section>

            <section aria-labelledby="privacy-hosting">
              <h2 id="privacy-hosting" className={sectionTitle}>
                {t('legal.privacy.hosting.heading', 'Où vivent les données')}
              </h2>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'legal.privacy.hosting.p1',
                  'Le site tourne sur Google Cloud ; sa base de données est hébergée par Neon, à Francfort, dans l’Union européenne. La connexion passe par Firebase (Google), les rapports de plantage par Sentry.',
                )}
              </p>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'legal.privacy.hosting.p2',
                  'Les modèles d’IA tournent sur les serveurs du site : vos parties et vos créations ne sont envoyées à aucun fournisseur d’IA extérieur. Rien n’est vendu à personne.',
                )}
              </p>
            </section>

            <section aria-labelledby="privacy-rights">
              <h2 id="privacy-rights" className={sectionTitle}>
                {t('legal.privacy.rights.heading', 'Vos droits')}
              </h2>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'legal.privacy.rights.p1',
                  'Vous pouvez demander l’accès à vos données, leur correction, leur effacement, leur portabilité, ou vous opposer à un traitement. Le compte et tout ce qui y est rattaché sont supprimés sur demande.',
                )}
              </p>
              <p className={`mt-4 ${prose}`}>
                {t('legal.privacy.rights.contact_lead', 'Pour cela, écrivez sur')}{' '}
                <Link to="/contact/" className={inlineLink}>
                  {t('legal.privacy.rights.contact_link', 'la page contact')}
                </Link>
                {t(
                  'legal.privacy.rights.contact_end',
                  ' ou à l’adresse ci-dessous. Si la réponse ne vous convient pas, vous pouvez saisir',
                )}{' '}
                <a href="https://www.cnil.fr/" className={inlineLink} rel="noreferrer">
                  {t('legal.privacy.rights.cnil', 'la CNIL')}
                </a>
                .
              </p>
            </section>

            <section aria-labelledby="privacy-contact">
              <h2 id="privacy-contact" className={sectionTitle}>
                {t('legal.privacy.contact.heading', 'Contact')}
              </h2>
              <p className={`mt-4 ${prose}`}>
                {t('legal.privacy.contact.lead', 'Responsable du traitement : l’auteur du site,')}{' '}
                <a href={`mailto:${CONTACT_EMAIL}`} className={inlineLink}>
                  {CONTACT_EMAIL}
                </a>
                .
              </p>
            </section>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default PrivacyPolicyPage;
