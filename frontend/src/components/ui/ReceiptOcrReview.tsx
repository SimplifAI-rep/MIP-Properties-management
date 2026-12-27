import { useMemo, useState } from 'react';
import type { ReceiptOcrResult } from '../../types';

export type OcrFieldKey =
  | 'property'
  | 'transaction_date'
  | 'amount'
  | 'invoice_number'
  | 'notes'
  | 'vendor_name'
  | 'category'
  | 'source'
  | 'payment_method';

export type OcrCurrentValues = Partial<Record<OcrFieldKey, string>>;

const FIELD_LABELS: Record<OcrFieldKey, string> = {
  property: 'Property / owner',
  transaction_date: 'Date',
  amount: 'Amount',
  invoice_number: 'Invoice number',
  notes: 'Notes',
  vendor_name: 'Company',
  category: 'Section',
  source: 'Source',
  payment_method: 'Paid with',
};

function ocrValue(result: ReceiptOcrResult, key: OcrFieldKey): string {
  if (key === 'property') {
    if (!result.property_id) return '';
    return [result.property_name, result.owner_name].filter(Boolean).join(' · ');
  }
  const raw = result[key];
  return raw == null ? '' : String(raw);
}

export function ReceiptOcrReview({
  result,
  current,
  fields,
  busy,
  onApply,
  onSkip,
}: {
  result: ReceiptOcrResult;
  current: OcrCurrentValues;
  fields: OcrFieldKey[];
  busy?: boolean;
  onApply: (selected: OcrFieldKey[]) => void;
  onSkip: () => void;
}) {
  const rows = useMemo(
    () =>
      fields.map((key) => {
        const extracted = ocrValue(result, key);
        const existing = (current[key] ?? '').trim();
        return {
          key,
          extracted,
          existing,
          checked: Boolean(extracted) && !existing,
        };
      }),
    [fields, result, current],
  );
  const [selected, setSelected] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(rows.map((row) => [row.key, row.checked])),
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Confirm receipt fields"
        className="panel-padded max-h-[90vh] w-full max-w-2xl space-y-4 overflow-y-auto shadow-lg"
      >
        <div>
          <h3 className="section-title">Confirm receipt fields</h3>
          <p className="page-desc">
            Review the values read from the receipt. Nothing is saved until you apply the checked
            fields and then save the transaction.
          </p>
          {result.message ? <p className="mt-2 text-sm text-amber-700 dark:text-amber-300">{result.message}</p> : null}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-700">
                <th className="py-2 pr-2">Use</th>
                <th className="py-2 pr-2">Field</th>
                <th className="py-2 pr-2">From receipt</th>
                <th className="py-2">Current</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key} className="border-b border-slate-100 dark:border-slate-800">
                  <td className="py-2 pr-2">
                    <input
                      type="checkbox"
                      checked={Boolean(selected[row.key])}
                      disabled={!row.extracted}
                      onChange={(event) =>
                        setSelected((prev) => ({ ...prev, [row.key]: event.target.checked }))
                      }
                    />
                  </td>
                  <td className="py-2 pr-2">{FIELD_LABELS[row.key]}</td>
                  <td className="py-2 pr-2">{row.extracted || '—'}</td>
                  <td className="py-2">{row.existing || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="btn-primary"
            disabled={busy}
            onClick={() =>
              onApply(rows.filter((row) => selected[row.key] && row.extracted).map((row) => row.key))
            }
          >
            Apply checked fields
          </button>
          <button type="button" className="btn-secondary" disabled={busy} onClick={onSkip}>
            Keep current fields
          </button>
        </div>
      </div>
    </div>
  );
}

export function isReceiptFile(file: File): boolean {
  const name = file.name.toLowerCase();
  return (
    file.type.startsWith('image/') ||
    file.type === 'application/pdf' ||
    name.endsWith('.pdf') ||
    name.endsWith('.png') ||
    name.endsWith('.jpg') ||
    name.endsWith('.jpeg') ||
    name.endsWith('.webp')
  );
}
