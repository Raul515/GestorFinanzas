export interface SubcategoryItem {
  id: number;
  name: string;
  category_id: number;
  category_name: string;
  category_type?: "expense" | "income";
  is_frequent: boolean;
}

export interface MobileCycleRuleItem {
  effective_from_month: string;
  cycle_start_day: number;
  effective_start_date: string; // YYYY-MM-DD
}

export interface CatalogData {
  device_id: string;
  last_updated_utc: string;
  personal_subcategories: SubcategoryItem[];
  frequent_concepts: string[];
  frequent_tags?: string[];
  cycle_start_day?: number;
  cycle_rules?: MobileCycleRuleItem[];
}

export interface MobileTransaction {
  event_id: string;
  scope: "PERSONAL";
  type?: "EXPENSE" | "INCOME";
  amount: number;
  description: string;
  date: string; // YYYY-MM-DD
  subcategory_id: number;
  subcategory_name: string;
  created_at_utc: string;
  status: "PENDING_SYNC" | "SYNCED" | "SYNC_ERROR";
  receipt_base64?: string | null;
  receipt_filename?: string | null;
  is_reimbursable?: boolean;
  reimburses_transaction_id?: number | null;
  reimburses_mobile_event_id?: string | null;
  tags?: string[];
}

export interface QueuedTransactionEdit {
  identifier: string; // mobile_event_id o id numérico en string
  server_id?: number | null;
  mobile_event_id?: string | null;
  date?: string;
  amount?: number;
  description?: string;
  subcategory_id?: number;
  subcategory_name?: string;
  type?: "EXPENSE" | "INCOME";
  is_reimbursable?: boolean;
  tags?: string[];
  receipt_base64?: string | null;
  remove_receipt?: boolean;
  updated_at_utc: string;
}

export interface UnifiedTransactionItem {
  key: string;
  identifier: string; // mobile_event_id o id numérico
  serverId?: number | null;
  mobileEventId?: string | null;
  date: string;
  amount: number;
  description: string;
  type: "EXPENSE" | "INCOME";
  subcategory_id: number;
  subcategory_name: string;
  category_name: string;
  status: "PENDING_SYNC" | "SYNCED" | "SYNC_ERROR";
  hasPendingEdit?: boolean;
  receipt_base64?: string | null;
  receipt_filename?: string | null;
  receipt_url?: string | null;
  is_reimbursable?: boolean;
  reimburses_transaction_id?: number | null;
  reimburses_mobile_event_id?: string | null;
  reimbursed_amount?: number;
  net_amount?: number;
  tags?: string[];
  origin: "MOBILE" | "PC";
  rawLocal?: MobileTransaction;
  rawServer?: HistoricalTransactionItem;
}

export type ActiveTab = "capture" | "search" | "funds" | "history" | "summary";

export type PersonalFundMovementType =
  | "WITHDRAWAL"
  | "RESET"
  | "TRANSFER_OUT"
  | "TRANSFER_IN";

export type PersonalFundLedgerEventType =
  | "ADJUSTMENT"
  | "BUDGET"
  | "CONTRIBUTION"
  | "WITHDRAWAL"
  | "RESET"
  | "TRANSFER_IN"
  | "TRANSFER_OUT";

export interface PersonalFundLedgerEvent {
  event_key: string;
  subcategory_id: number;
  event_type: PersonalFundLedgerEventType;
  event_date: string; // YYYY-MM-DD
  signed_amount: number;
  amount: number;
  description: string;
  source_id?: number | null;
  mobile_event_id?: string | null;
  is_strategy_managed?: boolean;
  tags?: string[];
  is_pending?: boolean;
}

export type PersonalFundActionType = "WITHDRAWAL" | "TRANSFER" | "CONFIG";

export interface PersonalFundItem {
  subcategory_id: number;
  subcategory_name: string;
  category_id: number;
  category_name: string;
  category_block: string;
  is_emergency_fund: boolean;
  budget_contributed: number;
  tx_contributed: number;
  manual_adjustment: number;
  transfers_in: number;
  withdrawn_total: number;
  transfers_out: number;
  available_balance: number;
  target_amount?: number | null;
  progress_percentage?: number | null;
}

export interface PersonalFundMovementItem {
  id: number;
  subcategory_id: number;
  subcategory_name: string;
  category_block: string;
  movement_type: PersonalFundMovementType;
  amount: number;
  movement_date: string;
  description?: string | null;
  transfer_group_id?: string | null;
  mobile_event_id?: string | null;
  created_at: string;
}

export interface PersonalFundsOverviewData {
  total_available: number;
  total_savings_funds: number;
  total_wants_reserves: number;
  total_withdrawn: number;
  funds: PersonalFundItem[];
  movements: PersonalFundMovementItem[];
  ledger_events?: PersonalFundLedgerEvent[];
  app_start_date?: string | null;
  emergency_fund_status?: {
    current_amount?: number;
    current_balance?: number;
    target_amount: number;
    coverage_months?: number;
    months_covered?: number;
    is_completed?: boolean;
    is_funded?: boolean;
    message?: string;
  } | null;
}

export interface QueuedFundMovement {
  event_id: string;
  action_type: PersonalFundActionType;
  subcategory_id: number;
  subcategory_name: string;
  to_subcategory_id?: number | null;
  to_subcategory_name?: string | null;
  amount?: number | null;
  movement_date: string; // YYYY-MM-DD
  description: string;
  target_amount?: number | null;
  created_at_utc: string;
  status: "PENDING_SYNC" | "SYNCED" | "SYNC_ERROR";
  error_message?: string;
  server_movement_id?: number | null;
}

export interface MobileFundSyncItemResult {
  event_id: string;
  status: "SYNCED" | "DUPLICATE" | "ERROR";
  movement_id?: number | null;
  updated_balance?: number | null;
  message: string;
  emergency_fund_warning?: string | null;
}

export interface MobilePersonalFundsSyncResponse {
  success: boolean;
  processed_count: number;
  duplicate_count: number;
  error_count: number;
  results: MobileFundSyncItemResult[];
}

export interface MobileCategorySummary {
  category_name: string;
  rule_percentage: number;
  spent: number;
  budget: number;
  budgeted_amount?: number;
  remaining: number;
  progress_percentage: number;
}

export interface MobileSubcategorySummary {
  subcategory_id: number;
  subcategory_name: string;
  category_name: string;
  spent: number;
  budget: number;
}

export interface EmergencyFundSummary {
  current_amount: number;
  target_amount: number;
  months_covered: number;
  is_funded: boolean;
}

export interface MobileMonthlySummary {
  month: string;
  total_income: number;
  total_spent: number;
  remaining_budget: number;
  needs: MobileCategorySummary;
  wants: MobileCategorySummary;
  savings: MobileCategorySummary;
  emergency_fund: EmergencyFundSummary;
  subcategories: MobileSubcategorySummary[];
  transactions?: HistoricalTransactionItem[];
  cycle_start_day?: number;
  cycle_start_date?: string | null;
  cycle_end_date?: string | null;
  fixed_commitments?: MonthlyFixedCommitmentItem[];
  is_onboarding_pending?: boolean;
}

export type FixedCommitmentBlock = "INCOME" | "NEEDS" | "WANTS" | "SAVINGS";

export interface FixedCommitmentTemplateItem {
  id: number;
  name: string;
  subcategory_id: number;
  subcategory_name: string;
  category_id: number;
  category_name: string;
  block: FixedCommitmentBlock;
  amount: number;
  charge_day?: number | null;
  is_active: boolean;
}

export interface MonthlyFixedCommitmentItem {
  id: number;
  month: string;
  template_id?: number | null;
  name: string;
  subcategory_id: number;
  subcategory_name: string;
  category_id: number;
  category_name: string;
  block: FixedCommitmentBlock;
  amount: number;
  charge_day?: number | null;
  due_date?: string | null;
  template_amount?: number | null;
  is_modified_from_template: boolean;
}

export interface FixedCommitmentsTemplatesResponse {
  current_month_key: string;
  total_income: number;
  total_needs: number;
  total_wants: number;
  total_savings: number;
  free_variable_margin: number;
  active_count: number;
  paused_count: number;
  items: FixedCommitmentTemplateItem[];
}

export interface MonthlyFixedCommitmentsResponse {
  month: string;
  cycle_start_date: string;
  cycle_end_date: string;
  is_future_uninitialized: boolean;
  total_income: number;
  total_needs: number;
  total_wants: number;
  total_savings: number;
  free_variable_margin: number;
  items: MonthlyFixedCommitmentItem[];
}

export interface OnboardingCommitmentInput {
  id?: number | null;
  name: string;
  subcategory_id: number;
  amount: number;
  charge_day?: number | null;
  is_active?: boolean;
}

export interface OnboardingStatusResponse {
  is_onboarding_pending: boolean;
  has_existing_data: boolean;
  cycle_start_day: number;
  current_month_key: string;
  current_cycle_start: string;
  current_cycle_end: string;
  emergency_fund_balance: number;
  emergency_fund_target_months: number;
  emergency_fund_monthly_needs: number;
  templates: FixedCommitmentTemplateItem[];
}

export interface OnboardingApplyRequest {
  cycle_start_day: number;
  items: OnboardingCommitmentInput[];
  emergency_fund_balance: number;
  emergency_fund_target_months: number;
  apply_to_current_cycle: boolean;
}

export interface OnboardingApplyResponse {
  success: boolean;
  message: string;
  cycle_message?: string | null;
  applied_to_current_cycle: boolean;
  status: OnboardingStatusResponse;
}

export interface MobileCyclePreviewResponse {
  current_cycle_start_day: number;
  requested_cycle_start_day: number;
  scenario: string;
  uses_grace_window: boolean;
  message: string;
}

export interface MobileVersionInfo {
  version_code: number;
  version_name: string;
  apk_available: boolean;
  apk_url?: string;
  apk_filename?: string;
  apk_size_bytes?: number;
  release_notes?: string;
  released_at_utc?: string;
}

export interface HistoricalTransactionItem {
  id: number;
  mobile_event_id?: string | null;
  date: string;
  amount: number;
  description: string;
  type?: "EXPENSE" | "INCOME";
  subcategory_id: number;
  subcategory_name: string;
  category_name: string;
  receipt_filename?: string | null;
  receipt_url?: string | null;
  is_reimbursable?: boolean;
  reimburses_transaction_id?: number | null;
  reimburses_mobile_event_id?: string | null;
  reimbursed_amount?: number;
  net_amount?: number | null;
  tags?: string[];
}

export interface SearchResponse {
  query: string;
  total_found: number;
  items: HistoricalTransactionItem[];
}

export interface QuickPresetItem {
  id: string;
  name: string;
  emoji: string;
  amount: number;
  subcategory_id?: number;
  subcategory_name: string;
  concept: string;
}

