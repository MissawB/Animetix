import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import fr from '../../../../public/locales/fr/translation.json';
import en from '../../../../public/locales/en/translation.json';
import CompanionOverlay from '../CompanionOverlay';
import { useCompanionStore } from '../companionStore';
import { MENTOR_IDS } from '../mentors';

const renderWidget = () =>
  render(
    <MemoryRouter>
      <CompanionOverlay />
    </MemoryRouter>,
  );

const reset = (patch: Partial<ReturnType<typeof useCompanionStore.getState>> = {}) =>
  useCompanionStore.setState({
    activeMentor: 'sensei',
    customPersona: '',
    isOpen: false,
    history: [],
    isLoading: false,
    error: null,
    ...patch,
  });

describe('le mentor flottant', () => {
  beforeEach(() => reset());

  it('nomme le mentor actif, plus un « Ask Sensei! » en dur', () => {
    reset({ activeMentor: 'tsundere' });
    renderWidget();
    expect(screen.getByRole('button', { name: 'Demander à Tsundere-chan' })).toBeInTheDocument();
    expect(screen.queryByText(/Ask Sensei/)).not.toBeInTheDocument();
  });

  it('propose les neuf mentors du backend, et pas « yandere »', () => {
    reset({ isOpen: true });
    renderWidget();
    const select = screen.getByRole('combobox', { name: /changer de mentor/i });
    const options = within(select)
      .getAllByRole('option')
      .map((o) => (o as HTMLOptionElement).value);
    expect(options).toEqual([...MENTOR_IDS]);
    expect(options).not.toContain('yandere');

    fireEvent.change(select, { target: { value: 'genki' } });
    expect(useCompanionStore.getState().activeMentor).toBe('genki');
    expect(screen.getByRole('heading', { name: 'Genki' })).toBeInTheDocument();
  });

  it("dit l'erreur au lieu de la taire", () => {
    reset({ isOpen: true, error: 'Solde de Bx insuffisant.' });
    renderWidget();
    expect(screen.getByRole('alert')).toHaveTextContent('Solde de Bx insuffisant.');
  });

  it('annonce que le mentor réfléchit, sous son nom', () => {
    reset({ isOpen: true, isLoading: true, activeMentor: 'kuudere' });
    renderWidget();
    expect(screen.getByRole('status')).toHaveTextContent('Kuudere-san réfléchit…');
  });

  it('« Personnalisé » sans personnalité renvoie vers le Nexus Companion', () => {
    reset({ isOpen: true, activeMentor: 'custom', customPersona: '' });
    renderWidget();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'La définir dans le Nexus Companion' }),
    ).toBeInTheDocument();
  });
});

describe('les traductions du mentor', () => {
  type Locale = { companion: Record<string, unknown> & { mentors: Record<string, unknown> } };
  const locales = { fr: fr as unknown as Locale, en: en as unknown as Locale };

  it("l'étiquette suit la langue de l'interface", () => {
    expect(locales.fr.companion.ask).toBe('Demander à {{name}}');
    expect(locales.en.companion.ask).toBe('Ask {{name}}');
  });

  it.each(['fr', 'en'] as const)('chaque mentor a un nom et une description en %s', (lang) => {
    for (const id of MENTOR_IDS) {
      const m = locales[lang].companion.mentors[id] as { name?: string; desc?: string };
      expect(m?.name, `${lang}.${id}.name`).toBeTruthy();
      expect(m?.desc, `${lang}.${id}.desc`).toBeTruthy();
    }
  });
});
