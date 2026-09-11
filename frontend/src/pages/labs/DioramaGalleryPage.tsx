import React from 'react';
import { useTranslation } from 'react-i18next';
import { Box, ArrowLeft } from 'lucide-react';
import { Link } from 'react-router-dom';
import { LabPage, LabHeader, LabEmpty, LabGuide, LAB_BTN_GHOST } from './components/shared/LabKit';

/**
 * Galerie des dioramas — état « bientôt ».
 *
 * Aucune persistance n'existe pour les reconstructions du Spatial Lab : rien
 * ne peut remplir cette page. Jusqu'au 2026-09-11 elle affichait trois
 * dioramas codés en dur (vignettes Unsplash, boutons supprimer/partager
 * inertes) sous un lien « VOIR MA GALERIE 3D ». On dit désormais pourquoi
 * elle est vide, au lieu de faire semblant — même motif que le Visual Nexus.
 */
const DioramaGalleryPage: React.FC = () => {
  const { t } = useTranslation();

  return (
    <LabPage>
      <Link
        to="/lab/spatial/"
        className="group relative z-10 mb-6 inline-flex items-center gap-2 text-[10px] font-black uppercase tracking-widest text-surface-muted no-underline transition-colors hover:text-surface-text"
      >
        <ArrowLeft
          className="h-3 w-3 transition-transform group-hover:-translate-x-1"
          aria-hidden="true"
        />
        {t('labs.diorama.back_to_spatial', 'Retour au Lab Spatial')}
      </Link>

      <LabHeader
        code="Protocole · Diorama"
        title={t('labs.diorama.gallery_title_part1', 'Galerie des')}
        accent={t('labs.diorama.gallery_title_part2', 'Dioramas')}
        lede={t(
          'labs.diorama.subtitle',
          'Visualisez vos reconstructions volumétriques 3D générées par IA',
        )}
      />

      <div className="space-y-8">
        <LabEmpty
          icon={<Box className="h-20 w-20" aria-hidden="true" />}
          title={t('labs.diorama.coming_soon_title', 'Galerie — bientôt')}
          hint={t(
            'labs.diorama.coming_soon_desc',
            "Les reconstructions générées dans le Lab Spatial ne sont pas encore conservées : la galerie s'activera dès qu'elles le seront. En attendant, chaque génération s'affiche dans le Lab Spatial, le temps de la session.",
          )}
        />
        <div className="flex justify-center">
          <Link to="/lab/spatial/" className={`${LAB_BTN_GHOST} no-underline`}>
            {t('labs.diorama.btn_go_spatial', 'Générer une reconstruction')}
          </Link>
        </div>
      </div>

      <LabGuide
        steps={[
          {
            title: 'Génère au Lab Spatial',
            body: "Une reconstruction se fabrique dans le Nexus spatial, à partir d'une image : c'est là que le modèle 3D est produit et affiché, en visionneuse 3D.",
          },
          {
            title: 'La galerie viendra ensuite',
            body: "Cette page listera les reconstructions conservées — titre, type de splatting, densité de points — quand une persistance existera. Aujourd'hui, rien n'est gardé après la génération.",
          },
        ]}
        note="Chaque diorama est une reconstruction volumétrique générée par IA (Gaussian Splatting). Le nombre de points mesure la densité de la scène : plus il est élevé, plus la géométrie est fine — et plus le fichier exporté est lourd."
      />
    </LabPage>
  );
};

export default DioramaGalleryPage;
