import type {
  DepositFilters,
  DepositGap,
  DepositListResponse,
  DepositSummary,
  ExpenseCreate,
  ExpenseFilters,
  ExpenseListResponse,
  ExpenseSummary,
  ExpenseUpdate,
  DepositUpdate,
  OwnerDetail,
  OwnerSummary,
  PeriodFloatResponse,
  Property,
  PropertyDetail,
  TransactionDraft,
  UploadAnalyzeResponse,
  UploadConfirmResponse,
  AlertListResponse,
  AlertSummary,
  AlertResolveRequest,
  AlertItem,
  AlertRule,
  AlertRuleCreate,
  AlertRuleUpdate,
  ReportPreset,
  ReportPresetCreate,
  ReportPresetUpdate,
  FixIncompletePayload,
  FixIncompleteResponse,
  ClientDataStatusResponse,
  ClientDataImportJobAccepted,
  ClientDataImportJobStatus,
} from '../types';
import { AppError, appErrorFromResponse } from '../utils/errors';

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1';
const ADMIN_TOKEN_KEY = 'simplifai_admin_token';

export function getAdminToken(): string | null {
  try {
    return localStorage.getItem(ADMIN_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setAdminToken(token: string | null) {
  try {
    if (token) localStorage.setItem(ADMIN_TOKEN_KEY, token);
    else localStorage.removeItem(ADMIN_TOKEN_KEY);
  } catch {
    // Ignore storage failures (private mode, etc.)
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const token = getAdminToken();
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...init, headers, credentials: 'include' });
  } catch (error) {
    throw new AppError({
      userMessage:
        'We could not reach the server. Check your internet connection and try again.',
      technicalDetail: error instanceof Error ? error.message : String(error),
      reportable: true,
      status: 0,
    });
  }
  if (!response.ok) {
    const detail = await response.text();
    throw appErrorFromResponse(response.status, detail);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  const text = await response.text();
  if (!text) {
    return undefined as T;
  }
  try {
    return JSON.parse(text) as T;
  } catch (error) {
    throw new AppError({
      userMessage: 'The server returned an unexpected response. Please try again.',
      technicalDetail: error instanceof Error ? error.message : String(error),
      reportable: true,
      status: response.status,
    });
  }
}

function toQuery(
  params: Record<string, string | number | boolean | string[] | undefined>,
): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === '') return;
    if (Array.isArray(value)) {
      value.forEach((item) => {
        if (item !== undefined && item !== '') search.append(key, String(item));
      });
      return;
    }
    search.set(key, String(value));
  });
  const query = search.toString();
  return query ? `?${query}` : '';
}

async function fetchAllPages<T>(
  fetchPage: (page: number, pageSize: number) => Promise<{ items: T[]; total: number }>,
  pageSize = 2000,
): Promise<{ items: T[]; total: number }> {
  const first = await fetchPage(1, pageSize);
  const items = [...first.items];
  const total = first.total;
  let page = 2;
  while (items.length < total) {
    const next = await fetchPage(page, pageSize);
    if (!next.items.length) break;
    items.push(...next.items);
    page += 1;
  }
  return { items, total };
}

export const api = {
  adminLogin: (password: string) =>
    request<{ token: string; expires_at: number; role: string }>('/auth/admin/login', {
      method: 'POST',
      body: JSON.stringify({ password }),
    }),
  getAdminSession: () =>
    request<{ authenticated: boolean; role: string | null; configured: boolean }>(
      '/auth/admin/session',
    ),
  getUserSession: () =>
    request<{ authenticated: boolean; username: string | null; email: string | null }>(
      '/auth/session',
    ),
  userLogin: (username: string, password: string) =>
    request<{ authenticated: boolean; username: string | null; email: string | null }>(
      '/auth/login',
      { method: 'POST', body: JSON.stringify({ username, password }) },
    ),
  userLogout: () =>
    request<{ authenticated: boolean }>('/auth/logout', { method: 'POST' }),
  acceptInvite: (token: string, username: string, password: string) =>
    request<{ authenticated: boolean; username: string | null; email: string | null }>(
      '/auth/invites/accept',
      { method: 'POST', body: JSON.stringify({ token, username, password }) },
    ),
  confirmEmail: (token: string) =>
    request<{ message: string }>('/auth/confirm-email', {
      method: 'POST',
      body: JSON.stringify({ token }),
    }),
  forgotPassword: (email: string) =>
    request<{ message: string }>('/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),
  resetPassword: (token: string, password: string) =>
    request<{ message: string }>('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ token, password }),
    }),
  createInvite: (email: string) =>
    request<{ id: string; email: string; expires_at: string; accepted_at: string | null }>(
      '/auth/admin/invites',
      { method: 'POST', body: JSON.stringify({ email }) },
    ),
  listInvites: () =>
    request<Array<{ id: string; email: string; expires_at: string; accepted_at: string | null }>>(
      '/auth/admin/invites',
    ),
  listUsers: () =>
    request<
      Array<{
        id: string;
        username: string;
        email: string;
        email_confirmed: boolean;
        is_active: boolean;
      }>
    >('/auth/admin/users'),
  getTransactionYears: () => request<{ years: number[] }>('/meta/transaction-years'),
  getBankSettings: (bankAccountId?: string | null) => {
    const accountId =
      typeof bankAccountId === 'string' && bankAccountId.trim()
        ? bankAccountId.trim()
        : undefined;
    return request<import('../types').CompanyBankSettings>(
      `/bank-settings${toQuery({ bank_account_id: accountId })}`,
    );
  },
  updateBankSettings: (payload: import('../types').CompanyBankSettingsUpdate) =>
    request<import('../types').CompanyBankSettings>('/bank-settings', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  runBankCutover: (payload: import('../types').BankCutoverRequest) =>
    request<import('../types').BankCutoverResponse>('/bank-settings/cutover', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getBankGap: (
    filters: {
      bank_balance?: string;
      date_to?: string;
      bank_account_id?: string;
    } = {},
  ) =>
    request<import('../types').BankGapResponse>(
      `/bank-settings/gap${toQuery({
        bank_balance: filters.bank_balance,
        date_to: filters.date_to,
        bank_account_id: filters.bank_account_id,
      })}`,
    ),
  parseBankBalance: async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<import('../types').BankBalanceParseResponse>(
      '/bank-settings/parse-bank-balance',
      { method: 'POST', body: form },
    );
  },
  createBankReconcileSession: async (file: File, bankAccountId?: string | null) => {
    const form = new FormData();
    form.append('file', file);
    const q = bankAccountId
      ? `?bank_account_id=${encodeURIComponent(bankAccountId)}`
      : '';
    return request<import('../types').BankReconcileSession>(
      `/bank-settings/reconcile/sessions${q}`,
      { method: 'POST', body: form },
    );
  },
  getBankReconcileSession: (sessionId: string) =>
    request<import('../types').BankReconcileSession>(
      `/bank-settings/reconcile/sessions/${sessionId}`,
    ),
  applyBankReconcileActions: (
    sessionId: string,
    actions: import('../types').BankReconcileAction[],
  ) =>
    request<import('../types').BankReconcileSession>(
      `/bank-settings/reconcile/sessions/${sessionId}/actions`,
      {
        method: 'POST',
        body: JSON.stringify({ actions }),
      },
    ),
  completeBankReconcileSession: (sessionId: string) =>
    request<import('../types').BankReconcileSession>(
      `/bank-settings/reconcile/sessions/${sessionId}/complete`,
      { method: 'POST' },
    ),
  createCcReconcileSession: async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<import('../types').CcReconcileSession>(
      '/bank-settings/cc-reconcile/sessions',
      { method: 'POST', body: form },
    );
  },
  getCcReconcileSession: (sessionId: string) =>
    request<import('../types').CcReconcileSession>(
      `/bank-settings/cc-reconcile/sessions/${sessionId}`,
    ),
  applyCcReconcileActions: (
    sessionId: string,
    actions: import('../types').CcReconcileAction[],
  ) =>
    request<import('../types').CcReconcileSession>(
      `/bank-settings/cc-reconcile/sessions/${sessionId}/actions`,
      {
        method: 'POST',
        body: JSON.stringify({ actions }),
      },
    ),
  completeCcReconcileSession: (sessionId: string) =>
    request<import('../types').CcReconcileSession>(
      `/bank-settings/cc-reconcile/sessions/${sessionId}/complete`,
      { method: 'POST' },
    ),
  getCreditCards: () =>
    request<import('../types').CreditCard[]>('/credit-cards'),
  createCreditCard: (payload: {
    card_last4: string;
    label?: string;
    bank_name?: string;
    is_active?: boolean;
  }) =>
    request<import('../types').CreditCard>('/credit-cards', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateCreditCard: (
    id: string,
    payload: { label?: string; bank_name?: string; is_active?: boolean },
  ) =>
    request<import('../types').CreditCard>(`/credit-cards/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  getVerificationWorkspace: () =>
    request<import('../types').VerificationWorkspace>(
      '/bank-settings/verification-workspace',
    ),
  getVerificationGroupTransactions: (groupId: string) =>
    request<import('../types').VerificationTransactionsResponse>(
      `/bank-settings/verification-groups/${encodeURIComponent(groupId)}/transactions`,
    ),
  getCcPoolTransactions: (status: 'pending' | 'cc_verified') =>
    request<import('../types').VerificationTransactionsResponse>(
      `/bank-settings/cc-pool/transactions${toQuery({ status })}`,
    ),
  getPeriodFloat: (filters: { date_from: string; date_to: string }) =>
    request<PeriodFloatResponse>(
      `/dashboard/period-float${toQuery({
        date_from: filters.date_from,
        date_to: filters.date_to,
      })}`,
    ),
  getOwners: () => request<OwnerSummary[]>('/owners'),
  getOwner: (id: string) => request<OwnerDetail>(`/owners/${id}`),
  createOwner: (payload: {
    name: string;
    contact_email?: string | null;
    contact_phone?: string | null;
    note?: string | null;
  }) =>
    request<OwnerSummary>('/owners', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateOwner: (
    id: string,
    payload: {
      name?: string;
      contact_email?: string | null;
      contact_phone?: string | null;
      note?: string | null;
    },
  ) =>
    request<OwnerSummary>(`/owners/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  getProperties: () => request<Property[]>('/properties'),
  getProperty: (id: string) => request<PropertyDetail>(`/properties/${id}`),
  createProperty: (payload: {
    owner_id: string;
    client_prop_id: string;
    name: string;
    address?: string | null;
    city?: string | null;
    status?: 'active' | 'inactive';
    note?: string | null;
  }) =>
    request<Property>('/properties', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateProperty: (
    id: string,
    payload: {
      owner_id?: string;
      client_prop_id?: string;
      name?: string;
      address?: string | null;
      city?: string | null;
      status?: 'active' | 'inactive';
      note?: string | null;
    },
  ) =>
    request<Property>(`/properties/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  updatePropertyStatus: (id: string, status: 'active' | 'inactive') =>
    request<Property>(`/properties/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),
  getDeposits: (filters: DepositFilters = {}) =>
    request<DepositListResponse>(
      `/deposits${toQuery({
        property_id: filters.property_id,
        property_ids: filters.property_ids,
        client_prop_id: filters.client_prop_id,
        client_prop_ids: filters.client_prop_ids,
        owner_id: filters.owner_id,
        owner_ids: filters.owner_ids,
        property_status: filters.property_status,
        date_from: filters.date_from,
        date_to: filters.date_to,
        min_amount: filters.min_amount,
        max_amount: filters.max_amount,
        source_file: filters.source_file,
        needs_review: filters.needs_review,
        review_reason: filters.review_reason,
        is_rental_income: filters.is_rental_income,
        include_running_balance:
          filters.include_running_balance === false ? false : undefined,
        sort_by: filters.sort_by,
        sort_dir: filters.sort_dir,
        page: filters.page,
        page_size: filters.page_size,
      })}`,
    ),
  getAllDeposits: async (filters: Omit<DepositFilters, 'page' | 'page_size'> = {}) => {
    const result = await fetchAllPages((page, page_size) =>
      api.getDeposits({ ...filters, page, page_size }),
    );
    return {
      items: result.items,
      total: result.total,
      page: 1,
      page_size: result.items.length,
    } satisfies DepositListResponse;
  },
  getDepositSummary: (
    filters: {
      property_id?: string;
      client_prop_id?: string;
      owner_id?: string;
      property_status?: 'active' | 'inactive';
      date_from?: string;
      date_to?: string;
      min_amount?: string;
      max_amount?: string;
      source_file?: string;
      needs_review?: boolean;
      is_rental_income?: boolean;
      include_all?: boolean;
    } = {},
  ) =>
    request<DepositSummary>(
      `/deposits/summary${toQuery({
        property_id: filters.property_id,
        client_prop_id: filters.client_prop_id,
        owner_id: filters.owner_id,
        property_status: filters.property_status,
        date_from: filters.date_from,
        date_to: filters.date_to,
        min_amount: filters.min_amount,
        max_amount: filters.max_amount,
        source_file: filters.source_file,
        needs_review: filters.needs_review,
        is_rental_income: filters.is_rental_income,
        include_all: filters.include_all ? 'true' : undefined,
      })}`,
    ),
  getDepositGaps: (filters: {
    year?: number;
    month?: number;
    date_from?: string;
    date_to?: string;
  } = {}) =>
    request<DepositGap[]>(
      `/deposits/gaps${toQuery({
        year: filters.year,
        month: filters.month,
        date_from: filters.date_from,
        date_to: filters.date_to,
      })}`,
    ),
  postAIQuery: (payload: import('../types').AIQueryRequest | string) => {
    const body =
      typeof payload === 'string'
        ? { question: payload }
        : {
            question: payload.question ?? '',
            ...(payload.filters ? { filters: payload.filters } : {}),
          };
    return request<import('../types').AIQueryResponse>('/ai/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  },
  getExpenses: (filters: ExpenseFilters = {}) =>
    request<ExpenseListResponse>(
      `/expenses${toQuery({
        property_id: filters.property_id,
        property_ids: filters.property_ids,
        client_prop_id: filters.client_prop_id,
        client_prop_ids: filters.client_prop_ids,
        owner_id: filters.owner_id,
        owner_ids: filters.owner_ids,
        property_status: filters.property_status,
        category: filters.category,
        source: filters.source,
        payment_method: filters.payment_method,
        card_last4: filters.card_last4,
        date_from: filters.date_from,
        date_to: filters.date_to,
        min_amount: filters.min_amount,
        max_amount: filters.max_amount,
        source_file: filters.source_file,
        needs_review: filters.needs_review,
        review_reason: filters.review_reason,
        paid_by_resident: filters.paid_by_resident,
        paid_by_owner: filters.paid_by_owner,
        paid_by_company: filters.paid_by_company,
        include_running_balance:
          filters.include_running_balance === false ? false : undefined,
        deferred_only: filters.deferred_only ? true : undefined,
        sort_by: filters.sort_by,
        sort_dir: filters.sort_dir,
        page: filters.page,
        page_size: filters.page_size,
      })}`,
    ),
  getAllExpenses: async (filters: Omit<ExpenseFilters, 'page' | 'page_size'> = {}) => {
    const result = await fetchAllPages((page, page_size) =>
      api.getExpenses({ ...filters, page, page_size }),
    );
    return {
      items: result.items,
      total: result.total,
      page: 1,
      page_size: result.items.length,
    } satisfies ExpenseListResponse;
  },
  getExpenseSummary: (
    filters: {
      property_id?: string;
      client_prop_id?: string;
      owner_id?: string;
      property_status?: 'active' | 'inactive';
      category?: string;
      source?: string;
      payment_method?: string;
      date_from?: string;
      date_to?: string;
      min_amount?: string;
      max_amount?: string;
      source_file?: string;
      needs_review?: boolean;
      paid_by_resident?: boolean;
      paid_by_owner?: boolean;
      paid_by_company?: boolean;
      include_all?: boolean;
    } = {},
  ) =>
    request<ExpenseSummary>(
      `/expenses/summary${toQuery({
        property_id: filters.property_id,
        client_prop_id: filters.client_prop_id,
        owner_id: filters.owner_id,
        property_status: filters.property_status,
        category: filters.category,
        source: filters.source,
        payment_method: filters.payment_method,
        date_from: filters.date_from,
        date_to: filters.date_to,
        min_amount: filters.min_amount,
        max_amount: filters.max_amount,
        source_file: filters.source_file,
        needs_review: filters.needs_review,
        paid_by_resident: filters.paid_by_resident,
        paid_by_owner: filters.paid_by_owner,
        paid_by_company: filters.paid_by_company,
        include_all: filters.include_all ? 'true' : undefined,
      })}`,
    ),
  createExpense: (payload: ExpenseCreate) =>
    request<import('../types').Expense>('/expenses', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  createDeposit: (payload: import('../types').DepositCreate) => {
    const section = (payload.category ?? '').trim() || 'Inflow';
    const notes = (payload.description ?? '').trim();
    const body = {
      property_id: payload.property_id,
      bank_account_id: payload.bank_account_id || null,
      transaction_date: payload.transaction_date,
      amount: payload.amount,
      currency: payload.currency ?? 'ILS',
      reference: payload.vendor_name?.trim() || payload.reference || null,
      description: notes ? `${section} | ${notes}` : section,
      source: (payload.source ?? '').trim(),
      invoice_number: payload.invoice_number?.trim() || null,
      is_rental_income: Boolean(payload.is_rental_income) && !payload.is_payback,
      is_payback: Boolean(payload.is_payback),
      payback_of_expense_id: payload.payback_of_expense_id || null,
    };
    return request<import('../types').Deposit>('/deposits', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  },
  updateExpense: (id: string, payload: ExpenseUpdate) =>
    request<import('../types').Expense>(`/expenses/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateDeposit: (id: string, payload: DepositUpdate) =>
    request<import('../types').Deposit>(`/deposits/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  writeOffExpenseToBuffer: (id: string) =>
    request<import('../types').Expense>(`/expenses/${id}/write-off-to-buffer`, {
      method: 'POST',
    }),
  recordExpenseReturn: (id: string) =>
    request<{
      expense: import('../types').Expense;
      return_deposit: import('../types').Deposit;
    }>(`/expenses/${id}/record-return`, { method: 'POST' }),
  writeOffDepositToBuffer: (id: string) =>
    request<import('../types').Deposit>(`/deposits/${id}/write-off-to-buffer`, {
      method: 'POST',
    }),
  deleteExpense: (id: string) =>
    request<void>(`/expenses/${id}`, {
      method: 'DELETE',
    }),
  deleteDeposit: (id: string) =>
    request<void>(`/deposits/${id}`, {
      method: 'DELETE',
    }),
  ocrReceipt: (file: File, transactionType?: 'deposit' | 'expense' | 'auto') => {
    const form = new FormData();
    form.append('file', file);
    if (transactionType) form.append('transaction_type', transactionType);
    return request<import('../types').ReceiptOcrResult>('/uploads/ocr-receipt', {
      method: 'POST',
      body: form,
    });
  },
  analyzeUpload: (
    file: File,
    options?: {
      propertyId?: string;
      transactionType?: 'deposit' | 'expense' | 'auto';
      uploadKind?: 'receipt' | 'bank_statement' | 'credit_card' | 'auto';
    },
  ) => {
    const form = new FormData();
    form.append('file', file);
    if (options?.propertyId) {
      form.append('property_id', options.propertyId);
    }
    if (options?.transactionType) {
      form.append('transaction_type', options.transactionType);
    }
    if (options?.uploadKind) {
      form.append('upload_kind', options.uploadKind);
    }
    return request<UploadAnalyzeResponse>('/uploads/analyze', {
      method: 'POST',
      body: form,
    });
  },
  listAttachments: (kind: 'deposit' | 'expense', id: string) =>
    request<import('../types').Attachment[]>(`/${kind === 'expense' ? 'expenses' : 'deposits'}/${id}/attachments`),
  addAttachment: (kind: 'deposit' | 'expense', id: string, file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<import('../types').Attachment[]>(
      `/${kind === 'expense' ? 'expenses' : 'deposits'}/${id}/attachments`,
      { method: 'POST', body: form },
    );
  },
  removeAttachment: (kind: 'deposit' | 'expense', id: string, attachmentId: string) =>
    request<import('../types').Attachment[]>(
      `/${kind === 'expense' ? 'expenses' : 'deposits'}/${id}/attachments/${encodeURIComponent(attachmentId)}`,
      { method: 'DELETE' },
    ),
  getUploadFileUrl: (uploadId: string, options?: { download?: boolean }) => {
    const base = `${API_BASE}/uploads/${uploadId}/file`;
    return options?.download ? `${base}?download=1` : base;
  },
  confirmUpload: (uploadId: string, drafts: TransactionDraft[]) =>
    request<UploadConfirmResponse>(`/uploads/${uploadId}/confirm`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ drafts }),
    }),
  getAlerts: (filters: { property_status?: 'active' | 'inactive' | 'all' } = {}) =>
    request<AlertListResponse>(
      `/alerts${toQuery({
        property_status: filters.property_status ?? 'active',
      })}`,
    ),
  getAlertSummary: () => request<AlertSummary>('/alerts/summary'),
  dismissAlert: (alertId: string, payload: { reason?: string } = {}) =>
    request<AlertItem>(`/alerts/${encodeURIComponent(alertId)}/dismiss`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  resolveAlert: (alertId: string, payload: AlertResolveRequest) =>
    request<AlertItem>(`/alerts/${encodeURIComponent(alertId)}/resolve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  fixIncompleteTransaction: (payload: FixIncompletePayload) =>
    request<FixIncompleteResponse>('/alerts/fix-incomplete', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getAlertRules: () => request<AlertRule[]>('/alert-rules'),
  createAlertRule: (payload: AlertRuleCreate) =>
    request<AlertRule>('/alert-rules', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateAlertRule: (ruleId: string, payload: AlertRuleUpdate) =>
    request<AlertRule>(`/alert-rules/${ruleId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteAlertRule: (ruleId: string) =>
    request<void>(`/alert-rules/${ruleId}`, {
      method: 'DELETE',
    }),
  getReportPresets: () => request<ReportPreset[]>('/report-presets'),
  createReportPreset: (payload: ReportPresetCreate) =>
    request<ReportPreset>('/report-presets', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateReportPreset: (presetId: string, payload: ReportPresetUpdate) =>
    request<ReportPreset>(`/report-presets/${presetId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteReportPreset: (presetId: string) =>
    request<void>(`/report-presets/${presetId}`, {
      method: 'DELETE',
    }),
  getClientDataStatus: () => request<ClientDataStatusResponse>('/imports/client-data/status'),
  downloadClientDataSkipReport: async (reportId: string) => {
    const headers = new Headers();
    const token = getAdminToken();
    if (token) headers.set('Authorization', `Bearer ${token}`);
    const response = await fetch(`${API_BASE}/imports/client-data/reports/${reportId}`, {
      headers,
    });
    if (!response.ok) {
      const detail = await response.text();
      throw appErrorFromResponse(response.status, detail);
    }
    const blob = await response.blob();
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = `import_skipped_rows_${reportId.slice(0, 8)}.xlsx`;
    link.click();
    URL.revokeObjectURL(link.href);
  },
  submitFeedback: (payload: {
    message: string;
    name?: string;
    email?: string;
    page_url?: string;
  }) =>
    request<{ ok: boolean; detail: string }>('/feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  importClientData: (payload: {
    clientList: File;
    pastClientList?: File;
    management: File;
    bank?: File;
    creditCard1?: File;
    creditCard2?: File;
    reset?: boolean;
    confirmReset?: boolean;
  }) => {
    const form = new FormData();
    form.append('client_list', payload.clientList);
    if (payload.pastClientList) form.append('past_client_list', payload.pastClientList);
    form.append('management', payload.management);
    if (payload.bank) form.append('bank', payload.bank);
    if (payload.creditCard1) form.append('credit_card_1', payload.creditCard1);
    if (payload.creditCard2) form.append('credit_card_2', payload.creditCard2);
    form.append('reset', payload.reset ? 'true' : 'false');
    form.append('confirm_reset', payload.confirmReset ? 'true' : 'false');
    return request<ClientDataImportJobAccepted>('/imports/client-data', {
      method: 'POST',
      body: form,
    });
  },
  getClientDataImportJob: (jobId: string) =>
    request<ClientDataImportJobStatus>(`/imports/client-data/jobs/${jobId}`),
};
