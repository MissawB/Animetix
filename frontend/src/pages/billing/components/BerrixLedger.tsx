import React from 'react';
import { useTranslation } from 'react-i18next';
import type { WalletTransaction } from '../../../features/billing/types/walletTypes';

/**
 * Le carnet (通帳) : l'historique réel des transactions, imprimé ligne à
 * ligne — date, libellé, montant en chiffres tabulaires. Les filtres sont des
 * liens, la pagination une phrase. Le type brut (`ad_passive`…) n'est jamais
 * affiché : il est traduit en ce que la ligne EST pour la personne.
 */

const quietButton =
  'inline-flex items-center justify-center rounded-[2px] border-2 border-surface-text px-4 py-2 font-manga text-sm font-black uppercase italic text-surface-text hover:bg-surface-text hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink disabled:cursor-not-allowed disabled:opacity-40';

export type LedgerDirection = 'all' | 'credit' | 'debit';

interface BerrixLedgerProps {
  history: WalletTransaction[];
  isLoading: boolean;
  isError: boolean;
  direction: LedgerDirection;
  setDirection: (d: LedgerDirection) => void;
  page: number;
  totalPages: number;
  setPage: (p: number) => void;
}

export const BerrixLedger: React.FC<BerrixLedgerProps> = ({
  history,
  isLoading,
  isError,
  direction,
  setDirection,
  page,
  totalPages,
  setPage,
}) => {
  const { t, i18n } = useTranslation();
  const dateFmt = new Intl.DateTimeFormat(i18n.language, {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
  const numberFmt = new Intl.NumberFormat(i18n.language, { signDisplay: 'always' });

  const typeLabel = (type: string): string => {
    switch (type) {
      case 'daily_grant':
        return t('billing.berrix.ledger.type_daily', 'Crédit du jour');
      case 'ad_passive':
        return t('billing.berrix.ledger.type_presence', 'Présence');
      case 'ad_active':
        return t('billing.berrix.ledger.type_active', 'Recharge (ancien mécanisme)');
      case 'ai_usage':
        return t('billing.berrix.ledger.type_ai', 'Usage de l’IA');
      case 'refund':
        return t('billing.berrix.ledger.type_refund', 'Remboursement');
      default:
        return type.replace(/_/g, ' ');
    }
  };

  const filters: { key: LedgerDirection; label: string }[] = [
    { key: 'all', label: t('billing.berrix.ledger.filter_all', 'Tout') },
    { key: 'credit', label: t('billing.berrix.ledger.filter_credit', 'Crédits') },
    { key: 'debit', label: t('billing.berrix.ledger.filter_debit', 'Débits') },
  ];

  return (
    <div>
      <p className="flex flex-wrap gap-x-5 gap-y-2 text-[15px]">
        {filters.map((f) => (
          <button
            key={f.key}
            type="button"
            aria-pressed={direction === f.key}
            onClick={() => {
              setDirection(f.key);
              setPage(1);
            }}
            className={
              direction === f.key
                ? 'font-semibold text-surface-text underline underline-offset-4 decoration-2'
                : 'text-accent-ink underline underline-offset-4 decoration-1 hover:text-surface-text'
            }
          >
            {f.label}
          </button>
        ))}
      </p>

      {isLoading ? (
        <p className="mt-5 text-[15px] text-surface-muted">
          {t('billing.berrix.ledger.loading', 'Lecture du carnet…')}
        </p>
      ) : isError ? (
        <p className="mt-5 text-[15px]">
          {t('billing.berrix.ledger.error', 'Le carnet n’a pas pu être lu. Rechargez la page.')}
        </p>
      ) : history.length === 0 ? (
        <p className="mt-5 text-[15px] text-surface-muted">
          {t('billing.berrix.ledger.empty', 'Aucune ligne pour l’instant.')}
        </p>
      ) : (
        <table className="mt-5 w-full max-w-3xl border-collapse text-[15px] leading-snug">
          <caption className="sr-only">
            {t('billing.berrix.ledger.caption', 'Vos transactions Berrix')}
          </caption>
          <tbody className="border-t-2 border-surface-text">
            {history.map((tx, i) => (
              <tr key={`${tx.date}-${i}`} className="border-b border-dotted border-surface-text/40">
                <td className="py-2.5 pr-4 align-top whitespace-nowrap text-surface-muted tabular-nums">
                  {dateFmt.format(new Date(tx.date))}
                </td>
                <td className="py-2.5 pr-4 align-top">
                  <span className="text-surface-text">{typeLabel(tx.type)}</span>
                  {tx.description && (
                    <span className="block text-[13px] text-surface-muted">{tx.description}</span>
                  )}
                </td>
                <td
                  className={`py-2.5 text-right align-top font-semibold tabular-nums ${
                    tx.amount < 0 ? 'text-accent-ink' : 'text-surface-text'
                  }`}
                >
                  {numberFmt.format(tx.amount)} Bx
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {totalPages > 1 && (
        <div className="mt-5 flex flex-wrap items-center gap-4 text-[15px]">
          <span className="text-surface-muted">
            {t('billing.berrix.ledger.page', 'page {{page}} sur {{total}}', {
              page,
              total: totalPages,
            })}
          </span>
          <button
            type="button"
            className={quietButton}
            disabled={page <= 1}
            onClick={() => setPage(Math.max(page - 1, 1))}
          >
            {t('billing.berrix.ledger.prev', 'Précédent')}
          </button>
          <button
            type="button"
            className={quietButton}
            disabled={page >= totalPages}
            onClick={() => setPage(Math.min(page + 1, totalPages))}
          >
            {t('billing.berrix.ledger.next', 'Suivant')}
          </button>
        </div>
      )}
    </div>
  );
};
