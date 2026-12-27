from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OwnerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=50)
    note: str | None = None


class OwnerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=50)
    note: str | None = None


class OwnerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    contact_email: str | None = None
    contact_phone: str | None = None
    note: str | None = None


class OwnerSummary(OwnerRead):
    property_count: int = 0
    client_prop_ids: list[str] = Field(default_factory=list)
    deposit_count: int = 0
    total_deposits: Decimal = Decimal("0")
    expense_count: int = 0
    total_expenses: Decimal = Decimal("0")
    # Company-float balance (Inflow − Expenses), summed across properties
    balance: Decimal = Decimal("0")
    # Derived: inactive only when the owner has properties and all are inactive
    status: Literal["active", "inactive"] = "active"


class OwnerPropertySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_prop_id: str
    name: str
    address: str | None = None
    city: str | None = None
    status: str
    deposit_count: int = 0
    total_deposits: Decimal = Decimal("0")
    expense_count: int = 0
    total_expenses: Decimal = Decimal("0")
    balance: Decimal = Decimal("0")


class OwnerDetail(OwnerSummary):
    properties: list[OwnerPropertySummary] = Field(default_factory=list)
    recent_deposits: list["DepositRead"] = Field(default_factory=list)
    recent_expenses: list["ExpenseRead"] = Field(default_factory=list)


class BankAccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    bank_name: str
    account_number: str
    currency: str
    label: str | None = None
    property_id: UUID | None = None


class AttachmentRead(BaseModel):
    id: str
    upload_id: UUID
    filename: str
    sort: int
    is_legacy: bool = False


class DepositRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    property_id: UUID
    client_prop_id: str
    property_name: str
    owner_name: str
    bank_account_id: UUID | None = None
    account_number: str | None = None
    transaction_date: date | None = None
    amount: Decimal
    currency: str
    reference: str | None = None
    description: str | None = None
    source: str = ""
    created_at: datetime | None = None
    from_bank_statement: bool = False
    is_rental_income: bool = False
    is_payback: bool = False
    payback_of_expense_id: UUID | None = None
    receipt_ref: str | None = None
    invoice_number: str | None = None
    attachments: list[AttachmentRead] = Field(default_factory=list)
    source_file: str | None = None
    balance_after: Decimal | None = None
    needs_review: bool = False
    review_reasons: str | None = None
    transaction_ref: str | None = None
    bank_verified_at: datetime | None = None
    bank_asmachta: str | None = None
    bank_reconcile_exclude: bool = False


class PropertyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_prop_id: str
    name: str
    address: str | None = None
    city: str | None = None
    status: str
    note: str | None = None
    owner_id: UUID
    owner_name: str
    deposit_count: int = 0
    total_deposits: Decimal = Decimal("0")
    # Company-float totals (same rules as Transactions Net)
    total_incoming: Decimal = Decimal("0")
    total_outgoing: Decimal = Decimal("0")
    net_balance: Decimal = Decimal("0")


class PropertyDetail(PropertyRead):
    owner: OwnerRead
    bank_accounts: list[BankAccountRead] = Field(default_factory=list)
    recent_deposits: list[DepositRead] = Field(default_factory=list)
    recent_expenses: list["ExpenseRead"] = Field(default_factory=list)


class PropertyCreate(BaseModel):
    owner_id: UUID
    client_prop_id: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=255)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    status: Literal["active", "inactive"] = "active"
    note: str | None = None


class PropertyUpdate(BaseModel):
    owner_id: UUID | None = None
    client_prop_id: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    status: Literal["active", "inactive"] | None = None
    note: str | None = None


class DepositListResponse(BaseModel):
    items: list[DepositRead]
    total: int
    page: int
    page_size: int


class DepositSummary(BaseModel):
    total_amount: Decimal
    deposit_count: int
    property_count: int
    missing_deposit_count: int


class DepositGap(BaseModel):
    property_id: UUID
    property_name: str
    owner_name: str
    expected_amount: Decimal
    due_day: int
    period_start: date
    period_end: date
    status: str


class DepositCreate(BaseModel):
    property_id: UUID
    bank_account_id: UUID | None = None
    transaction_date: date
    amount: Decimal = Field(gt=0)
    currency: str = "ILS"
    reference: str | None = None
    description: str | None = None
    source: str = ""
    invoice_number: str | None = Field(default=None, max_length=100)
    is_rental_income: bool = False
    is_payback: bool = False
    payback_of_expense_id: UUID | None = None


class DepositUpdate(BaseModel):
    property_id: UUID | None = None
    bank_account_id: UUID | None = None
    transaction_date: date | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    currency: str | None = None
    reference: str | None = None
    description: str | None = None
    source: str | None = None
    invoice_number: str | None = Field(default=None, max_length=100)
    is_rental_income: bool | None = None
    is_payback: bool | None = None
    payback_of_expense_id: UUID | None = None


class ClientDataImportCounts(BaseModel):
    owners: int = 0
    properties: int = 0
    properties_active: int = 0
    properties_inactive: int = 0
    bank_accounts: int = 0
    expenses: int = 0
    deposits: int = 0


class ClientDataImportResponse(BaseModel):
    reset: bool = False
    files_used: list[str] = Field(default_factory=list)
    owners_created: int = 0
    properties_created: int = 0
    bank_accounts_created: int = 0
    expenses_created: int = 0
    expenses_skipped: int = 0
    deposits_created: int = 0
    deposits_skipped: int = 0
    rows_seen: int = 0
    rows_skipped_empty: int = 0
    needs_review_created: int = 0
    properties_marked_active: int = 0
    properties_marked_inactive: int = 0
    properties_active: int = 0
    properties_inactive: int = 0
    properties_active_ids: list[str] = Field(default_factory=list)
    properties_inactive_ids: list[str] = Field(default_factory=list)
    skipped_row_count: int = 0
    skip_reason_counts: dict[str, int] = Field(default_factory=dict)
    incomplete_reason_counts: dict[str, int] = Field(default_factory=dict)
    skip_report_id: str | None = None
    skip_report_url: str | None = None
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    database_counts: ClientDataImportCounts = Field(default_factory=ClientDataImportCounts)
    verified_deposits: int = 0
    verified_expenses: int = 0
    last_verification_date: date | None = None


class ClientDataStatusResponse(BaseModel):
    database_counts: ClientDataImportCounts
    expected_files: list[str] = Field(default_factory=list)


class ClientDataImportJobAccepted(BaseModel):
    job_id: str
    status: str
    message: str = "Import queued"


class ClientDataImportJobStatus(BaseModel):
    job_id: str
    status: str
    message: str = ""
    error: str | None = None
    reset: bool = False
    files_used: list[str] = Field(default_factory=list)
    result: ClientDataImportResponse | None = None
    created_at: str | None = None
    updated_at: str | None = None


class HealthResponse(BaseModel):
    status: str
    timestamp: datetime


class PeriodRange(BaseModel):
    date_from: date | None = None
    date_to: date | None = None


class DepositQueryIntent(BaseModel):
    query_type: str
    domain: str = "deposits"
    property_id: UUID | None = None
    property_ids: list[UUID] = Field(default_factory=list)
    property_name: str | None = None
    client_prop_id: str | None = None
    client_prop_ids: list[str] = Field(default_factory=list)
    owner_id: UUID | None = None
    owner_ids: list[UUID] = Field(default_factory=list)
    owner_name: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    period_a: PeriodRange | None = None
    period_b: PeriodRange | None = None
    group_by: str | None = None
    year: int | None = None
    month: int | None = None
    min_amount: Decimal | None = None
    max_amount: Decimal | None = None
    category: str | None = None
    source: str | None = None
    payment_method: str | None = None
    search_text: str | None = None
    source_file: str | None = None
    needs_review: bool | None = None
    is_rental_income: bool | None = None
    paid_by_resident: bool | None = None
    paid_by_owner: bool | None = None
    paid_by_company: bool | None = None
    ledger_column: str | None = None


class AIQueryFilters(BaseModel):
    """Structured filters from the AI Query UI; override NL-parsed intent fields."""

    owner_ids: list[UUID] = Field(default_factory=list)
    property_ids: list[UUID] = Field(default_factory=list)
    client_prop_ids: list[str] = Field(default_factory=list)
    date_from: date | None = None
    date_to: date | None = None
    min_amount: Decimal | None = None
    max_amount: Decimal | None = None


class AIQueryRequest(BaseModel):
    question: str = Field(default="", max_length=500)
    filters: AIQueryFilters | None = None


class AIQueryResponse(BaseModel):
    answer: str
    data: list[dict]
    query_used: DepositQueryIntent
    parser: str = "rules"


class TransactionRead(BaseModel):
    """Shared deposit/expense display row (view model — not a DB table)."""

    kind: Literal["deposit", "expense"]
    id: UUID
    property_id: UUID
    transaction_date: date | None = None
    amount: Decimal
    currency: str = "ILS"
    client_prop_id: str
    property_name: str
    owner_name: str
    section: str
    notes: str | None = None
    company: str | None = None
    payment_method: str | None = None
    source: str | None = None
    created_at: datetime | None = None
    receipt_ref: str | None = None
    invoice_number: str | None = None
    attachments: list[AttachmentRead] = Field(default_factory=list)
    source_file: str | None = None
    balance_after: Decimal | None = None
    needs_review: bool = False
    review_reasons: str | None = None
    is_rental_income: bool | None = None
    is_payback: bool | None = None
    payback_of_expense_id: UUID | None = None
    paid_by_resident: bool | None = None
    paid_by_owner: bool | None = None
    paid_by_company: bool | None = None
    ledger_column: str | None = None
    from_bank_statement: bool = False
    transaction_ref: str | None = None
    bank_verified_at: datetime | None = None
    bank_asmachta: str | None = None
    bank_reconcile_exclude: bool | None = None
    cc_verified_at: datetime | None = None
    cc_bank_confirmed_at: datetime | None = None
    cc_settlement_group_id: UUID | None = None
    card_last4: str | None = None
    cc_deferred_until: date | None = None


class ExpenseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    property_id: UUID
    client_prop_id: str
    property_name: str
    owner_name: str
    transaction_date: date | None = None
    amount: Decimal
    currency: str
    category: str
    source: str = ""
    created_at: datetime | None = None
    from_bank_statement: bool = False
    payment_method: str
    vendor_name: str | None = None
    reference: str | None = None
    description: str | None = None
    notes: str | None = None
    receipt_ref: str | None = None
    invoice_number: str | None = None
    attachments: list[AttachmentRead] = Field(default_factory=list)
    source_file: str | None = None
    balance_after: Decimal | None = None
    reconciled: bool = False
    paid_by_resident: bool = False
    paid_by_company: bool = False
    paid_by_owner: bool = False
    ledger_column: str | None = None
    needs_review: bool = False
    review_reasons: str | None = None
    transaction_ref: str | None = None
    bank_verified_at: datetime | None = None
    bank_asmachta: str | None = None
    bank_reconcile_exclude: bool = False
    cc_verified_at: datetime | None = None
    cc_bank_confirmed_at: datetime | None = None
    cc_settlement_group_id: UUID | None = None
    card_last4: str | None = None
    cc_deferred_until: date | None = None


class AwaitingReturnRead(BaseModel):
    expense: ExpenseRead
    return_deposit: DepositRead


class ExpenseCreate(BaseModel):
    property_id: UUID
    transaction_date: date
    amount: Decimal = Field(gt=0)
    currency: str = "ILS"
    category: str
    source: str = ""
    payment_method: str
    vendor_name: str | None = None
    reference: str | None = None
    description: str | None = None
    invoice_number: str | None = Field(default=None, max_length=100)
    card_last4: str | None = None
    paid_by_resident: bool = False
    paid_by_owner: bool = False


class ExpenseUpdate(BaseModel):
    property_id: UUID | None = None
    transaction_date: date | None = None
    # Negative allowed for ledger refunds imported from Excel Amount.
    amount: Decimal | None = None
    currency: str | None = None
    category: str | None = None
    source: str | None = None
    payment_method: str | None = None
    vendor_name: str | None = None
    reference: str | None = None
    description: str | None = None
    notes: str | None = None
    invoice_number: str | None = Field(default=None, max_length=100)
    card_last4: str | None = None
    paid_by_resident: bool | None = None
    paid_by_owner: bool | None = None


class ExpenseListResponse(BaseModel):
    items: list[ExpenseRead]
    total: int
    page: int
    page_size: int


class ExpenseCategoryTotal(BaseModel):
    category: str
    total_amount: Decimal
    expense_count: int


class ExpenseSummary(BaseModel):
    total_amount: Decimal
    expense_count: int
    property_count: int
    by_category: list[ExpenseCategoryTotal] = Field(default_factory=list)


class FieldWarning(BaseModel):
    field: str
    message: str
    severity: Literal["error", "warning"] = "warning"


class TransactionDraft(BaseModel):
    row_number: int | None = None
    transaction_type: Literal["deposit", "expense"]
    property_id: UUID | None = None
    client_prop_id: str | None = None
    property_name: str | None = None
    owner_id: UUID | None = None
    owner_name: str | None = None
    bank_account_id: UUID | None = None
    account_number: str | None = None
    transaction_date: date | None = None
    amount: Decimal | None = None
    currency: str = "ILS"
    category: str | None = None
    source: str | None = None
    payment_method: str | None = None
    vendor_name: str | None = None
    reference: str | None = None
    description: str | None = None
    match_confidence: Literal["high", "medium", "low", "none"] | None = None
    status: Literal["ready", "needs_review", "error"] = "needs_review"
    warnings: list[FieldWarning] = Field(default_factory=list)
    # Statement uploads: add creates a row; ignore skips. Duplicates default to ignore.
    user_action: Literal["add", "ignore"] = "add"
    is_duplicate: bool = False
    duplicate_match_id: UUID | None = None
    duplicate_match_kind: Literal["deposit", "expense"] | None = None
    duplicate_summary: str | None = None
    needs_review: bool = False
    review_reasons: str | None = None
    import_key: str | None = None


class UploadAnalyzeResponse(BaseModel):
    upload_id: UUID
    filename: str
    mime_type: str | None = None
    property_id: UUID | None = None
    owner_id: UUID | None = None
    client_prop_id: str | None = None
    property_name: str | None = None
    owner_name: str | None = None
    transaction_type: Literal["deposit", "expense"]
    parser: str
    message: str | None = None
    match_confidence: Literal["high", "medium", "low", "none"] | None = None
    drafts: list[TransactionDraft]
    ready_count: int = 0
    needs_review_count: int = 0
    error_count: int = 0


class UploadConfirmRequest(BaseModel):
    drafts: list[TransactionDraft]


class UploadConfirmResponse(BaseModel):
    upload_id: UUID
    imported_deposit_count: int
    imported_expense_count: int
    skipped_count: int
    errors: list[str] = Field(default_factory=list)


class AlertRead(BaseModel):
    id: str
    alert_type: Literal[
        "missing_deposit",
        "upload_pending",
        "duplicate_deposit",
        "incomplete_import",
        "unassigned_transaction",
        "low_balance",
        "bank_unmatched",
        "app_unmatched",
        "bank_gap",
        "cc_unmatched",
        "cc_app_unmatched",
        "unverified_stale",
    ]
    severity: Literal["error", "warning", "info"]
    title: str
    message: str
    property_id: UUID | None = None
    property_name: str | None = None
    owner_name: str | None = None
    upload_id: UUID | None = None
    transaction_type: Literal["deposit", "expense"] | None = None
    expense_id: UUID | None = None
    deposit_id: UUID | None = None
    transaction_date: date | None = None
    amount: Decimal | None = None
    threshold_amount: Decimal | None = None
    section: str | None = None
    notes: str | None = None
    review_reasons: str | None = None
    created_at: datetime | None = None
    gap: DepositGap | None = None
    drafts: list[TransactionDraft] = Field(default_factory=list)
    reconcile_session_id: UUID | None = None
    link_path: str | None = None


class AlertDismissRequest(BaseModel):
    reason: str | None = None


class AlertListResponse(BaseModel):
    items: list[AlertRead]
    total: int
    error_count: int = 0
    warning_count: int = 0


class AlertSummary(BaseModel):
    open_count: int
    error_count: int = 0
    warning_count: int = 0


class FixIncompletePayload(BaseModel):
    transaction_type: Literal["deposit", "expense"]
    id: UUID
    transaction_date: date | None = None
    amount: Decimal | None = Field(default=None, ge=0)


class AlertResolveRequest(BaseModel):
    action: Literal["add_deposit", "confirm_upload", "fix_incomplete"]
    deposit: DepositCreate | None = None
    drafts: list[TransactionDraft] | None = None
    fix_incomplete: FixIncompletePayload | None = None


class AlertRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    rule_type: Literal["low_balance"]
    name: str
    enabled: bool
    severity: Literal["error", "warning", "info"]
    scope_type: Literal["global", "property"]
    property_id: UUID | None = None
    property_name: str | None = None
    client_prop_id: str | None = None
    threshold_amount: Decimal
    currency: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AlertRuleCreate(BaseModel):
    rule_type: Literal["low_balance"] = "low_balance"
    name: str = Field(min_length=1, max_length=255)
    enabled: bool = True
    severity: Literal["error", "warning", "info"] = "warning"
    scope_type: Literal["global", "property"]
    property_id: UUID | None = None
    threshold_amount: Decimal
    currency: str = "ILS"


class AlertRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    enabled: bool | None = None
    severity: Literal["error", "warning", "info"] | None = None
    threshold_amount: Decimal | None = None
    currency: str | None = None


class CompanyBankSettingsRead(BaseModel):
    bank_account_id: UUID | str | None = None
    bank_account_label: str | None = None
    account_number: str | None = None
    opening_balance: Decimal | None = None
    opening_balance_as_of: date | None = None
    last_verification_date: date | None = None
    gap_tolerance_amount: Decimal = Decimal("0.01")
    unverified_count: int = 0


class CompanyBankSettingsUpdate(BaseModel):
    bank_account_id: UUID | None = None
    opening_balance: Decimal | None = None
    opening_balance_as_of: date | None = None
    last_verification_date: date | None = None
    gap_tolerance_amount: Decimal | None = Field(default=None, ge=0)
    clear_opening_balance: bool = False
    clear_opening_balance_as_of: bool = False
    clear_last_verification_date: bool = False


class BankCutoverRequest(BaseModel):
    opening_balance: Decimal
    as_of_date: date
    gap_tolerance_amount: Decimal | None = Field(default=None, ge=0)
    bank_account_id: UUID | None = None


class BankCutoverResponse(BaseModel):
    settings: CompanyBankSettingsRead
    deposits_marked: int
    expenses_marked: int


class BankBalanceParseResponse(BaseModel):
    bank_balance: Decimal
    statement_start_date: date | None = None
    statement_end_date: date | None = None
    movement_row_count: int = 0


class BankGapResponse(BaseModel):
    opening_balance: Decimal | None = None
    opening_balance_as_of: date | None = None
    last_verification_date: date | None = None
    gap_tolerance_amount: Decimal = Decimal("0.01")
    after_date: date | None = None
    date_to: date | None = None
    bank_balance: Decimal | None = None
    all_scoped_net: Decimal
    verified_net: Decimal
    all_scoped_deposits: Decimal
    all_scoped_expenses: Decimal
    gap_all_scoped: Decimal | None = None
    gap_verified: Decimal | None = None
    within_tolerance_verified: bool | None = None


class BankReconcileAction(BaseModel):
    action: Literal[
        "confirm_match",
        "confirm_settlement",
        "ignore_bank",
        "ignore_app",
        "add_from_bank",
        "defer_cc_to_next",
        "include_cc_in_period",
        "merge",
        "link_to_app",
    ]
    fingerprint: str | None = None
    kind: Literal["deposit", "expense"] | None = None
    tx_id: UUID | None = None
    reason: str | None = None
    property_id: UUID | None = None
    member_ids: list[UUID] | None = None
    is_payback: bool | None = None
    payback_of_expense_id: UUID | None = None


class BankReconcileActionsRequest(BaseModel):
    actions: list[BankReconcileAction]


class BankReconcileSessionResponse(BaseModel):
    id: str
    status: str
    filename: str | None = None
    bank_account_id: str | None = None
    bank_balance: str | None = None
    statement_start_date: str | None = None
    statement_end_date: str | None = None
    opening_balance: str | None = None
    after_date: str | None = None
    gap_tolerance_amount: str
    verified_net: str
    all_scoped_net: str
    bank_in: str | None = None
    bank_out: str | None = None
    app_in: str | None = None
    app_out: str | None = None
    gap_verified: str | None = None
    within_tolerance_verified: bool | None = None
    counts: dict
    can_complete: bool
    has_cc_deduction: bool = False
    cc_deduction_count: int = 0
    lines: list[dict]
    unmatched_app: list[dict]
    able_txs: list[TransactionRead] = []
    not_in_excel_txs: list[TransactionRead] = []
    leftover_cc_txs: list[TransactionRead] = []


class CcReconcileAction(BaseModel):
    action: Literal[
        "confirm_match",
        "ignore_cc",
        "ignore_app",
        "add_from_cc",
        "defer_cc_to_next",
        "include_cc_in_period",
    ]
    fingerprint: str | None = None
    tx_id: UUID | None = None
    reason: str | None = None
    property_id: UUID | None = None
    member_ids: list[UUID] | None = None


class CcReconcileActionsRequest(BaseModel):
    actions: list[CcReconcileAction]


class CcReconcileSessionResponse(BaseModel):
    id: str
    status: str
    filename: str | None = None
    card_last4: str | None = None
    statement_start_date: str | None = None
    statement_end_date: str | None = None
    counts: dict
    can_complete: bool
    lines: list[dict]
    unmatched_app: list[dict]
    able_txs: list[TransactionRead] = []
    not_in_excel_txs: list[TransactionRead] = []


class VerificationBankGroup(BaseModel):
    id: str
    kind: Literal["bank"] = "bank"
    status: Literal["verified", "unverified"]
    title: str
    date: str | None = None
    statement_start_date: str | None = None
    statement_end_date: str | None = None
    after_date: str | None = None
    session_id: str | None = None
    filename: str | None = None
    bank_account_id: str | None = None
    transaction_count: int = 0
    settlement_count: int = 0
    has_cc_deduction: bool = False
    cc_deduction_count: int = 0
    # Finished periods only — what the period verified, and the closing balance
    money_in: Decimal | None = None
    money_out: Decimal | None = None
    bank_in: Decimal | None = None
    bank_out: Decimal | None = None
    bank_balance: Decimal | None = None
    opening_balance: Decimal | None = None
    verified_net: Decimal | None = None
    gap_verified: Decimal | None = None
    within_tolerance: bool | None = None


class VerificationCcHistoryGroup(BaseModel):
    id: str
    kind: Literal["cc"] = "cc"
    status: Literal["verified"] = "verified"
    title: str
    date: str | None = None
    statement_start_date: str | None = None
    statement_end_date: str | None = None
    session_id: str | None = None
    filename: str | None = None
    card_last4: str | None = None
    transaction_count: int = 0
    charged_total: Decimal | None = None


class VerificationCcPoolSummary(BaseModel):
    pending_count: int = 0
    cc_verified_count: int = 0


class VerificationOperatingAccount(BaseModel):
    id: str
    label: str
    account_number: str
    opening_balance: str | None = None
    last_verification_date: str | None = None
    unverified_count: int = 0
    open_session_id: str | None = None


class VerificationCreditCard(BaseModel):
    card_last4: str
    label: str
    bank_account_id: str | None = None
    open_session_id: str | None = None
    pending_count: int = 0
    last_verification_date: str | None = None
    is_active: bool = True


class CreditCardRead(BaseModel):
    id: str
    card_last4: str
    label: str
    bank_name: str
    is_active: bool = True
    open_session_id: str | None = None


class CreditCardCreate(BaseModel):
    card_last4: str
    label: str | None = None
    bank_name: str | None = None
    is_active: bool = True


class CreditCardUpdate(BaseModel):
    label: str | None = None
    bank_name: str | None = None
    is_active: bool | None = None


class VerificationHeadline(BaseModel):
    period_open: bool = False
    bank_balance: Decimal | None = None
    bank_balance_date: str | None = None
    verification_offset: Decimal = Decimal("0")
    open_session_id: str | None = None


class VerificationWorkspaceResponse(BaseModel):
    last_verification_date: str | None = None
    last_cc_verification_date: str | None = None
    bank_groups: list[VerificationBankGroup]
    cc_history: list[VerificationCcHistoryGroup] = []
    cc_active_session_id: str | None = None
    cc_active_session_ids: list[str] = []
    operating_accounts: list[VerificationOperatingAccount] = []
    credit_cards: list[VerificationCreditCard] = []
    cc_pool: VerificationCcPoolSummary
    headline: VerificationHeadline = VerificationHeadline()


class VerificationTransactionsResponse(BaseModel):
    items: list[TransactionRead]
    total: int


ALLOWED_REPORT_KINDS = (
    "deposit",
    "expense",
    "rental_income",
    "he_she_paid",
    "owner_paid",
    "bank_statement",
    "nearly_cc",
    "created_from_verification",
)
ALLOWED_REPORT_PROPERTY_STATUSES = ("active", "inactive")
ALLOWED_REPORT_ALERT_FILTERS = ("incomplete_import",)


class ReportFilterSet(BaseModel):
    """Same filter fields as the Transactions page."""

    kinds: list[str] = Field(default_factory=list)
    property_statuses: list[str] = Field(default_factory=list)
    property_ids: list[str] = Field(default_factory=list)
    client_prop_ids: list[str] = Field(default_factory=list)
    owner_ids: list[str] = Field(default_factory=list)
    date_from: str | None = None
    date_to: str | None = None
    sections: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    source_files: list[str] = Field(default_factory=list)
    alert_filters: list[str] = Field(default_factory=list)

    def validated(self) -> "ReportFilterSet":
        kinds = [item.strip() for item in self.kinds if item and item.strip()]
        unknown_kinds = [item for item in kinds if item not in ALLOWED_REPORT_KINDS]
        if unknown_kinds:
            raise ValueError(f"Unknown type filter: {unknown_kinds[0]}")
        statuses = [
            item.strip() for item in self.property_statuses if item and item.strip()
        ]
        unknown_status = [
            item for item in statuses if item not in ALLOWED_REPORT_PROPERTY_STATUSES
        ]
        if unknown_status:
            raise ValueError(f"Unknown property status: {unknown_status[0]}")
        alerts = [item.strip() for item in self.alert_filters if item and item.strip()]
        unknown_alerts = [
            item for item in alerts if item not in ALLOWED_REPORT_ALERT_FILTERS
        ]
        if unknown_alerts:
            raise ValueError(f"Unknown alert filter: {unknown_alerts[0]}")
        return ReportFilterSet(
            kinds=kinds,
            property_statuses=statuses,
            property_ids=[item.strip() for item in self.property_ids if item.strip()],
            client_prop_ids=[
                item.strip() for item in self.client_prop_ids if item.strip()
            ],
            owner_ids=[item.strip() for item in self.owner_ids if item.strip()],
            date_from=(self.date_from or "").strip() or None,
            date_to=(self.date_to or "").strip() or None,
            sections=[item.strip() for item in self.sections if item.strip()],
            sources=[item.strip() for item in self.sources if item.strip()],
            source_files=[item.strip() for item in self.source_files if item.strip()],
            alert_filters=alerts,
        )


class ReportPresetRead(BaseModel):
    id: UUID
    name: str
    filters: ReportFilterSet
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ReportPresetCreate(BaseModel):
    name: str
    filters: ReportFilterSet = Field(default_factory=ReportFilterSet)


class ReportPresetUpdate(BaseModel):
    name: str | None = None
    filters: ReportFilterSet | None = None


class ReceiptOcrResponse(BaseModel):
    parser: str
    message: str | None = None
    transaction_type: Literal["deposit", "expense"] | None = None
    transaction_date: date | None = None
    amount: Decimal | None = None
    invoice_number: str | None = None
    notes: str | None = None
    vendor_name: str | None = None
    category: str | None = None
    source: str | None = None
    payment_method: str | None = None
    property_id: UUID | None = None
    owner_id: UUID | None = None
    property_name: str | None = None
    owner_name: str | None = None
    match_confidence: Literal["high", "medium", "low", "none"] | None = None
    warnings: list[str] = Field(default_factory=list)
