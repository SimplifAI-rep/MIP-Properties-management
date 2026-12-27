/** Shared expense option lists used by Transactions, Upload, and Alerts. */

export const EXPENSE_CATEGORIES = [
  'maintenance',
  'tax',
  'insurance',
  'utilities',
  'management_fee',
  'other',
] as const;

/** Common Method values — Excel uses free text; these cover manual entry. */
export const PAYMENT_METHODS = [
  'bank_direct_debit',
  'credit_card',
  'bank_transfer',
  'owner_personal',
  'company_account',
  'cash',
  'check',
] as const;

/** Paid with choices on the expense create/edit forms. */
export const EXPENSE_PAID_WITH_OPTIONS = [
  { value: 'company_account', label: 'Leumi account' },
  { value: 'credit_card', label: 'Credit card' },
  { value: 'he_she_paid', label: 'He/She paid' },
  { value: 'cash', label: 'Cash' },
  { value: 'check', label: 'Check' },
] as const;

export function expensePaidWithSelectValue(
  paymentMethod: string,
  paidByResident?: boolean,
  paidByOwner?: boolean,
): string {
  if (paidByResident) return 'he_she_paid';
  if (paidByOwner) return 'owner_paid';
  if (paymentMethod === 'credit_card') return 'credit_card';
  if (paymentMethod === 'cash') return 'cash';
  if (paymentMethod === 'check') return 'check';
  if (paymentMethod === 'owner_personal' || paymentMethod === 'he_she_paid') {
    return 'he_she_paid';
  }
  return 'company_account';
}

export const EXPENSE_SOURCES = [
  'standing_order',
  'credit_card',
  'manual_owner',
  'manual_company',
  'management_ledger',
  'bank_statement',
] as const;

/** Soft suggestions for Section (Excel free-text); users can type anything. */
export const SECTION_SUGGESTIONS = [
  'Cleaning',
  'Maintenance',
  'Utilities',
  'Insurance',
  'Tax',
  'Management fee',
  'Other',
] as const;
