import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ApiCreativeFusion } from '../../../features/social/types/profileTypes';
import { ProfileSectionTitle } from './ProfileSectionTitle';

interface ProfileFusionsCardProps {
  topFusions?: ApiCreativeFusion[];
  collectionCount?: number;
}

export const ProfileFusionsCard: React.FC<ProfileFusionsCardProps> = ({
  topFusions,
  collectionCount,
}) => {
  const { t } = useTranslation();
  const items = topFusions ?? [];

  return (
    <section aria-labelledby="profile-fusions">
      <ProfileSectionTitle
        id="profile-fusions"
        title={t('social.profile.favorite_fusions', 'Fusions favorites')}
        count={collectionCount}
      />
      {items.length > 0 ? (
        <ul className="grid grid-cols-2 gap-3">
          {items.map((fusion: ApiCreativeFusion, i: number) => (
            <li
              key={i}
              className="relative aspect-video overflow-hidden rounded-lg border border-surface-text/10 bg-surface-bg"
            >
              <img
                src={fusion.image_url ?? undefined}
                className="h-full w-full object-cover"
                alt=""
                loading="lazy"
                decoding="async"
              />
              {/* Voile d'encre de nuit sous la légende : le crème reste lisible
                  quelle que soit l'image, dans les deux éditions. */}
              <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-[#0B0C10] to-transparent px-3 pb-2.5 pt-8">
                <p className="truncate text-xs font-semibold text-anime-dark-text">
                  {fusion.title_a} x {fusion.title_b}
                </p>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="py-6 text-sm text-surface-muted">
          {t(
            'social.profile.empty_collection',
            'Aucune fusion pour l’instant — la Fusion créative en crée depuis deux œuvres.',
          )}
        </p>
      )}
      <Link
        to="/social/collection/"
        className="mt-5 inline-block text-sm font-semibold text-accent-ink underline-offset-4 hover:underline"
      >
        {t('social.profile.go_collection', 'Voir la collection')}
      </Link>
    </section>
  );
};
