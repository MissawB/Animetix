import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { LabWait } from '../components/shared/LabKit';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (_k: string, fallback: string, opts?: Record<string, string>) =>
      opts ? fallback.replace('{{time}}', opts.time) : fallback,
  }),
}));

describe('LabWait', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('ne rend rien quand rien ne tourne', () => {
    const { container } = render(<LabWait active={false} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('compte le temps qui passe, puis explique passé la minute', () => {
    render(<LabWait active />);
    act(() => {
      vi.advanceTimersByTime(5_000);
    });
    expect(screen.getByText('En cours depuis 0:05')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('');

    act(() => {
      vi.advanceTimersByTime(60_000);
    });
    expect(screen.getByText('En cours depuis 1:05')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(/Rien n'est débité/);
  });

  it("repart de zéro à l'appel suivant", () => {
    const { rerender } = render(<LabWait active />);
    act(() => {
      vi.advanceTimersByTime(30_000);
    });
    rerender(<LabWait active={false} />);
    rerender(<LabWait active />);
    act(() => {
      vi.advanceTimersByTime(2_000);
    });
    expect(screen.getByText('En cours depuis 0:02')).toBeInTheDocument();
  });
});
