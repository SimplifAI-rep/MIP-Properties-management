import type { ReactNode } from 'react';
import { useState } from 'react';
import { api } from '../api/client';
import { useFeedback } from '../context/FeedbackContext';
import { formatCurrency, formatDate } from './ui/States';
import { FilePreviewModal, isPreviewableFile } from './ui/FilePreviewModal';
import { Tooltip } from './ui/Tooltip';
import type { Transaction } from '../types';
import {
  formatTransactionFeedback,
  isExpenseRefund,
  isUploadReceiptRef,
  transactionAmountParts,
  transactionRowClassName,
  type TransactionSortDir,
  type TransactionSortKey,
} from '../utils/transactionView';

function TransactionAmountText({ row }: { row: Transaction }) {
  const parts = transactionAmountParts(row);
  return (
    <>
      {parts.prefix}
      {formatCurrency(parts.absolute, row.currency)}
    </>
  );
}

export function TransactionTypeBadges({
  row,
  reviewMarker,
}: {
  row: Transaction;
  reviewMarker?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-1">
      {row.needs_review ? reviewMarker : null}
      <span className={row.kind === 'deposit' ? 'badge-deposit' : 'badge-expense'}>
        {row.kind === 'deposit' ? 'Advance' : 'Expense'}
      </span>
      {row.paid_by_resident ? (
        <Tooltip content="Excel He/She paid — excluded from company float." hideHint>
          <span className="badge-resident-paid">He/She paid</span>
        </Tooltip>
      ) : null}
      {row.paid_by_owner ? (
        <Tooltip content="Paid by the owner — excluded from company float." hideHint>
          <span className="badge-owner-paid">Owner paid</span>
        </Tooltip>
      ) : null}
      {row.paid_by_company ? (
        <Tooltip content="Paid by the company (MIP) — counts in company float." hideHint>
          <span className="badge-mip-paid">MIP paid</span>
        </Tooltip>
      ) : null}
      {row.ledger_column === 'nearly_cc' ? (
        <Tooltip content="From the Nearly credit-card column." hideHint>
          <span className="badge-nearly-cc">Nearly CC</span>
        </Tooltip>
      ) : null}
      {row.ledger_column === 'cash' || row.payment_method === 'cash' ? (
        <Tooltip content="Paid in cash." hideHint>
          <span className="badge-cash-paid">Cash</span>
        </Tooltip>
      ) : null}
      {row.ledger_column === 'other' ? (
        <Tooltip content="From the Other column in the ledger." hideHint>
          <span className="badge-other-paid">Other</span>
        </Tooltip>
      ) : null}
      {row.is_rental_income ? (
        <Tooltip content="Excel Rental income — tracked separately from company float." hideHint>
          <span className="badge-rental-income">Rental income</span>
        </Tooltip>
      ) : null}
      {row.is_payback ? (
        <Tooltip content="Bank payback — a refund or partial return, kept as its own advance." hideHint>
          <span className="badge-payback">Payback</span>
        </Tooltip>
      ) : null}
      {isExpenseRefund(row) ? (
        <Tooltip
          content="Excel refund/credit (negative Amount or He/She). Shown as money added back."
          hideHint
        >
          <span className="badge-refund">Refund</span>
        </Tooltip>
      ) : null}
      {row.client_prop_id === 'AWAITING' ? (
        <Tooltip content="Parked until the money comes back or you write it off to Buffer." hideHint>
          <span className="badge-neutral">Awaiting return</span>
        </Tooltip>
      ) : null}
      {row.bank_verified_at ? (
        <Tooltip
          content={
            row.bank_asmachta
              ? `Bank verified — אסמכתא ${row.bank_asmachta}`
              : 'Bank verified — no אסמכתא recorded.'
          }
          hideHint
        >
          <span className="badge-bank-verified">Verified</span>
        </Tooltip>
      ) : row.payment_method === 'credit_card' ? (
        <>
          {row.cc_bank_confirmed_at ? (
            <Tooltip content="Card settlement confirmed on the bank statement." hideHint>
              <span className="badge-cc-bank-confirmed">Bank settled</span>
            </Tooltip>
          ) : row.cc_verified_at ? (
            <Tooltip content="Matched to a credit-card statement charge." hideHint>
              <span className="badge-cc-verified">Credit card verified</span>
            </Tooltip>
          ) : row.cc_deferred_until ? (
            <Tooltip
              content={`Pushed to the next card cycle (after ${row.cc_deferred_until}).`}
              hideHint
            >
              <span className="badge-cc-postponed">Credit card postponed</span>
            </Tooltip>
          ) : (
            <Tooltip
              content={
                row.card_last4
                  ? `Paid by card ••${row.card_last4} — awaiting card statement verification.`
                  : 'Paid by card — awaiting card statement verification.'
              }
              hideHint
            >
              <span className="badge-cc-pending">
                {row.card_last4 ? `Card ••${row.card_last4}` : 'Card pending'}
              </span>
            </Tooltip>
          )}
        </>
      ) : row.bank_reconcile_exclude || row.paid_by_owner || row.paid_by_resident ? (
        <Tooltip content="Excluded from bank reconciliation." hideHint>
          <span className="badge-neutral">Excluded</span>
        </Tooltip>
      ) : (
        <Tooltip content="Not yet verified against the bank statement." hideHint>
          <span className="badge-bank-unverified">Unverified</span>
        </Tooltip>
      )}
      {row.from_bank_statement ? (
        <Tooltip content="Imported from the company bank statement." hideHint>
          <span className="badge-bank-statement">Bank statement</span>
        </Tooltip>
      ) : null}
      {(row.review_reasons || '')
        .split(',')
        .map((part) => part.trim())
        .includes('created_from_verification') ? (
        <Tooltip content="Created from a bank or card statement during verification." hideHint>
          <span className="badge-neutral">From verification</span>
        </Tooltip>
      ) : null}
    </div>
  );
}

function ReviewBangStatic({ row }: { row: Transaction }) {
  return (
    <Tooltip content={row.review_reasons || 'Incomplete import — needs review.'} hideHint>
      <span
        className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-base font-bold leading-none text-negative"
        aria-label="Needs review"
      >
        !
      </span>
    </Tooltip>
  );
}

function FeedbackButton({ row }: { row: Transaction }) {
  const { openFeedback } = useFeedback();
  return (
    <Tooltip content="Feedback" hideHint>
      <button
        type="button"
        className="btn-icon"
        onClick={(event) => {
          event.stopPropagation();
          openFeedback({
            initialMessage: formatTransactionFeedback(row),
          });
        }}
        aria-label="Send feedback"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 20 20"
          fill="currentColor"
          className="h-4 w-4"
          aria-hidden="true"
        >
          <path
            fillRule="evenodd"
            d="M10 2c-2.236 0-4.43.18-6.512.512C2.35 2.718 1.5 3.958 1.5 5.373v4.254c0 1.415.85 2.655 1.988 2.86 1.113.178 2.259.3 3.418.364V16.5a.75.75 0 0 0 1.28.53l2.754-2.753A32.978 32.978 0 0 0 10 14c2.236 0 4.43-.18 6.512-.512 1.138-.205 1.988-1.445 1.988-2.86V5.373c0-1.415-.85-2.655-1.988-2.86A33.001 33.001 0 0 0 10 2Zm0 5a1 1 0 1 0 0 2 1 1 0 0 0 0-2ZM7 8a1 1 0 1 1-2 0 1 1 0 0 1 2 0Zm6 0a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"
            clipRule="evenodd"
          />
        </svg>
      </button>
    </Tooltip>
  );
}

function ReceiptCell({ row }: { row: Transaction }) {
  const [previewIndex, setPreviewIndex] = useState<number | null>(null);
  const files =
    row.attachments && row.attachments.length > 0
      ? row.attachments
      : isUploadReceiptRef(row.receipt_ref)
        ? [
            {
              id: row.receipt_ref,
              upload_id: row.receipt_ref,
              filename: row.source_file || 'File',
              sort: 0,
            },
          ]
        : [];

  if (files.length === 0) {
    return <span className="muted-text text-xs">—</span>;
  }

  const preview = previewIndex != null ? files[previewIndex] : null;

  return (
    <div className="flex flex-col items-start gap-1">
      {files.map((file, index) => {
        const canPreview = isPreviewableFile(file.filename);
        return (
          <button
            key={file.id}
            type="button"
            className="text-xs underline-offset-2 hover:underline"
            title={file.filename}
            onClick={(event) => {
              event.stopPropagation();
              if (canPreview) {
                setPreviewIndex(index);
                return;
              }
              window.open(api.getUploadFileUrl(file.upload_id, { download: true }));
            }}
          >
            {files.length === 1 ? '1 file' : file.filename}
          </button>
        );
      })}
      {files.length > 1 ? (
        <span className="muted-text text-[11px]">{files.length} files</span>
      ) : null}
      {preview ? (
        <FilePreviewModal
          uploadId={preview.upload_id}
          filename={preview.filename}
          onClose={() => setPreviewIndex(null)}
        />
      ) : null}
    </div>
  );
}

function SortHeader({
  label,
  sortKey,
  activeKey,
  direction,
  onSort,
}: {
  label: string;
  sortKey: TransactionSortKey;
  activeKey?: TransactionSortKey;
  direction?: TransactionSortDir;
  onSort?: (key: TransactionSortKey) => void;
}) {
  if (!onSort) {
    return <th className="px-2 py-3 font-medium">{label}</th>;
  }
  const active = activeKey === sortKey;
  const triangle = active ? (direction === 'asc' ? '▲' : '▼') : '▽';
  return (
    <th className="px-2 py-3 font-medium">
      <button
        type="button"
        className="inline-flex items-center gap-1"
        onClick={() => onSort(sortKey)}
        aria-label={`Sort by ${label}`}
      >
        {label}
        <span aria-hidden="true" className="text-[10px] leading-none">
          {triangle}
        </span>
      </button>
    </th>
  );
}

export function TransactionTableHeader({
  showActions = true,
  showBalance = true,
  sticky = false,
  sortKey,
  sortDir,
  onSort,
}: {
  showActions?: boolean;
  /** Off for views without a running balance (e.g. a finished verification period). */
  showBalance?: boolean;
  sticky?: boolean;
  sortKey?: TransactionSortKey;
  sortDir?: TransactionSortDir;
  onSort?: (key: TransactionSortKey) => void;
}) {
  return (
    <thead className={`table-head${sticky ? ' sticky top-0 z-10' : ''}`}>
      <tr>
        <th className="px-2 py-3 font-medium">
          <Tooltip content="SimplifAI unique transaction id (date-based).">Ref</Tooltip>
        </th>
        <th className="px-2 py-3 font-medium">
          <Tooltip content="Advance = Inflow — Expense = Amount (Excel money columns).">
            Type
          </Tooltip>
        </th>
        <th className="px-2 py-3 font-medium">
          <Tooltip content="Excel Prop ID.">Prop ID</Tooltip>
        </th>
        <SortHeader
          label="Date"
          sortKey="transaction_date"
          activeKey={sortKey}
          direction={sortDir}
          onSort={onSort}
        />
        <SortHeader
          label="Created"
          sortKey="created_at"
          activeKey={sortKey}
          direction={sortDir}
          onSort={onSort}
        />
        <th className="px-2 py-3 font-medium">
          <Tooltip content="Excel Section.">Section</Tooltip>
        </th>
        <th className="px-2 py-3 font-medium">
          <Tooltip content="Excel Notes.">Notes</Tooltip>
        </th>
        <th className="px-2 py-3 font-medium">
          <Tooltip content="Excel Amount (out) or Inflow (in).">Amount</Tooltip>
        </th>
        {showBalance ? (
          <th className="px-2 py-3 font-medium">
            <Tooltip content="Running company-float balance after this row (like Excel Balance).">
              Balance
            </Tooltip>
          </th>
        ) : null}
        <th className="px-2 py-3 font-medium">
          <Tooltip content="Excel Company — vendor or payee.">Company</Tooltip>
        </th>
        <th className="px-2 py-3 font-medium">
          <Tooltip content="Excel Reciept / invoice number. Optional.">Invoice number</Tooltip>
        </th>
        <th className="px-2 py-3 font-medium">Property</th>
        <th className="px-2 py-3 font-medium">Owner</th>
        <th className="px-2 py-3 font-medium">
          <Tooltip content="Linked files (receipt, invoice, photo).">Files</Tooltip>
        </th>
        {showActions ? <th className="px-2 py-3 font-medium">Actions</th> : null}
      </tr>
    </thead>
  );
}

export function TransactionTableColgroup({
  showActions = true,
  showBalance = true,
  actionsColWidth = 'w-[5%]',
}: {
  showActions?: boolean;
  showBalance?: boolean;
  /** Widen for text buttons — cells clip their overflow, so icons need less. */
  actionsColWidth?: string;
}) {
  return (
    <colgroup>
      <col className="w-[8%]" />
      <col className="w-[9%]" />
      <col className="w-[5%]" />
      <col className="w-[9%]" />
      <col className="w-[9%]" />
      <col className="w-[12%]" />
      <col className="w-[8%]" />
      <col className="w-[7%]" />
      {showBalance ? <col className="w-[7%]" /> : null}
      <col className="w-[7%]" />
      <col className="w-[7%]" />
      <col className="w-[8%]" />
      <col className="w-[7%]" />
      <col className="w-[5%]" />
      {showActions ? <col className={actionsColWidth} /> : null}
    </colgroup>
  );
}

export function TransactionDisplayCells({
  row,
  reviewMarker,
  actions,
  showBalance = true,
}: {
  row: Transaction;
  reviewMarker?: ReactNode;
  actions?: ReactNode;
  showBalance?: boolean;
}) {
  const marker = reviewMarker ?? (row.needs_review ? <ReviewBangStatic row={row} /> : null);

  return (
    <>
      <td
        className="px-2 py-3 font-mono text-xs tabular-nums truncate"
        title={row.transaction_ref ?? undefined}
      >
        {row.transaction_ref || '—'}
      </td>
      <td className="px-2 py-3">
        <TransactionTypeBadges row={row} reviewMarker={marker} />
      </td>
      <td
        className="px-2 py-3 font-mono text-xs font-medium truncate"
        title={row.client_prop_id}
      >
        {row.client_prop_id}
      </td>
      <td className="whitespace-nowrap px-2 py-3">
        {row.transaction_date ? (
          formatDate(row.transaction_date)
        ) : row.needs_review ? (
          marker
        ) : (
          '—'
        )}
      </td>
      <td className="whitespace-nowrap px-2 py-3">
        {row.created_at ? formatDate(row.created_at) : '—'}
      </td>
      <td className="whitespace-normal break-words overflow-visible px-2 py-3">{row.section}</td>
      <td className="px-2 py-3 muted-text truncate" title={row.notes || undefined}>
        {row.notes || '—'}
      </td>
      <td className="px-2 py-3 tabular-nums truncate">
        {Number(row.amount) <= 0 && row.needs_review ? (
          marker
        ) : (
          <TransactionAmountText row={row} />
        )}
      </td>
      {showBalance ? (
        <td
          className={`px-2 py-3 tabular-nums font-medium truncate ${
            row.balance_after == null
              ? 'muted-text'
              : Number(row.balance_after) >= 0
                ? 'amount-deposit'
                : 'amount-expense'
          }`}
        >
          {row.balance_after == null
            ? '—'
            : formatCurrency(row.balance_after, row.currency)}
        </td>
      ) : null}
      <td className="px-2 py-3 muted-text truncate" title={row.company || undefined}>
        {row.company || '—'}
      </td>
      <td
        className="px-2 py-3 muted-text truncate"
        title={row.invoice_number?.trim() || undefined}
      >
        {row.invoice_number?.trim() ? row.invoice_number : '—'}
      </td>
      <td className="px-2 py-3 font-medium truncate" title={row.property_name}>
        {row.property_name}
      </td>
      <td className="px-2 py-3 truncate" title={row.owner_name}>
        {row.owner_name}
      </td>
      <td className="px-2 py-3">
        <ReceiptCell row={row} />
      </td>
      {actions !== undefined ? <td className="px-2 py-3">{actions}</td> : null}
    </>
  );
}

export interface TransactionTableProps {
  rows: Transaction[];
  emptyMessage?: string;
  onRowClick?: (row: Transaction) => void;
  /** When false, hides the Actions column (default true with feedback). */
  showActions?: boolean;
  /** When false, hides the running-balance column. */
  showBalance?: boolean;
  /** Keeps the header visible when the wrapper scrolls. */
  stickyHeader?: boolean;
  sortKey?: TransactionSortKey;
  sortDir?: TransactionSortDir;
  onSort?: (key: TransactionSortKey) => void;
  /** Widen the Actions column when it holds text buttons instead of icons. */
  actionsColWidth?: string;
  renderActions?: (row: Transaction) => ReactNode;
  className?: string;
}

export function TransactionTable({
  rows,
  emptyMessage = 'No transactions.',
  onRowClick,
  showActions = true,
  showBalance = true,
  stickyHeader = false,
  sortKey,
  sortDir,
  onSort,
  actionsColWidth,
  renderActions,
  className,
}: TransactionTableProps) {
  if (rows.length === 0) {
    return <p className="muted-text p-4">{emptyMessage}</p>;
  }

  return (
    <div className={className ?? 'overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700'}>
      <table className="table-shell table-shell-wide">
        <TransactionTableColgroup
          showActions={showActions}
          showBalance={showBalance}
          actionsColWidth={actionsColWidth}
        />
        <TransactionTableHeader
          showActions={showActions}
          showBalance={showBalance}
          sticky={stickyHeader}
          sortKey={sortKey}
          sortDir={sortDir}
          onSort={onSort}
        />
        <tbody>
          {rows.map((row) => (
            <tr
              key={`${row.kind}-${row.id}`}
              className={`${transactionRowClassName(row)}${onRowClick ? ' table-row-link' : ''}`}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
            >
              <TransactionDisplayCells
                row={row}
                showBalance={showBalance}
                actions={
                  !showActions
                    ? undefined
                    : renderActions
                      ? renderActions(row)
                      : (
                          <div className="flex items-center gap-1">
                            <FeedbackButton row={row} />
                          </div>
                        )
                }
              />
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
