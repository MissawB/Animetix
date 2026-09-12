import { Route } from 'react-router-dom';
import { lazy } from 'react';

// Une seule page pour les Berrix ; /sponsors/ a été retiré (410 côté serveur).
const BerrixPage = lazy(() => import('../../../pages/billing/BerrixPage'));

export const BillingRoutes = () => (
  <>
    <Route path="/pricing/" element={<BerrixPage />} />
    <Route path="/power-station/" element={<BerrixPage />} />
  </>
);
