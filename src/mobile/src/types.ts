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
  applied_strategy_id?: number | null;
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
  is_default_fund?: boolean;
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
  total_needs_reserves?: number;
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
  guidelines_badge?: MobileGuidelinesBadgeSummary | null;
}

export type GuidelineSeverity = "info" | "warning" | "alert";

export type MonthlyScenarioType =
  | "NEEDS_SURPLUS"
  | "NEEDS_DEFICIT"
  | "WANTS_DEFICIT"
  | "INCOME_SHORTFALL"
  | "EXTRAORDINARY_INCOME"
  | "HIGH_UNASSIGNED"
  | "OPTIMAL";

export interface GuidelineActionStrategy {
  name: string;
  badge: string;
  allocation_amount: number;
  description: string;
  breakdown_items: string[];
}

export interface CompensationStep {
  priority: number;
  source_block: string;
  amount: number;
  action_text: string;
  can_touch_emergency_fund: boolean;
}

export interface EligibleBudgetSubcategory {
  subcategory_id: number;
  name: string;
  available_budget: number;
}

export interface MonthlyGuidelineItem {
  scenario_type: MonthlyScenarioType;
  severity: GuidelineSeverity;
  title: string;
  summary_headline: string;
  delta_amount: number;
  delta_percentage: number;
  strategies: GuidelineActionStrategy[];
  compensation_hierarchy: CompensationStep[];
  emergency_fund_rule: string;
  key_recommendation: string;
  available_allocation_amount?: number | null;
  absorbed_amount: number;
  wants_excess_amount: number;
  eligible_compensation_subcategories?: EligibleBudgetSubcategory[] | null;
}

export interface AppliedStrategySplitEntry {
  subcategory_id: number;
  amount: number;
  name?: string;
  percentage?: number | null;
}

export interface AppliedStrategySummary {
  id?: number;
  month: string;
  scenario_type: string;
  strategy_type: string;
  is_partial: boolean;
  allocated_amount: number;
  cushion_amount: number;
  split_config?: {
    savings?: AppliedStrategySplitEntry[];
    wants?: AppliedStrategySplitEntry[];
    needs?: AppliedStrategySplitEntry[];
    modes?: string[];
    legacy?: boolean;
  } | null;
}

export interface MonthlyGuidelineReport {
  month_key: string;
  month_name: string;
  overall_status: string;
  status_severity: GuidelineSeverity;
  guidelines: MonthlyGuidelineItem[];
  real_income: number;
  real_needs: number;
  real_wants: number;
  real_savings: number;
  unassigned_amount: number;
  savings_rate: number;
  emergency_fund_coverage_months: number;
  emergency_fund_target_months: number;
  is_emergency_fund_completed: boolean;
  applied_strategy?: AppliedStrategySummary | null;
  applied_strategies?: Record<string, AppliedStrategySummary> | null;
  is_empty_month: boolean;
  wants_target_adjustment: number;
  effective_target_wants: number;
  cycle_start_day: number;
  cycle_start_date?: string | null;
  cycle_end_date?: string | null;
  is_cycle_end_window?: boolean | null;
}

export interface MonthlyTargetAdjustmentItem {
  id: number;
  month: string;
  block: string;
  amount: number;
  source_month?: string | null;
  description?: string | null;
}

export interface MonthlyTargetAdjustmentsResponse {
  month: string;
  wants_adjustment: number;
  items: MonthlyTargetAdjustmentItem[];
}

export interface MobileGuidelinesBadgeSummary {
  overall_status: string;
  status_severity: GuidelineSeverity;
  is_empty_month: boolean;
  unassigned_amount: number;
  is_sweep_allowed: boolean;
  is_sweep_ready: boolean;
  has_applied_sweep: boolean;
  applied_sweep_amount: number;
  has_active_cushion: boolean;
  active_guidelines_count: number;
  actionable_guidelines_count: number;
  primary_scenario_type?: string | null;
  primary_delta_amount: number;
  days_until_sweep_window: number;
  days_until_cycle_end: number;
  sweep_window_start_date?: string | null;
}

export interface MobileGuidelineSubcategoryOption {
  id: number;
  name: string;
  category_id: number;
  category_name: string;
  block?: string;
  is_emergency_fund: boolean;
  is_wants_reserve: boolean;
  is_eligible_fund?: boolean;
}

export interface MobileMonthlyGuidelinesResponse {
  report: MonthlyGuidelineReport;
  badge: MobileGuidelinesBadgeSummary;
  is_past_cycle: boolean;
  is_future_cycle: boolean;
  is_sweep_allowed: boolean;
  is_sweep_ready: boolean;
  unassigned_percentage?: number;
  has_any_applied_guideline?: boolean;
  days_until_sweep_window: number;
  days_until_cycle_end: number;
  sweep_window_start_date?: string | null;
  next_month_key: string;
  savings_subcategories: MobileGuidelineSubcategoryOption[];
  wants_subcategories: MobileGuidelineSubcategoryOption[];
  reserve_wants_subcategories: MobileGuidelineSubcategoryOption[];
  all_fund_subcategories?: MobileGuidelineSubcategoryOption[];
  emergency_fund_subcategory_id?: number | null;
  current_month_target_adjustments: MonthlyTargetAdjustmentsResponse;
  next_month_target_adjustments: MonthlyTargetAdjustmentsResponse;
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
  applied_strategy_id?: number | null;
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

