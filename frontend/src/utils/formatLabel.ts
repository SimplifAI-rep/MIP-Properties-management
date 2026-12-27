/** Shared display helpers for enum-like snake_case values. */

export function formatLabel(value: string): string {
  return value.replace(/_/g, ' ');
}

/** User-facing AI/report column names. Internal API keys stay deposit_*. */
export function formatResultColumnLabel(column: string): string {
  return formatLabel(column)
    .replace(/\bdeposits\b/gi, 'advances')
    .replace(/\bdeposit\b/gi, 'advance');
}

export function formatResultCellValue(column: string, value: string): string {
  if (column === 'kind' && value === 'deposit') return 'Advance';
  if (column === 'kind' && value === 'expense') return 'Expense';
  return value;
}
