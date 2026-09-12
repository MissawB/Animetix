import { Route } from 'react-router-dom';
import { lazy } from 'react';

const LoginPage = lazy(() => import('../../../pages/auth/LoginPage'));
const RegisterPage = lazy(() => import('../../../pages/auth/RegisterPage'));
const AccountSettingsPage = lazy(() => import('../../../pages/auth/AccountSettingsPage'));
const AIUsagePage = lazy(() => import('../../../pages/auth/AIUsagePage'));
const AuthActionPage = lazy(() => import('../../../pages/auth/AuthActionPage'));

export const AuthRoutes = () => (
  <>
    <Route path="/auth/login/" element={<LoginPage />} />
    <Route path="/auth/register/" element={<RegisterPage />} />
    <Route path="/auth/settings/" element={<AccountSettingsPage />} />
    <Route path="/auth/usage/" element={<AIUsagePage />} />
    {/* Cible des liens des mails Firebase (réinitialisation, vérification) — à
        déclarer dans la console : Authentication › Templates › URL d'action. */}
    <Route path="/auth/action/" element={<AuthActionPage />} />
  </>
);
