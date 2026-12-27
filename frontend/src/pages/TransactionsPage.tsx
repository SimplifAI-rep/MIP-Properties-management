import { Fragment, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type {
  DepositCreate,
  ExpenseCreate,
  ReceiptOcrResult,
  Transaction,
  TransactionKind,
} from '../types';
import {
  TransactionDisplayCells,
  TransactionTableColgroup,
  TransactionTableHeader,
} from '../components/TransactionTable';
import {
  Card,
  EmptyState,
  ErrorState,
  InlineError,
  formatCurrency,
  LoadingState,
} from '../components/ui/States';
import { SearchableMultiSelect } from '../components/ui/SearchableMultiSelect';
import { DateInputDMY } from '../components/ui/DateInputDMY';
import {
  TransactionFilterFields,
  type TransactionEntityFilters,
} from '../components/ui/TransactionFilterFields';
import { TableSearchField } from '../components/ui/TableSearchField';
import { Tooltip } from '../components/ui/Tooltip';
import { OwnerPropertyFields } from '../components/ui/OwnerPropertyFields';
import { ConfirmButton } from '../components/ui/ConfirmButton';
import { TransactionAttachmentsField } from '../components/ui/TransactionAttachmentsField';
import {
  isReceiptFile,
  ReceiptOcrReview,
  type OcrCurrentValues,
  type OcrFieldKey,
} from '../components/ui/ReceiptOcrReview';
import { PaidWithSelect } from '../components/ui/PaidWithSelect';
import { TransactionUploadPanel } from '../components/TransactionUploadPanel';
import { useFeedback } from '../context/FeedbackContext';
import {
  cascadeEntityFilterValues,
  cascadeOwnerPropertyFilterOptions,
  pruneEntityFiltersByStatus,
  syncClientPropIdsFromProperties,
  syncPropertyIdsFromPropIds,
  useOwnerPropertyFilterOptions,
} from '../hooks/useOwnerPropertyFilterOptions';
import {
  formatTransactionFeedback,
  isCompanyFloatDeposit,
  isCompanyFloatExpense,
  mergeAndSortTransactions,
  transactionRowClassName,
  type TransactionSortDir,
  type TransactionSortKey,
} from '../utils/transactionView';
import { matchesSearch } from '../utils/searchText';
import { SECTION_SUGGESTIONS } from '../constants/expenseOptions';
import { todayISO } from '../utils/dateFormat';
import { validationError } from '../utils/errors';
import { invalidateTransactionData } from '../utils/invalidateQueries';
import {
  buildTxnListFilters,
  buildTxnSharedFilters,
} from '../utils/prefetchTransactions';
import { parseTransactionsLocationState } from '../utils/transactionsNav';
import { downloadCsv } from '../utils/downloadCsv';
import { transactionCsvRows } from '../utils/transactionCsv';
import {
  DEFAULT_TYPE_KINDS,
  applyClientTxnFilters,
  isDefaultTypeFilter,
  rowTypeTags,
  type AlertFilterKind,
  type PropertyStatusFilter,
  type TypeFilterKind,
} from '../utils/transactionTypeFilters';

interface TransactionEditForm {
  kind: TransactionKind;
  id: string;
  owner_id: string;
  property_id: string;
  transaction_date?: string;
  amount: string;
  section: string;
  notes: string;
  company: string;
  payment_method: string;
  card_last4: string | null;
  paid_by_resident: boolean;
  paid_by_owner: boolean;
  source: string;
  invoice_number: string;
  is_rental_income: boolean;
  is_payback: boolean;
  payback_of_expense_id: string | null;
}

const PAGE_SIZE = 50;

function TrashIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 20 20"
      fill="currentColor"
      className="h-4 w-4"
      aria-hidden="true"
    >
      <path
        fillRule="evenodd"
        d="M8.75 1A2.75 2.75 0 0 0 6 3.75v.443c-.795.077-1.584.176-2.365.298a.75.75 0 1 0 .23 1.482l.149-.022.841 10.518A2.75 2.75 0 0 0 7.596 19h4.807a2.75 2.75 0 0 0 2.742-2.53l.841-10.52.149.023a.75.75 0 0 0 .23-1.482A41.03 41.03 0 0 0 14 4.193V3.75A2.75 2.75 0 0 0 11.25 1h-2.5ZM10 4c.84 0 1.673.025 2.5.075V3.75c0-.69-.56-1.25-1.25-1.25h-2.5c-.69 0-1.25.56-1.25 1.25v.325C8.327 4.025 9.16 4 10 4ZM8.58 7.72a.75.75 0 0 0-1.5.06l.3 7.5a.75.75 0 1 0 1.5-.06l-.3-7.5Zm4.34.06a.75.75 0 1 0-1.5-.06l-.3 7.5a.75.75 0 1 0 1.5.06l.3-7.5Z"
        clipRule="evenodd"
      />
    </svg>
  );
}

function makeEmptyForm(): ExpenseCreate {
  return {
    property_id: '',
    transaction_date: todayISO(),
    amount: '',
    category: '',
    source: '',
    invoice_number: '',
    payment_method: 'company_account',
    card_last4: null,
    paid_by_resident: false,
    paid_by_owner: false,
    vendor_name: '',
    description: '',
  };
}

function makeEmptyDepositForm(): DepositCreate {
  return {
  property_id: '',
    transaction_date: todayISO(),
  amount: '',
    currency: 'ILS',
    category: '',
  payment_method: 'company_account',
    source: '',
    invoice_number: '',
    vendor_name: '',
  description: '',
    is_rental_income: false,
    is_payback: false,
    payback_of_expense_id: null,
  };
}

function rowToEditForm(row: Transaction, ownerId = ''): TransactionEditForm {
  return {
    kind: row.kind,
    id: row.id,
    owner_id: ownerId,
    property_id: row.property_id,
    transaction_date: row.transaction_date ?? undefined,
    amount:
      row.amount != null && row.amount !== '' && Number(row.amount) !== 0
        ? row.amount
        : '',
    section: row.kind === 'expense' ? row.section : '',
    notes: row.notes ?? '',
    company: row.company ?? '',
    payment_method: row.payment_method || 'company_account',
    card_last4: row.card_last4 ?? null,
    paid_by_resident: Boolean(row.paid_by_resident),
    paid_by_owner: Boolean(row.paid_by_owner),
    source: row.source || '',
    invoice_number: row.invoice_number || '',
    is_rental_income: Boolean(row.is_rental_income),
    is_payback: Boolean(row.is_payback),
    payback_of_expense_id: row.payback_of_expense_id ?? null,
  };
}

export function TransactionsPage() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const { openFeedback } = useFeedback();
  const creditCardsQuery = useQuery({
    queryKey: ['credit-cards'],
    queryFn: api.getCreditCards,
  });
  const creditCards = creditCardsQuery.data ?? [];
  const [kinds, setKinds] = useState<TypeFilterKind[]>(DEFAULT_TYPE_KINDS);
  const [page, setPage] = useState(1);
  const [propertyStatuses, setPropertyStatuses] = useState<PropertyStatusFilter[]>(['active']);
  const [propertyIds, setPropertyIds] = useState<string[]>([]);
  const [clientPropIds, setClientPropIds] = useState<string[]>([]);
  const [ownerIds, setOwnerIds] = useState<string[]>([]);
  const [dateFrom, setDateFrom] = useState<string | undefined>();
  const [dateTo, setDateTo] = useState<string | undefined>();
  const [sections, setSections] = useState<string[]>([]);
  const [sourceFiles, setSourceFiles] = useState<string[]>([]);
  const [alertFilters, setAlertFilters] = useState<AlertFilterKind[]>([]);
  const [search, setSearch] = useState('');
  const [sortKey, setSortKey] = useState<TransactionSortKey>('transaction_date');
  const [sortDir, setSortDir] = useState<TransactionSortDir>('desc');
  const deferredSearch = useDeferredValue(search);
  const [exportingCsv, setExportingCsv] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [formOwnerId, setFormOwnerId] = useState('');
  const [showDepositForm, setShowDepositForm] = useState(false);
  const [depositOwnerId, setDepositOwnerId] = useState('');
  const [showUpload, setShowUpload] = useState(false);
  const [form, setForm] = useState<ExpenseCreate>(() => makeEmptyForm());
  const [depositForm, setDepositForm] = useState<DepositCreate>(() => makeEmptyDepositForm());
  const [expenseFiles, setExpenseFiles] = useState<File[]>([]);
  const [depositFiles, setDepositFiles] = useState<File[]>([]);
  const [formError, setFormError] = useState<unknown>(null);
  const [editForm, setEditForm] = useState<TransactionEditForm | null>(null);
  const [editError, setEditError] = useState<unknown>(null);
  const [ocrBusy, setOcrBusy] = useState(false);
  const [ocrReview, setOcrReview] = useState<{
    target: 'expense' | 'deposit' | 'edit';
    result: ReceiptOcrResult;
    current: OcrCurrentValues;
    fields: OcrFieldKey[];
  } | null>(null);
  const ocrWaitRef = useRef<(() => void) | null>(null);
  const [highlightId, setHighlightId] = useState<string | undefined>();
  const [highlightKind, setHighlightKind] = useState<string | undefined>();
  const highlightClearRef = useRef<number | null>(null);
  const paybackLinkQuery = useQuery({
    queryKey: ['expenses', 'payback-link-options'],
    queryFn: () =>
      api.getExpenses({
        page_size: 100,
        include_running_balance: false,
        property_status: 'active',
      }),
    enabled:
      showDepositForm || (Boolean(editForm) && editForm?.kind === 'deposit'),
  });
  const paybackExpenses = paybackLinkQuery.data?.items ?? [];

  useEffect(() => {
    const state = parseTransactionsLocationState(location.state);
    if (!state) return;

    if (state.showUpload) {
      setShowUpload(true);
      setShowForm(false);
      setShowDepositForm(false);
    }
    if (state.showForm) {
      setShowForm(true);
      setShowDepositForm(false);
      setShowUpload(false);
    }

    const nextPropertyIds = state.propertyIds?.length ? state.propertyIds : null;
    const nextClientPropIds = state.clientPropIds?.length ? state.clientPropIds : null;
    const nextOwnerIds = state.ownerIds?.length ? state.ownerIds : null;

    if (nextPropertyIds || nextClientPropIds) {
      setPropertyIds(nextPropertyIds ?? []);
      setClientPropIds(nextClientPropIds ?? []);
      if (!nextOwnerIds) setOwnerIds([]);
      // Deep links should show the linked property even if inactive.
      setPropertyStatuses(['active', 'inactive']);
      setPage(1);
    }
    if (nextOwnerIds) {
      setOwnerIds(nextOwnerIds);
      if (!nextPropertyIds && !nextClientPropIds) {
        setPropertyIds([]);
        setClientPropIds([]);
      }
      setPropertyStatuses(['active', 'inactive']);
      setPage(1);
    }
    if (state.dateFrom != null || state.dateTo != null) {
      setDateFrom(state.dateFrom);
      setDateTo(state.dateTo);
      setPage(1);
    }
    if (state.kinds && state.kinds.length > 0) {
      setKinds(state.kinds as TypeFilterKind[]);
      setPage(1);
    } else if (state.typeFilter === 'deposit') {
      setKinds(['deposit']);
      setPage(1);
    } else if (state.typeFilter === 'expense') {
      setKinds(['expense']);
      setPage(1);
    } else if (nextPropertyIds || nextClientPropIds || nextOwnerIds) {
      setKinds(DEFAULT_TYPE_KINDS);
    }
    if (state.sections) {
      setSections(state.sections);
      setPage(1);
    }
    if (state.sourceFiles) {
      setSourceFiles(state.sourceFiles);
      setPage(1);
    }
    if (state.alertFilters) {
      setAlertFilters(state.alertFilters as AlertFilterKind[]);
      setPage(1);
    }
    if (state.highlightId) {
      setHighlightId(state.highlightId);
      setHighlightKind(state.highlightKind);
    }
  }, [location.state]);

  const apiPropertyId = propertyIds.length === 1 ? propertyIds[0] : undefined;
  const apiPropertyIds = propertyIds.length > 1 ? propertyIds : undefined;
  const apiClientPropId = clientPropIds.length === 1 ? clientPropIds[0] : undefined;
  const apiClientPropIds = clientPropIds.length > 1 ? clientPropIds : undefined;
  const apiOwnerId = ownerIds.length === 1 ? ownerIds[0] : undefined;
  const apiOwnerIds = ownerIds.length > 1 ? ownerIds : undefined;
  const apiPropertyStatus =
    propertyStatuses.length === 1 ? propertyStatuses[0] : undefined;
  const apiSection = sections.length === 1 ? sections[0] : undefined;

  const sharedFilters = buildTxnSharedFilters({
    property_id: apiPropertyId,
    property_ids: apiPropertyIds,
    client_prop_id: apiClientPropId,
    client_prop_ids: apiClientPropIds,
    owner_id: apiOwnerId,
    owner_ids: apiOwnerIds,
    property_status: apiPropertyStatus,
    date_from: dateFrom,
    date_to: dateTo,
  });

  const includeDeposits =
    kinds.length === 0 ||
    kinds.includes('deposit') ||
    kinds.includes('rental_income') ||
    kinds.includes('bank_statement') ||
    kinds.includes('created_from_verification') ||
    alertFilters.includes('incomplete_import');
  const includeExpenses =
    kinds.length === 0 ||
    kinds.includes('expense') ||
    kinds.includes('he_she_paid') ||
    kinds.includes('owner_paid') ||
    kinds.includes('bank_statement') ||
    kinds.includes('nearly_cc') ||
    kinds.includes('created_from_verification') ||
    alertFilters.includes('incomplete_import');

  const singleSourceFile = sourceFiles.length === 1 ? sourceFiles[0] : undefined;
  const needsReviewOnly = alertFilters.includes('incomplete_import') ? true : undefined;
  const reviewReasonFilter =
    kinds.length === 1 && kinds[0] === 'created_from_verification'
      ? 'created_from_verification'
      : undefined;

  // Server-page when only one stream is needed and multi-value client-only filters are idle.
  const useServerPaging =
    !(includeDeposits && includeExpenses) &&
    sections.length <= 1 &&
    sourceFiles.length <= 1 &&
    !deferredSearch.trim();

  // Narrow list fetches when a single Type lane is selected.
  const depositTypeFilter =
    kinds.length === 1 && kinds[0] === 'deposit'
      ? false
      : kinds.length === 1 && kinds[0] === 'rental_income'
        ? true
        : undefined;
  const expenseResidentFilter =
    kinds.length === 1 && kinds[0] === 'he_she_paid'
      ? true
      : kinds.length === 1 && kinds[0] === 'expense'
        ? false
        : undefined;
  const expenseOwnerFilter =
    kinds.length === 1 && kinds[0] === 'owner_paid'
      ? true
      : kinds.length === 1 && kinds[0] === 'expense'
        ? false
        : undefined;

  const listFilters = buildTxnListFilters({
    ...sharedFilters,
    source_file: singleSourceFile,
    needs_review: needsReviewOnly,
    review_reason: reviewReasonFilter,
  });

  const {
    owners,
    properties,
    ownerOptions,
    propertyOptions,
    propIdOptions,
    propertiesQuery,
    ownersQuery,
  } = useOwnerPropertyFilterOptions();

  const expenseSummaryQuery = useQuery({
    queryKey: ['expense-summary', sharedFilters, apiSection, singleSourceFile],
    queryFn: () =>
      api.getExpenseSummary({
        ...sharedFilters,
        category: apiSection,
        source_file: singleSourceFile,
        include_all: false,
      }),
    enabled: includeExpenses,
  });
  const depositSummaryQuery = useQuery({
    queryKey: ['deposit-summary', sharedFilters, singleSourceFile],
    queryFn: () =>
      api.getDepositSummary({
        ...sharedFilters,
        source_file: singleSourceFile,
        include_all: false,
      }),
    enabled: includeDeposits,
  });
  const depositRentalSummaryQuery = useQuery({
    queryKey: ['deposit-summary-rental', sharedFilters, singleSourceFile],
    queryFn: () =>
      api.getDepositSummary({
        ...sharedFilters,
        source_file: singleSourceFile,
        is_rental_income: true,
      }),
    enabled: includeDeposits && (kinds.length === 0 || kinds.includes('rental_income')),
  });
  const expenseHeSheSummaryQuery = useQuery({
    queryKey: ['expense-summary-heshe', sharedFilters, apiSection, singleSourceFile],
    queryFn: () =>
      api.getExpenseSummary({
        ...sharedFilters,
        category: apiSection,
        source_file: singleSourceFile,
        paid_by_resident: true,
      }),
    enabled: includeExpenses && (kinds.length === 0 || kinds.includes('he_she_paid')),
  });
  const expenseOwnerPaidSummaryQuery = useQuery({
    queryKey: ['expense-summary-owner', sharedFilters, apiSection, singleSourceFile],
    queryFn: () =>
      api.getExpenseSummary({
        ...sharedFilters,
        category: apiSection,
        source_file: singleSourceFile,
        paid_by_owner: true,
      }),
    enabled: includeExpenses && (kinds.length === 0 || kinds.includes('owner_paid')),
  });

  const depositsQuery = useQuery({
    queryKey: [
      'deposits',
      listFilters,
      depositTypeFilter,
      sortKey,
      sortDir,
      useServerPaging ? 'page' : 'all',
      useServerPaging ? page : null,
    ],
    queryFn: () =>
      useServerPaging
        ? api.getDeposits({
            ...listFilters,
            is_rental_income: depositTypeFilter,
            sort_by: sortKey,
            sort_dir: sortDir,
            page,
            page_size: PAGE_SIZE,
          })
        : api.getAllDeposits({
            ...listFilters,
            is_rental_income: depositTypeFilter,
          }),
    enabled: includeDeposits,
  });

  const expensesQuery = useQuery({
    queryKey: [
      'expenses',
      listFilters,
      apiSection,
      expenseResidentFilter,
      expenseOwnerFilter,
      sortKey,
      sortDir,
      useServerPaging ? 'page' : 'all',
      useServerPaging ? page : null,
    ],
    queryFn: () =>
      useServerPaging
        ? api.getExpenses({
            ...listFilters,
            category: apiSection,
            paid_by_resident: expenseResidentFilter,
            paid_by_owner: expenseOwnerFilter,
            sort_by: sortKey,
            sort_dir: sortDir,
            page,
            page_size: PAGE_SIZE,
          })
        : api.getAllExpenses({
            ...listFilters,
            category: apiSection,
            paid_by_resident: expenseResidentFilter,
            paid_by_owner: expenseOwnerFilter,
          }),
    enabled: includeExpenses,
  });

  const createMutation = useMutation({
    mutationFn: async (payload: ExpenseCreate) => {
      const created = await api.createExpense(payload);
      for (const file of expenseFiles) {
        await api.addAttachment('expense', created.id, file);
      }
      return created;
    },
    onSuccess: () => {
      invalidateTransactionData(queryClient);
      setForm(makeEmptyForm());
      setExpenseFiles([]);
      setFormOwnerId('');
      setShowForm(false);
      setFormError(null);
    },
    onError: (error: Error) => {
      setFormError(error);
    },
  });

  const createDepositMutation = useMutation({
    mutationFn: async (payload: DepositCreate) => {
      const created = await api.createDeposit(payload);
      for (const file of depositFiles) {
        await api.addAttachment('deposit', created.id, file);
      }
      return created;
    },
    onSuccess: () => {
      invalidateTransactionData(queryClient);
      setDepositForm(makeEmptyDepositForm());
      setDepositFiles([]);
      setDepositOwnerId('');
      setShowDepositForm(false);
      setFormError(null);
    },
    onError: (error: Error) => {
      setFormError(error);
    },
  });

  const updateTransactionMutation = useMutation({
    mutationFn: async (payload: TransactionEditForm) => {
      if (payload.kind === 'expense') {
        const section = payload.section.trim() || 'other';
        const notes = payload.notes.trim();
        return api.updateExpense(payload.id, {
          property_id: payload.property_id,
          transaction_date: payload.transaction_date || null,
          amount: payload.amount || '0',
          category: section,
          source: payload.source.trim(),
          payment_method: payload.payment_method || 'company_account',
          card_last4:
            payload.payment_method === 'credit_card' ? payload.card_last4 : null,
          paid_by_resident: Boolean(payload.paid_by_resident),
          paid_by_owner: Boolean(payload.paid_by_owner),
          vendor_name: payload.company.trim() || null,
          notes: notes || null,
          description: notes ? `${section} | ${notes}` : section,
          invoice_number: payload.invoice_number.trim() || null,
        });
      }
      return api.updateDeposit(payload.id, {
        property_id: payload.property_id,
        transaction_date: payload.transaction_date || null,
        amount: payload.amount || '0',
        description: payload.notes.trim() || null,
        source: payload.source.trim(),
        invoice_number: payload.invoice_number.trim() || null,
        is_rental_income: payload.is_payback ? false : payload.is_rental_income,
        is_payback: payload.is_payback,
        payback_of_expense_id: payload.is_payback
          ? payload.payback_of_expense_id
          : null,
      });
    },
    onSuccess: () => {
      invalidateTransactionData(queryClient);
      setEditForm(null);
      setEditError(null);
    },
    onError: (error: Error) => setEditError(error),
  });

  const deleteTransactionMutation = useMutation({
    mutationFn: async (payload: { kind: TransactionKind; id: string }) => {
      if (payload.kind === 'expense') {
        return api.deleteExpense(payload.id);
      }
      return api.deleteDeposit(payload.id);
    },
    onSuccess: () => {
      invalidateTransactionData(queryClient);
      setEditForm(null);
      setEditError(null);
    },
    onError: (error: Error) => setEditError(error),
  });

  const writeOffAwaitingMutation = useMutation({
    mutationFn: async (row: Transaction) => {
      if (row.kind === 'expense') return api.writeOffExpenseToBuffer(row.id);
      return api.writeOffDepositToBuffer(row.id);
    },
    onSuccess: () => {
      invalidateTransactionData(queryClient);
    },
    onError: (error: Error) => setEditError(error),
  });

  const recordAwaitingReturnMutation = useMutation({
    mutationFn: (id: string) => api.recordExpenseReturn(id),
    onSuccess: () => {
      invalidateTransactionData(queryClient);
    },
    onError: (error: Error) => setEditError(error),
  });

  const typeOptions = useMemo(
    () => [
      { value: 'deposit', label: 'Advance (Inflow)' },
      { value: 'expense', label: 'Expense (Amount)' },
      { value: 'rental_income', label: 'Rental income' },
      { value: 'he_she_paid', label: 'He/She paid' },
      { value: 'owner_paid', label: 'Owner paid' },
      { value: 'bank_statement', label: 'Bank statement' },
      { value: 'nearly_cc', label: 'Nearly CC' },
      { value: 'created_from_verification', label: 'Created from verification' },
    ],
    [],
  );

  const propertyStatusOptions = useMemo(
    () => [
      { value: 'active', label: 'Active' },
      { value: 'inactive', label: 'Inactive' },
    ],
    [],
  );

  const cascadedFilterOptions = useMemo(
    () =>
      cascadeOwnerPropertyFilterOptions({
        properties,
        ownerOptions,
        propertyOptions,
        propIdOptions,
        ownerIds,
        propertyIds,
        clientPropIds,
        propertyStatuses,
      }),
    [
      properties,
      ownerOptions,
      propertyOptions,
      propIdOptions,
      ownerIds,
      propertyIds,
      clientPropIds,
      propertyStatuses,
    ],
  );

  const alertOptions = useMemo(
    () => [{ value: 'incomplete_import', label: 'Incomplete import' }],
    [],
  );

  const sectionOptions = useMemo(() => {
    const fromSummary = (expenseSummaryQuery.data?.by_category ?? [])
      .map((row) => row.category)
      .filter(Boolean);
    const fromRows = (expensesQuery.data?.items ?? [])
      .map((row) => row.category)
      .filter(Boolean);
    const merged = [...new Set([...SECTION_SUGGESTIONS, ...fromSummary, ...fromRows])].sort(
      (a, b) => a.localeCompare(b),
    );
    return merged.map((value) => ({ value, label: value }));
  }, [expenseSummaryQuery.data, expensesQuery.data]);

  const sourceFileOptions = useMemo(() => {
    const names = new Set<string>();
    for (const row of depositsQuery.data?.items ?? []) {
      if (row.source_file) names.add(row.source_file);
    }
    for (const row of expensesQuery.data?.items ?? []) {
      if (row.source_file) names.add(row.source_file);
    }
    return [...names]
      .sort((a, b) => a.localeCompare(b))
      .map((value) => ({ value, label: value }));
  }, [depositsQuery.data, expensesQuery.data]);

  const {
    items,
    allItems,
    total,
    totalPages,
    depositTotal,
    expenseTotal,
    depositCount,
    expenseTotalCount,
    netTotal,
    inflowSubtitle,
    expenseSubtitle,
    outsideSelectedCount,
    moneyRowCount,
    listedRowCount,
    highlightPage,
  } = useMemo(() => {
      let merged = mergeAndSortTransactions(
        includeDeposits ? (depositsQuery.data?.items ?? []) : [],
        includeExpenses ? (expensesQuery.data?.items ?? []) : [],
        undefined,
        sortKey,
        sortDir,
      );

      if (kinds.length > 0) {
        const kindSet = new Set(kinds);
        merged = merged.filter((row) => rowTypeTags(row).some((tag) => kindSet.has(tag)));
      }
      if (alertFilters.includes('incomplete_import')) {
        merged = merged.filter((row) => Boolean(row.needs_review));
      }
      // property/owner/client-prop filters are applied server-side via listFilters.
      if (sections.length > 1) {
        const set = new Set(sections.map((value) => value.toLowerCase()));
        merged = merged.filter((row) => set.has(row.section.toLowerCase()));
      }
      if (sourceFiles.length > 1) {
        const fileSet = new Set(sourceFiles);
        merged = merged.filter((row) => Boolean(row.source_file && fileSet.has(row.source_file)));
      }
      if (deferredSearch.trim()) {
        merged = merged.filter((row) =>
          matchesSearch(deferredSearch, [
            row.client_prop_id,
            row.property_name,
            row.owner_name,
            row.section,
            row.notes,
            row.company,
            row.amount,
            row.transaction_ref,
            row.source_file,
            row.source,
            row.invoice_number,
            row.payment_method,
            row.card_last4,
            row.transaction_date,
            row.kind,
          ]),
        );
      }

      // Card money totals: Excel Dashboard (Inflow=non-rental, Expenses=non-He/She/Owner-paid).
      // Matching = same Inflow/Expense rows + selected outside-total Type lanes.
      const wantsInflow = kinds.length === 0 || kinds.includes('deposit');
      const wantsExpense = kinds.length === 0 || kinds.includes('expense');
      const wantsRental = kinds.length === 0 || kinds.includes('rental_income');
      const wantsHeShe = kinds.length === 0 || kinds.includes('he_she_paid');
      const wantsOwnerPaid = kinds.length === 0 || kinds.includes('owner_paid');
      const laneOnly =
        kinds.length > 0 &&
        !wantsInflow &&
        !wantsExpense &&
        !wantsRental &&
        !wantsHeShe &&
        !wantsOwnerPaid &&
        (kinds.includes('bank_statement') || kinds.includes('nearly_cc'));

      const apiInflow = Number(depositSummaryQuery.data?.total_amount ?? 0);
      const apiExpenses = Number(expenseSummaryQuery.data?.total_amount ?? 0);
      const apiInflowCount = depositSummaryQuery.data?.deposit_count ?? 0;
      const apiExpenseCount = expenseSummaryQuery.data?.expense_count ?? 0;
      const rentalCount = depositRentalSummaryQuery.data?.deposit_count ?? 0;
      const heSheCount = expenseHeSheSummaryQuery.data?.expense_count ?? 0;
      const ownerPaidCount = expenseOwnerPaidSummaryQuery.data?.expense_count ?? 0;

      let cardInflow = 0;
      let cardExpenses = 0;
      let cardInflowCount = 0;
      let cardExpenseCount = 0;
      let inflowSubtitle = 'Inflow (Excel)';
      let expenseSubtitle = 'Amount (Excel)';

      if (wantsInflow) {
        cardInflow += apiInflow;
        cardInflowCount += apiInflowCount;
      }
      if (wantsExpense) {
        cardExpenses += apiExpenses;
        cardExpenseCount += apiExpenseCount;
      }

      // Multi section/source/file/search still need client totals from the loaded set.
      const clientSideFiltered =
        sections.length > 1 ||
        sourceFiles.length > 1 ||
        Boolean(deferredSearch.trim());
      if (clientSideFiltered) {
        const depItems = merged.filter(isCompanyFloatDeposit);
        const expItems = merged.filter(isCompanyFloatExpense);
        cardInflow = depItems.reduce((sum, row) => sum + Number(row.amount), 0);
        cardExpenses = expItems.reduce((sum, row) => sum + Number(row.amount), 0);
        cardInflowCount = depItems.length;
        cardExpenseCount = expItems.length;
        inflowSubtitle = 'filtered rows';
        expenseSubtitle = 'filtered rows';
      } else if (laneOnly) {
        const depItems = merged.filter(isCompanyFloatDeposit);
        const expItems = merged.filter(isCompanyFloatExpense);
        cardInflow = depItems.reduce((sum, row) => sum + Number(row.amount), 0);
        cardExpenses = expItems.reduce((sum, row) => sum + Number(row.amount), 0);
        cardInflowCount = depItems.length;
        cardExpenseCount = expItems.length;
        inflowSubtitle = kinds.includes('bank_statement') ? 'Bank statement' : 'filtered rows';
        expenseSubtitle = kinds.includes('nearly_cc')
          ? 'Nearly CC'
          : kinds.includes('bank_statement')
            ? 'Bank statement'
            : 'filtered rows';
      }

      let matchingCount = cardInflowCount + cardExpenseCount;
      let outsideSelectedCount = 0;
      if (clientSideFiltered || laneOnly || alertFilters.includes('incomplete_import')) {
        const outsideItems = merged.filter(
          (row) =>
            (row.kind === 'deposit' && row.is_rental_income) ||
            (row.kind === 'expense' && (row.paid_by_resident || row.paid_by_owner)),
        );
        outsideSelectedCount = outsideItems.length;
        matchingCount = merged.length;
      } else {
        if (wantsRental) outsideSelectedCount += rentalCount;
        if (wantsHeShe) outsideSelectedCount += heSheCount;
        if (wantsOwnerPaid) outsideSelectedCount += ownerPaidCount;
        matchingCount = cardInflowCount + cardExpenseCount + outsideSelectedCount;
      }

      const totalPagesCount = useServerPaging
        ? Math.max(
            1,
            Math.ceil(
              (includeDeposits
                ? (depositsQuery.data?.total ?? 0)
                : (expensesQuery.data?.total ?? 0)) / PAGE_SIZE,
            ),
          )
        : Math.max(1, Math.ceil(merged.length / PAGE_SIZE));
      let highlightPageNum: number | undefined;
      if (!useServerPaging && highlightId) {
        const highlightIndex = merged.findIndex(
          (row) =>
            row.id === highlightId &&
            (!highlightKind || row.kind === highlightKind),
        );
        if (highlightIndex >= 0) {
          highlightPageNum = Math.floor(highlightIndex / PAGE_SIZE) + 1;
        }
      }
      const start = (page - 1) * PAGE_SIZE;
      const pageItems = useServerPaging
        ? merged
        : merged.slice(start, start + PAGE_SIZE);

      const serverListedTotal = useServerPaging
        ? includeDeposits
          ? (depositsQuery.data?.total ?? merged.length)
          : (expensesQuery.data?.total ?? merged.length)
        : merged.length;

      return {
        items: pageItems,
        allItems: merged,
        total: matchingCount,
        totalPages: totalPagesCount,
        depositTotal: cardInflow,
        expenseTotal: cardExpenses,
        depositCount: cardInflowCount,
        expenseTotalCount: cardExpenseCount,
        netTotal: cardInflow - cardExpenses,
        inflowSubtitle,
        expenseSubtitle,
        outsideSelectedCount,
        moneyRowCount: cardInflowCount + cardExpenseCount,
        listedRowCount: serverListedTotal,
        highlightPage: highlightPageNum,
      };
    }, [
      alertFilters,
      deferredSearch,
      depositRentalSummaryQuery.data,
      depositSummaryQuery.data,
      depositsQuery.data,
      expenseHeSheSummaryQuery.data,
      expenseOwnerPaidSummaryQuery.data,
      expenseSummaryQuery.data,
      expensesQuery.data,
      highlightId,
      highlightKind,
      includeDeposits,
      includeExpenses,
      kinds,
      page,
      sections,
      sourceFiles,
      sortDir,
      sortKey,
      useServerPaging,
    ]);

  const isLoading =
    propertiesQuery.isLoading ||
    ownersQuery.isLoading ||
    (includeDeposits && depositsQuery.isLoading) ||
    (includeExpenses && expensesQuery.isLoading);
  const isError =
    propertiesQuery.isError ||
    ownersQuery.isError ||
    (includeDeposits && depositsQuery.isError) ||
    (includeExpenses && expensesQuery.isError);

  useEffect(() => {
    if (highlightPage != null && highlightPage !== page) {
      setPage(highlightPage);
    }
  }, [highlightPage, page]);

  useEffect(() => {
    if (!highlightId) return;
    const rowId = `txn-${highlightKind ?? 'deposit'}-${highlightId}`;
    const el = document.getElementById(rowId);
    if (!el) return;

    el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    if (highlightClearRef.current != null) {
      window.clearTimeout(highlightClearRef.current);
    }
    highlightClearRef.current = window.setTimeout(() => {
      setHighlightId(undefined);
      setHighlightKind(undefined);
      highlightClearRef.current = null;
    }, 3500);
    return () => {
      if (highlightClearRef.current != null) {
        window.clearTimeout(highlightClearRef.current);
        highlightClearRef.current = null;
      }
    };
  }, [highlightId, highlightKind, items]);

  function resetPage() {
    setPage(1);
  }

  async function handleExportCsv() {
    setExportingCsv(true);
    try {
      let rows = allItems;
      // Server paging only loads the current page — fetch the full filtered set for export.
      if (useServerPaging) {
        const [depositPage, expensePage] = await Promise.all([
          includeDeposits
            ? api.getAllDeposits({
                ...listFilters,
                is_rental_income: depositTypeFilter,
                include_running_balance: false,
              })
            : Promise.resolve({ items: [] }),
          includeExpenses
            ? api.getAllExpenses({
                ...listFilters,
                category: apiSection,
                paid_by_resident: expenseResidentFilter,
                paid_by_owner: expenseOwnerFilter,
                include_running_balance: false,
              })
            : Promise.resolve({ items: [] }),
        ]);
        rows = applyClientTxnFilters(
          mergeAndSortTransactions(
            includeDeposits ? depositPage.items : [],
            includeExpenses ? expensePage.items : [],
          ),
          { kinds, alertFilters, sections, sources: [], sourceFiles },
        );
        if (deferredSearch.trim()) {
          rows = rows.filter((row) =>
            matchesSearch(deferredSearch, [
              row.client_prop_id,
              row.property_name,
              row.owner_name,
              row.section,
              row.notes,
              row.company,
              row.amount,
              row.transaction_ref,
              row.source_file,
              row.source,
              row.invoice_number,
              row.payment_method,
              row.card_last4,
              row.transaction_date,
              row.kind,
            ]),
          );
        }
      }
      downloadCsv(transactionCsvRows(rows), 'transactions.csv');
    } finally {
      setExportingCsv(false);
    }
  }

  const hasActiveFilters = Boolean(
    !isDefaultTypeFilter(kinds) ||
      propertyStatuses.length !== 1 ||
      propertyStatuses[0] !== 'active' ||
      alertFilters.length ||
      propertyIds.length ||
      clientPropIds.length ||
      ownerIds.length ||
      dateFrom ||
      dateTo ||
      sections.length ||
      sourceFiles.length ||
      search.trim(),
  );

  function clearFilters() {
    setKinds(DEFAULT_TYPE_KINDS);
    setPropertyStatuses(['active']);
    setAlertFilters([]);
    setPropertyIds([]);
    setClientPropIds([]);
    setOwnerIds([]);
    setDateFrom(undefined);
    setDateTo(undefined);
    setSections([]);
    setSourceFiles([]);
    setSearch('');
    setPage(1);
  }

  function openEdit(row: Transaction) {
    const ownerId =
      properties.find((property) => property.id === row.property_id)?.owner_id ?? '';
    setEditForm(rowToEditForm(row, ownerId));
    setEditError(null);
    setShowForm(false);
    setShowDepositForm(false);
    setShowUpload(false);
  }

  function cancelEdit() {
    setEditForm(null);
    setEditError(null);
  }

  function saveEdit() {
    if (!editForm) return;
    if (!editForm.owner_id || !editForm.property_id) {
      setEditError(validationError('Please choose an owner and a property.'));
      return;
    }
    if (
      !editForm.transaction_date ||
      !editForm.amount ||
      !Number.isFinite(Number(editForm.amount)) ||
      Number(editForm.amount) === 0
    ) {
      setEditError(validationError('Please enter a date and a non-zero amount.'));
      return;
    }
    if (editForm.kind === 'expense' && editForm.payment_method === 'credit_card' && !editForm.card_last4) {
      setEditError(validationError('Please select a credit card.'));
      return;
    }
    updateTransactionMutation.mutate(editForm);
  }

  function requestDelete(kind: TransactionKind, id: string) {
    deleteTransactionMutation.mutate({ kind, id });
  }

  function deleteEdit() {
    if (!editForm) return;
    requestDelete(editForm.kind, editForm.id);
  }

  function closeOcrReview() {
    setOcrReview(null);
    ocrWaitRef.current?.();
    ocrWaitRef.current = null;
  }

  async function reviewReceiptFiles(
    files: File[],
    target: 'expense' | 'deposit' | 'edit',
  ) {
    const receipt = files.find(isReceiptFile);
    if (!receipt) return;
    setOcrBusy(true);
    setFormError(null);
    setEditError(null);
    try {
      const result = await api.ocrReceipt(
        receipt,
        target === 'deposit' ? 'deposit' : target === 'expense' ? 'expense' : 'auto',
      );
      const current: OcrCurrentValues =
        target === 'expense'
          ? {
              property: form.property_id,
              transaction_date: form.transaction_date ?? '',
              amount: form.amount ?? '',
              invoice_number: form.invoice_number ?? '',
              notes: form.description ?? '',
              vendor_name: form.vendor_name ?? '',
              category: form.category ?? '',
              source: form.source ?? '',
              payment_method: form.payment_method ?? '',
            }
          : target === 'deposit'
            ? {
                property: depositForm.property_id,
                transaction_date: depositForm.transaction_date ?? '',
                amount: depositForm.amount ?? '',
                invoice_number: depositForm.invoice_number ?? '',
                notes: depositForm.description ?? '',
                source: depositForm.source ?? '',
              }
            : {
                property: editForm?.property_id ?? '',
                transaction_date: editForm?.transaction_date ?? '',
                amount: editForm?.amount ?? '',
                invoice_number: editForm?.invoice_number ?? '',
                notes: editForm?.notes ?? '',
                vendor_name: editForm?.company ?? '',
                category: editForm?.section ?? '',
                source: editForm?.source ?? '',
                payment_method: editForm?.payment_method ?? '',
              };
      const fields: OcrFieldKey[] =
        target === 'deposit'
          ? ['property', 'transaction_date', 'amount', 'invoice_number', 'notes', 'source']
          : [
              'property',
              'transaction_date',
              'amount',
              'invoice_number',
              'notes',
              'vendor_name',
              'category',
              'source',
              'payment_method',
            ];
      setOcrReview({ target, result, current, fields });
      setOcrBusy(false);
      await new Promise<void>((resolve) => {
        ocrWaitRef.current = resolve;
      });
    } catch (error) {
      if (target === 'edit') setEditError(error);
      else setFormError(error);
    } finally {
      setOcrBusy(false);
    }
  }

  function applyOcrFields(selected: OcrFieldKey[]) {
    if (!ocrReview) return;
    const { result, target } = ocrReview;
    const property = result.property_id
      ? properties.find((item) => item.id === result.property_id)
      : undefined;
    if (target === 'expense') {
      setForm((current) => ({
        ...current,
        property_id: selected.includes('property') && result.property_id ? result.property_id : current.property_id,
        transaction_date:
          selected.includes('transaction_date') && result.transaction_date
            ? result.transaction_date
            : current.transaction_date,
        amount: selected.includes('amount') && result.amount ? String(result.amount) : current.amount,
        invoice_number:
          selected.includes('invoice_number') && result.invoice_number
            ? result.invoice_number
            : current.invoice_number,
        description: selected.includes('notes') && result.notes ? result.notes : current.description,
        vendor_name:
          selected.includes('vendor_name') && result.vendor_name ? result.vendor_name : current.vendor_name,
        category: selected.includes('category') && result.category ? result.category : current.category,
        source: selected.includes('source') && result.source ? result.source : current.source,
        payment_method:
          selected.includes('payment_method') && result.payment_method
            ? result.payment_method
            : current.payment_method,
        paid_by_resident:
          selected.includes('payment_method') && result.payment_method === 'owner_personal'
            ? true
            : current.paid_by_resident,
      }));
      if (selected.includes('property') && property) setFormOwnerId(property.owner_id);
    } else if (target === 'deposit') {
      setDepositForm((current) => ({
        ...current,
        property_id: selected.includes('property') && result.property_id ? result.property_id : current.property_id,
        transaction_date:
          selected.includes('transaction_date') && result.transaction_date
            ? result.transaction_date
            : current.transaction_date,
        amount: selected.includes('amount') && result.amount ? String(result.amount) : current.amount,
        invoice_number:
          selected.includes('invoice_number') && result.invoice_number
            ? result.invoice_number
            : current.invoice_number,
        description: selected.includes('notes') && result.notes ? result.notes : current.description,
        source: selected.includes('source') && result.source ? result.source : current.source,
      }));
      if (selected.includes('property') && property) setDepositOwnerId(property.owner_id);
    } else {
      patchEdit({
        ...(selected.includes('property') && result.property_id
          ? { property_id: result.property_id, owner_id: property?.owner_id ?? editForm?.owner_id ?? '' }
          : {}),
        ...(selected.includes('transaction_date') && result.transaction_date
          ? { transaction_date: result.transaction_date }
          : {}),
        ...(selected.includes('amount') && result.amount ? { amount: String(result.amount) } : {}),
        ...(selected.includes('invoice_number') && result.invoice_number
          ? { invoice_number: result.invoice_number }
          : {}),
        ...(selected.includes('notes') && result.notes ? { notes: result.notes } : {}),
        ...(selected.includes('vendor_name') && result.vendor_name ? { company: result.vendor_name } : {}),
        ...(selected.includes('category') && result.category ? { section: result.category } : {}),
        ...(selected.includes('source') && result.source ? { source: result.source } : {}),
        ...(selected.includes('payment_method') && result.payment_method
          ? {
              payment_method: result.payment_method,
              paid_by_resident: result.payment_method === 'owner_personal',
            }
          : {}),
      });
    }
    closeOcrReview();
  }

  function patchEdit(patch: Partial<TransactionEditForm>) {
    setEditForm((current) => (current ? { ...current, ...patch } : current));
  }

  function reviewBang(row: Transaction) {
    return (
      <Tooltip content="Incomplete import — click to edit inline.">
        <button
          type="button"
          className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-base font-bold leading-none text-negative hover:bg-rose-500/10"
          aria-label="Needs review — edit transaction"
          onClick={() => openEdit(row)}
        >
          !
        </button>
      </Tooltip>
    );
  }

  function syncEntityFilters(next: TransactionEntityFilters) {
    const cascaded = cascadeEntityFilterValues(properties, next);
    setOwnerIds(cascaded.ownerIds);
    setPropertyIds(cascaded.propertyIds);
    setClientPropIds(cascaded.clientPropIds);
    setDateFrom(next.dateFrom);
    setDateTo(next.dateTo);
    resetPage();
  }

  if (isLoading) return <LoadingState />;
  if (isError) {
    return (
      <ErrorState
        message="We couldn't load transactions. Please try again in a moment."
        error={
          propertiesQuery.error ??
          ownersQuery.error ??
          depositsQuery.error ??
          expensesQuery.error
        }
      />
    );
  }

  function prefillOwnerProperty() {
    const property =
      propertyIds.length === 1
        ? properties.find((item) => item.id === propertyIds[0])
        : undefined;
    const ownerId =
      ownerIds.length === 1 ? ownerIds[0] : property?.owner_id ?? '';
    return {
      ownerId,
      propertyId: property?.id ?? '',
    };
  }

  const filterProperty =
    propertyIds.length === 1
      ? properties.find((item) => item.id === propertyIds[0])
      : undefined;
  const filterOwnerId =
    ownerIds.length === 1 ? ownerIds[0] : filterProperty?.owner_id;
  const filterOwner = filterOwnerId
    ? owners.find((item) => item.id === filterOwnerId)
    : undefined;
  const filterContextLabel = [
    filterOwner ? `Owner: ${filterOwner.name}` : null,
    filterProperty
      ? `Property: ${filterProperty.client_prop_id} — ${filterProperty.name}`
      : null,
  ]
    .filter(Boolean)
    .join(' · ');

  function toggleSort(nextKey: TransactionSortKey) {
    if (sortKey === nextKey) {
      setSortDir((current) => (current === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortKey(nextKey);
      setSortDir('desc');
    }
    setPage(1);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-nowrap items-center justify-between gap-3">
        <h2 className="page-heading shrink-0">Transactions</h2>
        <div className="flex flex-nowrap items-center justify-end gap-2 overflow-x-auto">
          <button
            type="button"
            onClick={() => {
              setShowUpload((current) => !current);
              if (!showUpload) {
                setShowForm(false);
                setShowDepositForm(false);
              }
            }}
            className="btn-secondary shrink-0"
          >
            {showUpload ? 'Cancel upload' : 'Import from file'}
          </button>
          <button
            type="button"
            onClick={() => {
              setShowForm((current) => {
                const next = !current;
                if (next) {
                  const prefill = prefillOwnerProperty();
                  setForm({ ...makeEmptyForm(), property_id: prefill.propertyId });
                  setFormOwnerId(prefill.ownerId);
                  setFormError(null);
                  setShowDepositForm(false);
                  setShowUpload(false);
                }
                return next;
              });
            }}
            className="btn-primary shrink-0"
          >
            {showForm ? 'Cancel' : 'Add expense'}
          </button>
          <button
            type="button"
            onClick={() => {
              setShowDepositForm((current) => {
                const next = !current;
                if (next) {
                  const prefill = prefillOwnerProperty();
                  setDepositForm({
                    ...makeEmptyDepositForm(),
                    property_id: prefill.propertyId,
                  });
                  setDepositOwnerId(prefill.ownerId);
                  setFormError(null);
                  setShowForm(false);
                  setShowUpload(false);
                }
                return next;
              });
            }}
            className="btn-primary shrink-0"
          >
            {showDepositForm ? 'Cancel' : 'Add advance'}
          </button>
          <button
            type="button"
            onClick={() => {
              void handleExportCsv();
            }}
            disabled={exportingCsv || isLoading}
            className="btn-secondary shrink-0"
          >
            {exportingCsv ? 'Exporting…' : 'Export CSV'}
          </button>
        </div>
      </div>

      {filterContextLabel ? (
        <p className="text-sm text-slate-600 dark:text-slate-300">{filterContextLabel}</p>
      ) : null}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card
          title="Inflow"
          value={formatCurrency(depositTotal)}
          subtitle={`${depositCount} row(s) · ${inflowSubtitle}`}
          tooltip="Matches Excel Dashboard Inflow (sum of Inflow column). Rental income can be filtered in the list but is never included in this total."
        />
        <Card
          title="Expenses"
          value={formatCurrency(expenseTotal)}
          subtitle={`${expenseTotalCount} row(s) · ${expenseSubtitle}`}
          tooltip="Matches Excel Dashboard Expenses (sum of Amount column). He/She paid can be filtered in the list but is never included in this total. Credit-card imports are included in the app but not on the Excel Dashboard."
        />
        <Card
          title="Balance"
          value={formatCurrency(netTotal)}
          subtitle="Inflow minus Expenses (excludes Rental / He-She)"
          tooltip="Same as Excel Dashboard Balance: Inflow − Expenses. Rental income and He/She paid are excluded even when filtered."
        />
        <Card
          title="Matching"
          value={total}
          subtitle={
            outsideSelectedCount > 0
              ? `${moneyRowCount} in Inflow/Expenses + ${outsideSelectedCount} outside totals`
              : `${moneyRowCount} = Inflow + Expenses rows`
          }
          tooltip="Matching is Inflow rows + Expenses rows, plus Rental / He-She / Owner-paid when those Type filters are selected. Money totals still exclude those labels."
        />
      </section>

      {showUpload ? (
        <TransactionUploadPanel
          properties={properties}
          onClose={() => setShowUpload(false)}
        />
      ) : null}

      {showDepositForm ? (
        <section className="panel p-4">
          <h3 className="subheading">New advance</h3>
          <p className="mt-1 text-sm text-muted">
            Fields use the same names as your Excel sheet (Section, Notes, Method, Company).
          </p>
          <form
            className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3"
            onSubmit={(event) => {
              event.preventDefault();
              if (
                !depositOwnerId ||
                !depositForm.property_id ||
                !depositForm.transaction_date ||
                !depositForm.amount
              ) {
                setFormError(
                  validationError('Please choose an owner, property, date, and amount.'),
                );
                return;
              }
              createDepositMutation.mutate({
                ...depositForm,
                category: depositForm.category?.trim() || 'Inflow',
                source: depositForm.source?.trim() || '',
                invoice_number: depositForm.invoice_number?.trim() || undefined,
                payment_method: depositForm.payment_method || 'company_account',
                vendor_name: depositForm.vendor_name?.trim() || undefined,
                description: depositForm.description?.trim() || undefined,
              });
            }}
          >
            <OwnerPropertyFields
              owners={owners}
              properties={properties}
              ownerId={depositOwnerId}
              propertyId={depositForm.property_id}
              onChange={(next) => {
                setDepositOwnerId(next.ownerId);
                setDepositForm((current) => ({
                  ...current,
                  property_id: next.propertyId,
                }));
              }}
            />
            <DateInputDMY
              label="Date"
              required
              value={depositForm.transaction_date || undefined}
              onChange={(iso) =>
                setDepositForm((current) => ({
                  ...current,
                  transaction_date: iso ?? '',
                }))
              }
            />
            <label className="text-sm">
              <span className="label-text">
                <Tooltip content="Excel Inflow column — money entering the company float.">
                  Amount
                </Tooltip>
              </span>
              <input
                required
                type="number"
                min="0.01"
                step="0.01"
                className="field"
                value={depositForm.amount}
                onChange={(event) =>
                  setDepositForm((current) => ({
                    ...current,
                    amount: event.target.value,
                  }))
                }
              />
            </label>
            <label className="text-sm">
              <span className="label-text">
                <Tooltip content="Excel Section — what the inflow is for.">Section</Tooltip>
              </span>
              <input
                list="deposit-section-suggestions"
                type="text"
                className="field"
                placeholder="e.g. Owner inflow"
                value={depositForm.category ?? ''}
                onChange={(event) =>
                  setDepositForm((current) => ({
                    ...current,
                    category: event.target.value,
                  }))
                }
              />
              <datalist id="deposit-section-suggestions">
                {SECTION_SUGGESTIONS.map((item) => (
                  <option key={item} value={item} />
                ))}
              </datalist>
            </label>
            <label className="text-sm">
              <span className="label-text">
                <Tooltip content="How the money was received — cash, bank, or another method.">
                  Received with
                </Tooltip>
              </span>
              <PaidWithSelect
                cards={[]}
                showCardOption={false}
                paymentMethod={depositForm.payment_method ?? 'company_account'}
                onChange={(next) =>
                  setDepositForm((current) => ({
                    ...current,
                    payment_method: next.payment_method,
                  }))
                }
              />
            </label>
            <label className="text-sm">
              <span className="label-text">
                <Tooltip content="Excel Company — payer or counterparty name.">
                  Company
                </Tooltip>
              </span>
              <input
                type="text"
                className="field"
                placeholder="Payer / company name"
                value={depositForm.vendor_name ?? ''}
                onChange={(event) =>
                  setDepositForm((current) => ({
                    ...current,
                    vendor_name: event.target.value,
                  }))
                }
              />
            </label>
            <label className="text-sm flex items-end gap-2 pb-2">
              <input
                type="checkbox"
                checked={Boolean(depositForm.is_rental_income)}
                onChange={(event) =>
                  setDepositForm((current) => ({
                    ...current,
                    is_rental_income: event.target.checked,
                    is_payback: event.target.checked ? false : current.is_payback,
                  }))
                }
              />
              <span className="label-text mb-0">
                <Tooltip content="Mark as rental income (tracked rent, not company-float inflow).">
                  Rental income
                </Tooltip>
              </span>
            </label>
            <label className="text-sm flex items-end gap-2 pb-2">
              <input
                type="checkbox"
                checked={Boolean(depositForm.is_payback)}
                onChange={(event) =>
                  setDepositForm((current) => ({
                    ...current,
                    is_payback: event.target.checked,
                    is_rental_income: event.target.checked
                      ? false
                      : current.is_rental_income,
                    payback_of_expense_id: event.target.checked
                      ? current.payback_of_expense_id
                      : null,
                  }))
                }
              />
              <span className="label-text mb-0">
                <Tooltip content="Bank refund or partial return. Kept as its own advance.">
                  Payback
                </Tooltip>
              </span>
            </label>
            {depositForm.is_payback ? (
            <label className="text-sm">
                <span className="label-text">Original expense (optional)</span>
                <select
                  className="field"
                  value={depositForm.payback_of_expense_id ?? ''}
                  onChange={(event) =>
                    setDepositForm((current) => ({
                      ...current,
                      payback_of_expense_id: event.target.value || null,
                    }))
                  }
                >
                  <option value="">Not linked</option>
                  {paybackExpenses.map((expense) => (
                    <option key={expense.id} value={expense.id}>
                      {formatCurrency(expense.amount)} · {expense.transaction_date ?? '—'} ·{' '}
                      {expense.property_name}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
            <label className="text-sm">
              <span className="label-text">
                <Tooltip content="Optional free text. Leave blank if there is no source.">
                  Source
                </Tooltip>
              </span>
              <input
                type="text"
                className="field"
                placeholder="Optional source"
                value={depositForm.source ?? ''}
                onChange={(event) =>
                  setDepositForm((current) => ({
                    ...current,
                    source: event.target.value,
                  }))
                }
              />
            </label>
            <label className="text-sm">
              <span className="label-text">
                <Tooltip content="Excel Reciept / invoice number. Optional.">
                  Invoice number
                </Tooltip>
              </span>
              <input
                type="text"
                className="field"
                placeholder="Optional invoice number"
                value={depositForm.invoice_number ?? ''}
                onChange={(event) =>
                  setDepositForm((current) => ({
                    ...current,
                    invoice_number: event.target.value,
                  }))
                }
              />
            </label>
            <label className="text-sm md:col-span-2 xl:col-span-3">
              <span className="label-text">
                <Tooltip content="Excel Notes — free text about the row.">Notes</Tooltip>
              </span>
              <input
                type="text"
                className="field"
                placeholder="Optional notes"
                value={depositForm.description ?? ''}
                onChange={(event) =>
                  setDepositForm((current) => ({
                    ...current,
                    description: event.target.value,
                  }))
                }
              />
            </label>
            <div className="md:col-span-2 xl:col-span-3">
              <TransactionAttachmentsField
                kind="deposit"
                pendingFiles={depositFiles}
                onPendingFilesChange={setDepositFiles}
                onReceiptFiles={(files) => reviewReceiptFiles(files, 'deposit')}
              />
            </div>
            {formError && showDepositForm ? (
              <div className="md:col-span-2 xl:col-span-3">
                <InlineError error={formError} />
              </div>
            ) : null}
            <div className="md:col-span-2 xl:col-span-3">
              <button
                type="submit"
                disabled={createDepositMutation.isPending}
                className="btn-primary"
              >
                {createDepositMutation.isPending ? 'Saving...' : 'Save advance'}
              </button>
            </div>
          </form>
        </section>
      ) : null}

      {showForm ? (
        <section className="panel p-4">
          <h3 className="subheading">New expense</h3>
          <p className="mt-1 text-sm text-muted">
            Fields use the same names as your Excel sheet (Section, Notes, Method, Company).
          </p>
          <form
            className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3"
            onSubmit={(event) => {
              event.preventDefault();
              if (!formOwnerId || !form.property_id || !form.transaction_date || !form.amount) {
                setFormError(
                  validationError('Please choose an owner, property, date, and amount.'),
                );
                return;
              }
              if (form.payment_method === 'credit_card' && !form.card_last4) {
                setFormError(validationError('Please select a credit card.'));
                return;
              }
              const section = form.category.trim() || 'other';
              createMutation.mutate({
                ...form,
                category: section,
                description: form.description?.trim()
                  ? `${section} | ${form.description.trim()}`
                  : section,
                vendor_name: form.vendor_name?.trim() || undefined,
                source: form.source?.trim() || '',
                invoice_number: form.invoice_number?.trim() || undefined,
                payment_method: form.payment_method || 'company_account',
                card_last4:
                  form.payment_method === 'credit_card' ? form.card_last4 || null : null,
                paid_by_resident: Boolean(form.paid_by_resident),
                paid_by_owner: Boolean(form.paid_by_owner),
              });
            }}
      >
            <OwnerPropertyFields
              owners={owners}
              properties={properties}
              ownerId={formOwnerId}
              propertyId={form.property_id}
              onChange={(next) => {
                setFormOwnerId(next.ownerId);
                setForm((current) => ({ ...current, property_id: next.propertyId }));
              }}
            />
            <DateInputDMY
              label="Date"
              required
              value={form.transaction_date || undefined}
              onChange={(iso) =>
                setForm((current) => ({ ...current, transaction_date: iso ?? '' }))
              }
            />
        <label className="text-sm">
              <span className="label-text">
                <Tooltip content="Excel Amount column — money leaving the company float.">
                  Amount
                </Tooltip>
              </span>
              <input
                required
                type="number"
                min="0.01"
                step="0.01"
                className="field"
                value={form.amount}
                onChange={(event) =>
                  setForm((current) => ({ ...current, amount: event.target.value }))
                }
              />
            </label>
            <label className="text-sm">
              <span className="label-text">
                <Tooltip content="Excel Section — what the expense is for.">Section</Tooltip>
              </span>
              <input
                list="section-suggestions"
                type="text"
                className="field"
                placeholder="e.g. Cleaning"
                value={form.category}
                onChange={(event) =>
                  setForm((current) => ({ ...current, category: event.target.value }))
                }
              />
              <datalist id="section-suggestions">
                {SECTION_SUGGESTIONS.map((item) => (
                  <option key={item} value={item} />
                ))}
              </datalist>
            </label>
            <div className="text-sm">
              <span className="label-text">
                <Tooltip content="How this was paid — Leumi account, credit card, He/She paid, cash, or check.">
                  Paid with
                </Tooltip>
              </span>
              <PaidWithSelect
                cards={creditCards}
                expenseOptions
                paymentMethod={form.payment_method}
                cardLast4={form.card_last4}
                paidByResident={Boolean(form.paid_by_resident)}
                paidByOwner={Boolean(form.paid_by_owner)}
                onChange={(next) =>
                  setForm((current) => ({
                    ...current,
                    payment_method: next.payment_method,
                    card_last4: next.card_last4,
                    paid_by_resident: Boolean(next.paid_by_resident),
                    paid_by_owner: Boolean(next.paid_by_owner),
                  }))
                }
              />
              {creditCards.filter((card) => card.is_active).length === 0 ? (
                <p className="mt-1 text-xs muted-text">
                  Add cards on the Credit cards tab to pick one here.
                </p>
              ) : null}
            </div>
            <label className="text-sm">
              <span className="label-text">
                <Tooltip content="Excel Company — vendor or payee name.">Company</Tooltip>
              </span>
          <input
                type="text"
                className="field"
                placeholder="Vendor / company name"
                value={form.vendor_name ?? ''}
                onChange={(event) =>
                  setForm((current) => ({ ...current, vendor_name: event.target.value }))
                }
          />
            </label>
            <label className="text-sm">
              <span className="label-text">
                <Tooltip content="Optional free text. Leave blank if there is no source.">
                  Source
                </Tooltip>
              </span>
              <input
                type="text"
                className="field"
                placeholder="Optional source"
                value={form.source ?? ''}
                onChange={(event) =>
                  setForm((current) => ({ ...current, source: event.target.value }))
                }
              />
            </label>
            <label className="text-sm">
              <span className="label-text">
                <Tooltip content="Excel Reciept / invoice number. Optional.">
                  Invoice number
                </Tooltip>
              </span>
              <input
                type="text"
                className="field"
                placeholder="Optional invoice number"
                value={form.invoice_number ?? ''}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    invoice_number: event.target.value,
                  }))
                }
              />
            </label>
            <label className="text-sm md:col-span-2 xl:col-span-3">
              <span className="label-text">
                <Tooltip content="Excel Notes — free text about the row.">Notes</Tooltip>
              </span>
              <input
                type="text"
                className="field"
                placeholder="Optional notes"
                value={form.description ?? ''}
                onChange={(event) =>
                  setForm((current) => ({ ...current, description: event.target.value }))
                }
              />
            </label>
            <div className="md:col-span-2 xl:col-span-3">
              <TransactionAttachmentsField
                kind="expense"
                pendingFiles={expenseFiles}
                onPendingFilesChange={setExpenseFiles}
                onReceiptFiles={(files) => reviewReceiptFiles(files, 'expense')}
              />
            </div>
            {formError && showForm ? (
              <div className="md:col-span-2 xl:col-span-3">
                <InlineError error={formError} />
              </div>
            ) : null}
            <div className="md:col-span-2 xl:col-span-3">
              <button type="submit" disabled={createMutation.isPending} className="btn-primary">
                {createMutation.isPending ? 'Saving...' : 'Save expense'}
              </button>
            </div>
          </form>
        </section>
      ) : null}

      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-medium text-slate-600 dark:text-slate-300">Filters</p>
        <button
          type="button"
          className="btn-secondary text-xs"
          disabled={!hasActiveFilters}
          onClick={clearFilters}
        >
          Clear
        </button>
      </div>

      <section className="filter-panel md:grid-cols-2 xl:grid-cols-4">
        <TransactionFilterFields
          value={{
            ownerIds,
            propertyIds,
            clientPropIds,
            dateFrom,
            dateTo,
          }}
          onChange={syncEntityFilters}
          ownerOptions={cascadedFilterOptions.ownerOptions}
          propertyOptions={cascadedFilterOptions.propertyOptions}
          propIdOptions={cascadedFilterOptions.propIdOptions}
          showAmounts={false}
          onSyncFromProperties={(nextPropertyIds) => ({
            propertyIds: nextPropertyIds,
            clientPropIds: syncClientPropIdsFromProperties(nextPropertyIds, properties),
          })}
          onSyncFromPropIds={(nextPropIds) => ({
            clientPropIds: nextPropIds,
            propertyIds: syncPropertyIdsFromPropIds(nextPropIds, properties),
          })}
          prepend={
            <>
              <TableSearchField
                value={search}
                onChange={(next) => {
                  setSearch(next);
                  resetPage();
                }}
                placeholder="Prop ID, owner, notes, amount, section…"
              />
              <SearchableMultiSelect
                label="Property status"
                tip="Show transactions for active and/or inactive properties. Default is active only."
                options={propertyStatusOptions}
                selected={propertyStatuses}
                onChange={(next) => {
                  const statuses = next as PropertyStatusFilter[];
                  setPropertyStatuses(statuses);
                  const pruned = pruneEntityFiltersByStatus(
                    properties,
                    statuses,
                    propertyIds,
                  );
                  setPropertyIds(pruned.propertyIds);
                  setClientPropIds(pruned.clientPropIds);
              resetPage();
            }}
                placeholder="All statuses"
                searchPlaceholder="Search status…"
              />
              <SearchableMultiSelect
                label="Type"
                tip="Advance/Expense match Excel Inflow/Amount. Rental, He/She, Owner paid, Bank statement, Nearly CC, and Created from verification are separate lanes you can filter."
                options={typeOptions}
                selected={kinds}
                onChange={(next) => {
                  setKinds(next as TypeFilterKind[]);
                  resetPage();
                }}
                placeholder="All types"
                searchPlaceholder="Search type…"
              />
              <SearchableMultiSelect
                label="Alerts"
                tip="Filter to incomplete import rows (missing date and/or amount). Those also appear under Alerts until dismissed or fixed."
                options={alertOptions}
                selected={alertFilters}
                onChange={(next) => {
                  setAlertFilters(next as AlertFilterKind[]);
                  resetPage();
                }}
                placeholder="All rows"
                searchPlaceholder="Search alerts…"
              />
            </>
          }
          append={
            <>
              <SearchableMultiSelect
                label="Section"
                tip="Excel Section — select one or more."
                options={sectionOptions}
                selected={sections}
                onChange={(next) => {
                  setSections(next);
              resetPage();
            }}
                placeholder="All sections"
                searchPlaceholder="Search section…"
              />
              <SearchableMultiSelect
                label="Source file"
                tip="Original import/upload filename for the row."
                options={sourceFileOptions}
                selected={sourceFiles}
                onChange={(next) => {
                  setSourceFiles(next);
                  resetPage();
                }}
                placeholder="All source files"
                searchPlaceholder="Search file…"
              />
            </>
          }
        />
      </section>

      <section className="panel overflow-hidden">
        {editError && !editForm ? (
          <div className="px-5 pt-4">
            <InlineError error={editError} />
          </div>
        ) : null}
        <div className="w-full min-w-0 overflow-x-auto">
          <table className="table-shell table-shell-wide">
            <TransactionTableColgroup actionsColWidth="w-[9%]" />
            <TransactionTableHeader
              sortKey={sortKey}
              sortDir={sortDir}
              onSort={toggleSort}
            />
            <tbody>
              {items.map((row) => {
                const isEditing =
                  editForm?.id === row.id && editForm.kind === row.kind && editForm != null;
                const isHighlighted =
                  highlightId === row.id &&
                  (!highlightKind || highlightKind === row.kind);
                return (
                  <Fragment key={`${row.kind}-${row.id}`}>
                    <tr
                      id={`txn-${row.kind}-${row.id}`}
                      className={`${transactionRowClassName(row)}${
                        isEditing || isHighlighted ? ' table-row-selected' : ''
                      }${isHighlighted ? ' table-row-highlight' : ''}`}
                    >
                      <TransactionDisplayCells
                        row={row}
                        reviewMarker={row.needs_review ? reviewBang(row) : null}
                        actions={
                          <div className="flex items-center gap-1">
                            {isEditing ? (
                              <Tooltip content="Close" hideHint>
                                <button
                                  type="button"
                                  className="btn-icon"
                                  onClick={cancelEdit}
                                  aria-label="Close edit"
                                >
                                  <svg
                                    xmlns="http://www.w3.org/2000/svg"
                                    viewBox="0 0 20 20"
                                    fill="currentColor"
                                    className="h-4 w-4"
                                    aria-hidden="true"
                                  >
                                    <path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z" />
                                  </svg>
                                </button>
                              </Tooltip>
                            ) : (
                              <>
                                <Tooltip content="Edit" hideHint>
                                  <button
                                    type="button"
                                    className="btn-icon"
                                    onClick={() => openEdit(row)}
                                    aria-label="Edit transaction"
                                  >
                                    <svg
                                      xmlns="http://www.w3.org/2000/svg"
                                      viewBox="0 0 20 20"
                                      fill="currentColor"
                                      className="h-4 w-4"
                                      aria-hidden="true"
                                    >
                                      <path d="m2.695 14.762-1.262 3.155a.5.5 0 0 0 .65.65l3.155-1.262a4 4 0 0 0 1.343-.886L17.5 5.501a2.121 2.121 0 0 0-3-3L3.58 13.419a4 4 0 0 0-.885 1.343Z" />
                                    </svg>
                                  </button>
                                </Tooltip>
                                {row.client_prop_id === 'AWAITING' ? (
                                  <>
                                    <ConfirmButton
                                      label="Write off to Buffer"
                                      confirmLabel="Write off"
                                      disabled={
                                        writeOffAwaitingMutation.isPending ||
                                        recordAwaitingReturnMutation.isPending ||
                                        deleteTransactionMutation.isPending
                                      }
                                      pending={
                                        writeOffAwaitingMutation.isPending &&
                                        writeOffAwaitingMutation.variables?.id === row.id
                                      }
                                      onConfirm={() => writeOffAwaitingMutation.mutate(row)}
                                    />
                                    {row.kind === 'expense' ? (
                                      <ConfirmButton
                                        label="Record return"
                                        confirmLabel="Record"
                                        disabled={
                                          writeOffAwaitingMutation.isPending ||
                                          recordAwaitingReturnMutation.isPending ||
                                          deleteTransactionMutation.isPending
                                        }
                                        pending={
                                          recordAwaitingReturnMutation.isPending &&
                                          recordAwaitingReturnMutation.variables === row.id
                                        }
                                        onConfirm={() =>
                                          recordAwaitingReturnMutation.mutate(row.id)
                                        }
                                      />
                                    ) : null}
                                  </>
                                ) : null}
                                <ConfirmButton
                                  label="Delete"
                                  confirmLabel="Click again to delete"
                                  icon={<TrashIcon />}
                                  disabled={
                                    writeOffAwaitingMutation.isPending ||
                                    recordAwaitingReturnMutation.isPending ||
                                    deleteTransactionMutation.isPending
                                  }
                                  pending={
                                    deleteTransactionMutation.isPending &&
                                    deleteTransactionMutation.variables?.id === row.id
                                  }
                                  onConfirm={() => requestDelete(row.kind, row.id)}
                                />
                              </>
                            )}
                            <Tooltip content="Feedback" hideHint>
                              <button
                                type="button"
                                className="btn-icon"
                                onClick={() =>
                                  openFeedback({
                                    initialMessage: formatTransactionFeedback(row),
                                  })
                                }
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
                          </div>
                        }
                      />
                    </tr>
                    {isEditing ? (
                      <tr className="bg-slate-50/80 dark:bg-slate-900/40">
                        <td colSpan={15} className="p-0">
                          <div className="box-border max-w-full px-4 py-4">
                            <div className="grid max-w-full gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                              <OwnerPropertyFields
                                owners={owners}
                                properties={properties}
                                ownerId={editForm.owner_id}
                                propertyId={editForm.property_id}
                                onChange={(next) =>
                                  patchEdit({
                                    owner_id: next.ownerId,
                                    property_id: next.propertyId,
                                  })
                                }
                              />
                              <DateInputDMY
                                label="Date"
                                value={editForm.transaction_date}
                                onChange={(iso) => patchEdit({ transaction_date: iso })}
                                className="text-sm min-w-0"
                              />
                              <label className="text-sm min-w-0">
                                <span className="label-text">Amount</span>
                                <input
                                  type="number"
                                  step="0.01"
                                  className="field"
                                  value={editForm.amount}
                                  onChange={(event) => patchEdit({ amount: event.target.value })}
                                />
        </label>
                              {row.kind === 'expense' ? (
                                <>
                                  <label className="text-sm min-w-0">
                                    <span className="label-text">Section</span>
          <input
                                      list="inline-section-suggestions"
                                      type="text"
            className="field"
                                      value={editForm.section}
                                      onChange={(event) =>
                                        patchEdit({ section: event.target.value })
                                      }
          />
        </label>
                                  <div className="text-sm min-w-0">
                                    <span className="label-text">Paid with</span>
                                    <PaidWithSelect
                                      cards={creditCards}
                                      expenseOptions
                                      paymentMethod={editForm.payment_method}
                                      cardLast4={editForm.card_last4}
                                      paidByResident={editForm.paid_by_resident}
                                      paidByOwner={editForm.paid_by_owner}
                                      onChange={(next) =>
                                        patchEdit({
                                          payment_method: next.payment_method,
                                          card_last4: next.card_last4,
                                          paid_by_resident: Boolean(next.paid_by_resident),
                                          paid_by_owner: Boolean(next.paid_by_owner),
                                        })
                                      }
                                    />
                                  </div>
                                  <label className="text-sm min-w-0">
                                    <span className="label-text">Company</span>
          <input
                                      type="text"
            className="field"
                                      value={editForm.company}
                                      onChange={(event) =>
                                        patchEdit({ company: event.target.value })
                                      }
          />
        </label>
          </>
                              ) : (
                                <>
                                  <label className="text-sm flex items-end gap-2 pb-2 min-w-0">
                                    <input
                                      type="checkbox"
                                      checked={editForm.is_rental_income}
                                      onChange={(event) =>
                                        patchEdit({
                                          is_rental_income: event.target.checked,
                                          is_payback: event.target.checked
                                            ? false
                                            : editForm.is_payback,
                                        })
                                      }
                                    />
                                    <span className="label-text mb-0">Rental income</span>
                                  </label>
                                  <label className="text-sm flex items-end gap-2 pb-2 min-w-0">
                                    <input
                                      type="checkbox"
                                      checked={editForm.is_payback}
                                      onChange={(event) =>
                                        patchEdit({
                                          is_payback: event.target.checked,
                                          is_rental_income: event.target.checked
                                            ? false
                                            : editForm.is_rental_income,
                                          payback_of_expense_id: event.target.checked
                                            ? editForm.payback_of_expense_id
                                            : null,
                                        })
                                      }
                                    />
                                    <span className="label-text mb-0">Payback</span>
                                  </label>
                                  {editForm.is_payback ? (
                                    <label className="text-sm min-w-0">
                                      <span className="label-text">Original expense</span>
              <select
                className="field"
                                        value={editForm.payback_of_expense_id ?? ''}
                                        onChange={(event) =>
                                          patchEdit({
                                            payback_of_expense_id:
                                              event.target.value || null,
                                          })
                                        }
                                      >
                                        <option value="">Not linked</option>
                                        {paybackExpenses.map((expense) => (
                                          <option key={expense.id} value={expense.id}>
                                            {formatCurrency(expense.amount)} ·{' '}
                                            {expense.transaction_date ?? '—'} ·{' '}
                                            {expense.property_name}
                  </option>
                ))}
              </select>
            </label>
                                  ) : null}
                                </>
                              )}
                              <label className="text-sm min-w-0">
                                <span className="label-text">Source</span>
                                <input
                                  type="text"
                                  className="field"
                                  placeholder="Optional source"
                                  value={editForm.source}
                                  onChange={(event) => patchEdit({ source: event.target.value })}
                                />
                              </label>
                              <label className="text-sm min-w-0">
                                <span className="label-text">Invoice number</span>
                                <input
                                  type="text"
                                  className="field"
                                  placeholder="Optional invoice number"
                                  value={editForm.invoice_number}
                                  onChange={(event) =>
                                    patchEdit({ invoice_number: event.target.value })
                                  }
                                />
                              </label>
                              <label className="text-sm min-w-0 sm:col-span-2 lg:col-span-3 xl:col-span-4">
                                <span className="label-text">Notes</span>
                                <input
                                  type="text"
                                  className="field"
                                  value={editForm.notes}
                                  onChange={(event) => patchEdit({ notes: event.target.value })}
                                />
                              </label>
                              <div className="sm:col-span-2 lg:col-span-3 xl:col-span-4">
                                <TransactionAttachmentsField
                                  kind={editForm.kind}
                                  transactionId={editForm.id}
                                  onReceiptFiles={(files) => reviewReceiptFiles(files, 'edit')}
                                />
                              </div>
                              {editError ? (
                                <div className="sm:col-span-2 lg:col-span-3 xl:col-span-4">
                                  <InlineError error={editError} />
                                </div>
        ) : null}
                              <div className="flex flex-wrap gap-2 sm:col-span-2 lg:col-span-3 xl:col-span-4">
                                <button
                                  type="button"
                                  className="btn-primary"
                                  disabled={
                                    updateTransactionMutation.isPending ||
                                    deleteTransactionMutation.isPending
                                  }
                                  onClick={saveEdit}
                                >
                                  {updateTransactionMutation.isPending
                                    ? 'Saving…'
                                    : 'Save changes'}
                                </button>
                                <button
                                  type="button"
                                  className="btn-secondary"
                                  disabled={
                                    updateTransactionMutation.isPending ||
                                    deleteTransactionMutation.isPending
                                  }
                                  onClick={cancelEdit}
                                >
                                  Cancel
                                </button>
                                <div className="ml-auto">
                                  <ConfirmButton
                                    label="Delete"
                                    confirmLabel="Confirm delete"
                                    className="btn-danger text-xs"
                                    disabled={
                                      updateTransactionMutation.isPending ||
                                      deleteTransactionMutation.isPending
                                    }
                                    pending={deleteTransactionMutation.isPending}
                                    onConfirm={deleteEdit}
                                  />
                                </div>
                              </div>
                            </div>
                    </div>
                  </td>
                </tr>
                    ) : null}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
          <datalist id="inline-section-suggestions">
            {SECTION_SUGGESTIONS.map((item) => (
              <option key={item} value={item} />
            ))}
          </datalist>
        </div>
        {items.length === 0 ? (
          <div className="p-5">
            <EmptyState message="No transactions match the current filters." />
          </div>
        ) : null}
        <div className="table-footer">
          <span>
            Showing {items.length} of {listedRowCount} loaded
            {total !== listedRowCount ? ` · ${total} match filters` : ''}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page === 1}
              onClick={() => setPage((current) => Math.max(1, current - 1))}
              className="btn-pagination"
            >
              Previous
            </button>
            <span>
              Page {page} / {totalPages}
            </span>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((current) => current + 1)}
              className="btn-pagination"
            >
              Next
            </button>
          </div>
        </div>
      </section>
      {ocrReview ? (
        <ReceiptOcrReview
          result={ocrReview.result}
          current={ocrReview.current}
          fields={ocrReview.fields}
          busy={ocrBusy}
          onApply={applyOcrFields}
          onSkip={closeOcrReview}
        />
      ) : null}
    </div>
  );
}
