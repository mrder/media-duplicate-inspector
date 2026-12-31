export interface User {
  id: string;
  username: string;
  role: "admin" | "viewer";
}

export interface RootInfo {
  id: string;
  label: string;
  container_path: string;
  host_display_hint: string | null;
  view_mode: string;
  enabled: boolean;
  exclude_globs: string[];
  validation_status: "ok" | "unconfirmed_ro" | "error" | "unvalidated";
  validation_message: string | null;
  last_validated_at: string | null;
  created_at: string;
  updated_at: string;
  cleanup_enabled: boolean;
}

export interface CleanupStatus {
  enabled: boolean;
  quarantine_dir: string | null;
}

export interface GpuStatus {
  accel_mode: string;
  available: boolean;
  method: "nvdec" | "vaapi" | null;
  detail: string;
}

export interface RootContentTypeHint {
  dominant: string | null;
  counts: Record<string, number>;
  sample_size: number;
}

export interface QuarantinePlanItem {
  file_id: string;
  relative_path: string;
  quarantine_path: string;
}

export interface QuarantinePlan {
  group_id: string;
  items: QuarantinePlanItem[];
}

export interface QuarantineResultItem {
  file_id: string;
  relative_path: string;
  status: "moved" | "error";
  detail: string | null;
}

export interface QuarantineResult {
  group_id: string;
  items: QuarantineResultItem[];
}

export interface DirectoryEntry {
  name: string;
  is_dir: boolean;
  is_symlink: boolean;
}

export interface DiscoveredRoot {
  name: string;
  container_path: string;
  validation_status: "ok" | "unconfirmed_ro" | "error" | "unvalidated";
  validation_message: string;
}

export interface BrowseEntry {
  name: string;
  container_path: string;
  already_root: boolean;
  already_root_label: string | null;
}

export interface BrowseResult {
  relative_path: string;
  container_path: string;
  is_scan_base: boolean;
  already_root: boolean;
  already_root_label: string | null;
  entries: BrowseEntry[];
}

export interface JobRootInfo {
  root_id: string;
  label: string;
  stage: string;
  discovered_count: number;
  processed_count: number;
  error_count: number;
  completeness: string;
}

export interface JobProgress {
  discovered?: number;
  processed?: number;
  errors?: number;
  current_root?: string | null;
  bytes_processed?: number;
  stage_total?: number | null;
  stage_processed?: number;
  stage_started_at?: string | null;
  stage_detail?: string | null;
  [key: string]: unknown;
}

export interface Job {
  id: string;
  profile: string;
  state: string;
  stage: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  heartbeat_at: string | null;
  progress: JobProgress;
  message: string | null;
  roots: JobRootInfo[];
  filters: Record<string, string | number | string[]>;
  triggered_by_schedule_label: string | null;
}

export interface Schedule {
  id: string;
  root_id: string;
  root_label: string;
  profile: string;
  time_of_day: string;
  weekdays: number[];
  enabled: boolean;
  last_triggered_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface ScanErrorEntry {
  id: string;
  root_id: string | null;
  relative_path: string | null;
  stage: string;
  code: string;
  message: string;
  created_at: string;
}

export interface MediaInfo {
  kind: "video" | "image" | "audio" | "unsupported";
  source: "ffprobe" | "pillow";
  status: "ok" | "error" | "unsupported";
  error_message: string | null;
  duration_ms: number | null;
  width: number | null;
  height: number | null;
  fps_num: number | null;
  fps_den: number | null;
  video_codec: string | null;
  container: string | null;
  bitrate_bps: number | null;
  bit_depth: number | null;
  audio_codec: string | null;
  audio_channels: number | null;
  audio_languages: string[];
  subtitle_languages: string[];
  hdr_hint: string | null;
  image_format: string | null;
  has_alpha: boolean | null;
  is_animated: boolean | null;
  exif_taken_at: string | null;
  sample_rate_hz: number | null;
  lossless: boolean | null;
  extracted_at: string;
  title_guess: string | null;
  title_guess_source: "filename" | "parent_folder" | null;
  year_guess: number | null;
  year_confident: boolean | null;
  edition_raw: string | null;
  season: number | null;
  episode: number | null;
  episode_is_absolute: boolean | null;
  is_special: boolean | null;
  tmdb_id: number | null;
  tmdb_title: string | null;
  tmdb_year: number | null;
  tmdb_confirmed_at: string | null;
}

export interface TmdbSettings {
  enabled: boolean;
  has_api_key: boolean;
}

export interface TmdbCandidate {
  tmdb_id: number;
  title: string;
  year: number | null;
  overview: string | null;
}

export interface FileEntry {
  id: string;
  root_id: string;
  root_label: string;
  relative_path: string;
  size_bytes: number;
  extension: string;
  media_type: "video" | "image" | "audio" | "other";
  state: "active" | "missing" | "error" | "quarantined";
  is_empty: boolean;
  full_hash: string | null;
  partial_hash: string | null;
  has_hardlink_sibling: boolean;
  /** Dateisystem-mtime der Quelldatei (nicht die Scan-Bestandszeiten first/last_seen). */
  modified_at: string;
  first_seen_at: string;
  last_seen_at: string;
  last_indexed_at: string | null;
  media: MediaInfo | null;
}

export interface PageMeta {
  total: number;
  limit: number;
  offset: number;
}

export interface FilesPage {
  items: FileEntry[];
  page: PageMeta;
}

export interface Evidence {
  type: string;
  relation: string;
  [key: string]: unknown;
}

export interface MatchEntry {
  id: string;
  left_file_id: string;
  right_file_id: string;
  left_relative_path: string;
  left_root_label: string;
  right_relative_path: string;
  right_root_label: string;
  method: string;
  algorithm_version: string;
  category: string;
  evidence: Evidence[];
  conflicts: Evidence[];
  evaluated_at: string;
  stale: boolean;
  name_score: number | null;
}

export interface MatchesPageData {
  items: MatchEntry[];
  page: PageMeta;
}

export interface GroupEntry {
  id: string;
  type: string;
  stable_key: string;
  representative_file_id: string | null;
  member_count: number;
  logical_total_bytes: number;
  review_status: string;
  created_at: string;
  updated_at: string;
}

export interface GroupsPage {
  items: GroupEntry[];
  page: PageMeta;
}

export interface ReviewInfo {
  target_type: string;
  target_id: string;
  status: string;
  note: string | null;
  chosen_keep_file_ids: string[];
  updated_at: string;
}

export interface GroupDetail extends GroupEntry {
  members: { file: FileEntry; role: string }[];
  matches: MatchEntry[];
  review: ReviewInfo | null;
}

export interface CriterionResult {
  criterion_key: string;
  label: string;
  value_display: string;
  verdict: "vorteil" | "nachteil" | "hinweis" | "nicht_vergleichbar" | "gleich";
}

export interface ComparisonFile {
  file: FileEntry;
  is_reference: boolean;
  evidence_vs_reference: Evidence[];
  match_category: string | null;
  match_conflicts: Evidence[];
  match_evaluated_at: string | null;
  match_stale: boolean;
  quality_results: CriterionResult[];
}

export interface ComparisonResult {
  files: ComparisonFile[];
  logical_total_bytes: number;
  hypothetical_saving_bytes: number | null;
  stale: boolean;
  quality_profile: string;
}

export interface QualityProfile {
  id: string;
  label: string;
  description: string;
}

export interface AppSettings {
  theme: string;
  locale: string;
  name_candidate_min_score: number;
  name_strong_min_score: number;
  name_match_top_k: number;
  name_match_max_pairs: number;
  job_retention_days: number;
}

export interface MaintenanceStatus {
  job_retention_days: number;
  last_vacuum_at: string | null;
}

export interface MaintenanceRunResult {
  pruned_jobs: number;
  vacuumed: boolean;
}

export interface DashboardInfo {
  setup_complete: boolean;
  indexed_files: number;
  logical_bytes: number;
  empty_files: number;
  exact_duplicate_groups: number;
  open_reviews: number;
  estimated_saving_bytes: number;
  last_completed_job_at: string | null;
  active_job: Job | null;
  root_status: RootInfo[];
}
