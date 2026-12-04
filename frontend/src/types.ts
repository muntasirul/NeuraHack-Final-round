export interface EvidenceBullet {
  text: string;
  field: string;
  value: unknown;
}

export interface RoleSummary {
  role: string;
  dma_id?: string;
  score: number;
  confidence: number;
  effective_confidence?: number;
  status: "ok" | "degraded" | "down";
  latency_ms?: number;
  features: Record<string, any>;
  evidence?: EvidenceBullet[];
  flags?: string[];
}

export interface Explanation {
  role: string;
  latency_ms: number;
  headline: string;
  pattern: string;
  pattern_label: string;
  underlying_pattern: string;
  evidence: EvidenceBullet[];
  impact: string;
  safe_next_step: string;
  safe_next_step_text: string;
  caveats: string[];
  alternatives_considered: string[];
  human_decisions: string[];
  multi_cause_narrative: string | null;
  bangla_alert: string;
}

export interface PriorityItem {
  rank: number;
  dma_id: string;
  dma_name: string;
  zone_code: string;
  priority_score: number;
  confidence: number;
  confidence_drivers?: string[];
  review_required: boolean;
  auto_dispatch: boolean;
  fallback_active: boolean;
  degraded_mode: boolean;
  excavation_suppressed: boolean;
  pattern: string;
  underlying_pattern: string;
  safe_next_step: string;
  conflict_detected: boolean;
  conflict_reason: string | null;
  agreement_matrix: Record<string, Record<string, string>>;
  weights: Record<string, number>;
  disabled_roles: string[];
  observation_ts: string;
  overlay_ts: string | null;
  overlay_flags: string[];
  last_known_metrics: MetricPoint | null;
  crew_recommendation: string;
  recommended_crew_id?: string | null;
  roles: Record<string, RoleSummary>;
  explanation: Explanation;
}

export interface PrioritiesResponse {
  policy_version: string;
  model_version: string;
  as_of: string;
  fallback_active: boolean;
  fallback_reason: string | null;
  disabled_roles: string[];
  degraded_dmas: string[];
  degraded_read_only: boolean;
  global_ingest_status?: string;
  state_version?: number;
  latency_ms: number;
  items: PriorityItem[];
}

export interface MetricPoint {
  id: number;
  dma_id: string;
  ts: string;
  date: string;
  metered_consumption_kl: number;
  night_flow_kl_h: number;
  inflow_kl: number | null;
  apparent_loss_kl: number | null;
  data_quality_flags: string[];
  source: string;
  is_synthetic: boolean;
  is_point_in_time: boolean;
}

export interface PriorityDetailResponse {
  policy_version: string;
  model_version: string;
  as_of: string;
  degraded_read_only: boolean;
  item: PriorityItem;
  series: MetricPoint[];
  baseline_night_flow_kl_h?: number | null;
  diurnal_profile: number[];
  staleness_marker: {
    feed_state: string;
    lag_minutes: number | null;
    last_live_at: string | null;
    observation_ts?: string;
    overlay_ts: string | null;
    overlay_flags: string[];
  };
  cases: CaseRecord[];
}

export interface CrewRecord {
  crew_id: string;
  crew_name: string;
  crew_type: string;
  assignee_role: string | null;
  shift: string;
  shift_start: string;
  shift_end: string;
  status: string;
  base_zone_code: string | null;
  max_jobs_per_shift: number;
  in_shift: boolean;
  available_now: boolean;
  active_cases: number;
  remaining_capacity: number;
}

export interface CriticalSite {
  site_id: string;
  name: string;
  site_type: "hospital" | "clinic" | "school" | "other";
  dma_id: string;
  lat: number;
  lon: number;
}

export interface ReportCluster {
  cluster_id: string;
  dma_id: string | null;
  report_ids: string[];
  raw_count: number;
  earliest_ts: string;
  latest_ts: string;
  age_hours: number;
  intents: string[];
  landmark: string | null;
  channels: string[];
  social_count: number;
  mean_geo_confidence: number;
  needs_review: boolean;
  lat: number | null;
  lon: number | null;
  sample_text: string;
}

export interface CaseRecord {
  case_id: string;
  dma_id: string;
  wo_id: string | null;
  status: "new" | "assigned" | "acknowledged" | "investigating" | "escalated" | "closed";
  owner_crew_id: string | null;
  assignee_role: string | null;
  created_at: string;
  updated_at: string;
  sim_ts: string;
  pattern: string | null;
  next_step: string | null;
  rank_at_open: number | null;
  resolution_code: string | null;
  notes: string | null;
}

export interface AuditEntry {
  id: number;
  ts: string;
  sim_ts: string | null;
  actor: string;
  entity_type: string;
  entity_id: string;
  action: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  note: string | null;
}

export interface ChaosState {
  model_service_down: boolean;
  disabled_roles: string[];
  db_fail: boolean;
}

export interface ScenarioState {
  as_of: string | null;
  applied_scenarios: string[];
  global_ingest_status: string;
  state_version: number;
  degraded_read_only: boolean;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  policy_version: string;
  model_version: string;
  as_of: string | null;
  components: {
    db: string;
    model_service: string;
    ingest: string;
    cache: string;
    roles: Record<string, string>;
  };
}

export interface QuarantineRow {
  id: number;
  ingested_at: string;
  source_file: string;
  row_number: number;
  entity: string;
  reasons: string[];
  raw_redacted: Record<string, unknown>;
}

export type PanelMode = "controller" | "user";

export interface OperatorActor {
  id: string;
  label: string;
  panel: PanelMode;
}

export const ACTIVE_OPERATORS: OperatorActor[] = [
  { id: "coord_rahim", label: "coord_rahim (Control)", panel: "controller" },
  { id: "lead_karim", label: "lead_karim (Night Lead)", panel: "controller" },
  { id: "nrw_analyst_Rudro", label: "nrw_analyst_Rudro", panel: "controller" },
  { id: "User_Muntasirul", label: "User_Muntasirul(User)", panel: "user" },
];

export interface RecentReportItem {
  report_id: string;
  ts: string;
  ingested_at: string;
  channel: string;
  text: string;
  landmark: string | null;
  lat?: number | null;
  lon?: number | null;
  source: string;
  submitted_by: string | null;
  detected_language: string;
  intents: string[];
  resolved_dma_id: string | null;
  dma_name: string | null;
  geo_confidence: number | null;
  needs_review: boolean;
  dma_rank: number | null;
  dma_pattern: string | null;
  bangla_alert: string | null;
  linked_case: {
    case_id: string;
    status: string;
    owner_crew_id: string | null;
    updated_at: string | null;
  } | null;
}

export interface LandmarkRecord {
  landmark_id: string;
  landmark: string;
  aliases: string[];
  dma_id: string;
  dma_name: string;
  zone_code: string;
  lat: number;
  lon: number;
}

export interface UserReportSubmissionResponse {
  report_id: string;
  submitted_by: string;
  ts: string;
  ingested_at: string;
  channel: string;
  text: string;
  landmark: string | null;
  dma_id_hint: string | null;
  source: string;
  nlp: {
    raw_text: string;
    normalized_text: string;
    detected_language: string;
    intents: string[];
    negated_waterlogging: boolean;
    calibrated_probabilities: Record<string, number>;
    location: {
      resolved_dma_id: string | null;
      geo_confidence: number;
      resolution_method: string;
      needs_review: boolean;
      matched_alias: string | null;
    };
    latency_ms: number;
  };
  dma_summary: {
    dma_id: string;
    dma_name: string;
    rank: number;
    priority_score: number;
    confidence: number;
    pattern: string;
    safe_next_step: string;
    bangla_alert: string;
  } | null;
}
