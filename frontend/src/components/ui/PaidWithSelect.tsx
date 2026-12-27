import type { CreditCard } from '../../types';
import {
  EXPENSE_PAID_WITH_OPTIONS,
  PAYMENT_METHODS,
  expensePaidWithSelectValue,
} from '../../constants/expenseOptions';
import { formatLabel } from '../../utils/formatLabel';

export type PaidWithChange = {
  payment_method: string;
  card_last4: string | null;
  paid_by_resident?: boolean;
  paid_by_owner?: boolean;
};

export function PaidWithSelect({
  cards,
  paymentMethod,
  cardLast4,
  paidByResident = false,
  paidByOwner = false,
  onChange,
  showCardOption = true,
  expenseOptions = false,
}: {
  cards: CreditCard[];
  paymentMethod: string;
  cardLast4?: string | null;
  paidByResident?: boolean;
  paidByOwner?: boolean;
  onChange: (next: PaidWithChange) => void;
  showCardOption?: boolean;
  expenseOptions?: boolean;
}) {
  const activeCards = cards.filter((card) => card.is_active);
  const methodValue = expenseOptions
    ? expensePaidWithSelectValue(paymentMethod, paidByResident, paidByOwner)
    : paymentMethod === 'credit_card' && showCardOption
      ? 'credit_card'
      : paymentMethod || 'company_account';
  const extraMethods = PAYMENT_METHODS.filter(
    (method) =>
      method !== 'cash' &&
      method !== 'credit_card' &&
      method !== 'company_account' &&
      method !== 'check',
  );
  const knownCard =
    Boolean(cardLast4) &&
    (activeCards.some((card) => card.card_last4 === cardLast4) ||
      Boolean(cardLast4 && !activeCards.some((card) => card.card_last4 === cardLast4)));

  return (
    <div className="space-y-2">
      <select
        className="field"
        value={methodValue}
        onChange={(event) => {
          const next = event.target.value;
          if (next === 'credit_card') {
            const keep = knownCard ? cardLast4 ?? null : null;
            onChange({
              payment_method: 'credit_card',
              card_last4:
                keep ?? (activeCards.length === 1 ? activeCards[0].card_last4 : null),
              paid_by_resident: false,
              paid_by_owner: false,
            });
            return;
          }
          if (expenseOptions && next === 'he_she_paid') {
            onChange({
              payment_method: 'owner_personal',
              card_last4: null,
              paid_by_resident: true,
              paid_by_owner: false,
            });
            return;
          }
          if (expenseOptions && next === 'owner_paid') {
            onChange({
              payment_method: 'owner_personal',
              card_last4: null,
              paid_by_resident: false,
              paid_by_owner: true,
            });
            return;
          }
          onChange({
            payment_method: next,
            card_last4: null,
            paid_by_resident: false,
            paid_by_owner: false,
          });
        }}
      >
        {expenseOptions ? (
          <>
            {EXPENSE_PAID_WITH_OPTIONS.filter(
              (option) => showCardOption || option.value !== 'credit_card',
            ).map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
            {paidByOwner ? <option value="owner_paid">Owner paid</option> : null}
          </>
        ) : (
          <>
            <option value="company_account">{formatLabel('company_account')}</option>
            <option value="cash">Cash</option>
            {showCardOption ? <option value="credit_card">Credit card</option> : null}
            {extraMethods.map((method) => (
              <option key={method} value={method}>
                {formatLabel(method)}
              </option>
            ))}
          </>
        )}
      </select>
      {showCardOption && paymentMethod === 'credit_card' ? (
        <select
          className="field"
          required
          aria-label="Select a card"
          value={cardLast4 ?? ''}
          onChange={(event) =>
            onChange({
              payment_method: 'credit_card',
              card_last4: event.target.value || null,
              paid_by_resident: false,
              paid_by_owner: false,
            })
          }
        >
          <option value="">Select a card</option>
          {activeCards.map((card) => (
            <option key={card.id} value={card.card_last4}>
              {card.label}
            </option>
          ))}
          {cardLast4 && !activeCards.some((card) => card.card_last4 === cardLast4) ? (
            <option value={cardLast4}>Card ••{cardLast4}</option>
          ) : null}
        </select>
      ) : null}
    </div>
  );
}
