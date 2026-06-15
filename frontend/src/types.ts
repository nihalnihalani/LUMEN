/**
 * LUMEN TypeScript Interfaces
 * ============================
 * Shared type definitions for the frontend application.
 * These mirror the backend Pydantic models for type safety.
 */

// ═══════════════════════════════════════════════════════
// Assessment Phases — the state machine driving the UI
// ═══════════════════════════════════════════════════════

/** All possible phases of the assessment flow. */
export enum Phase {
  HOME = 'home',
  INTAKE = 'intake',
  VISUAL_FACE = 'visual_face',
  VISUAL_EYES = 'visual_eyes',
  VISUAL_CHEST = 'visual_chest',
  RESPIRATORY = 'respiratory',
  VISUAL_UMBILICUS = 'visual_umbilicus',
  VISUAL_BODY = 'visual_body',
  VISUAL_FOOT = 'visual_foot',
  VISUAL_PLACENTA = 'visual_placenta',
  REASONING = 'reasoning',
  RESULTS = 'results',
  HISTORY = 'history',
  TRAINING = 'training',
}

/** Phase metadata for progress display. */
export const PHASE_ORDER: Phase[] = [
  Phase.INTAKE,
  Phase.VISUAL_FACE,
  Phase.VISUAL_EYES,
  Phase.VISUAL_CHEST,
  Phase.RESPIRATORY,
  Phase.VISUAL_UMBILICUS,
  Phase.VISUAL_BODY,
  Phase.VISUAL_FOOT,
  // Phase.VISUAL_PLACENTA is inserted dynamically if enabled
  Phase.REASONING,
  Phase.RESULTS,
];

/** Camera step configuration */
export interface CameraStep {
  phase: Phase;
  key: string;             // Image key: 'face', 'eyes', etc.
  icon: string;            // Material Symbols icon name
  labelKey: string;        // i18n key for the step label
  instructionKey: string;  // i18n key for the detailed instruction
  overlayType: OverlayType;
  /** If true, this step is only shown when the user enables it (e.g. placenta) */
  optional?: boolean;
}

export type OverlayType = 'face' | 'eyes' | 'chest' | 'umbilicus' | 'body' | 'foot' | 'placenta';

/** Ordered camera steps. The user goes through each one.
 *  The foot sole step is always included; placenta is conditional. */
export const CAMERA_STEPS: CameraStep[] = [
  {
    phase: Phase.VISUAL_FACE,
    key: 'face',
    icon: 'face',
    labelKey: 'camera_step_face',
    instructionKey: 'camera_instruction_face',
    overlayType: 'face',
  },
  {
    phase: Phase.VISUAL_EYES,
    key: 'eyes',
    icon: 'visibility',
    labelKey: 'camera_step_eyes',
    instructionKey: 'camera_instruction_eyes',
    overlayType: 'eyes',
  },
  {
    phase: Phase.VISUAL_CHEST,
    key: 'chest',
    icon: 'pulmonology',
    labelKey: 'camera_step_chest',
    instructionKey: 'camera_instruction_chest',
    overlayType: 'chest',
  },
  {
    phase: Phase.VISUAL_UMBILICUS,
    key: 'umbilicus',
    icon: 'circle',
    labelKey: 'camera_step_umbilicus',
    instructionKey: 'camera_instruction_umbilicus',
    overlayType: 'umbilicus',
  },
  {
    phase: Phase.VISUAL_BODY,
    key: 'body',
    icon: 'child_care',
    labelKey: 'camera_step_body',
    instructionKey: 'camera_instruction_body',
    overlayType: 'body',
  },
  {
    phase: Phase.VISUAL_FOOT,
    key: 'foot',
    icon: 'footprint',
    labelKey: 'camera_step_foot',
    instructionKey: 'camera_instruction_foot',
    overlayType: 'foot',
  },
  {
    phase: Phase.VISUAL_PLACENTA,
    key: 'placenta',
    icon: 'genetics',
    labelKey: 'camera_step_placenta',
    instructionKey: 'camera_instruction_placenta',
    overlayType: 'placenta',
    optional: true,
  },
];

// ═══════════════════════════════════════════════════════
// Assessment Data
// ═══════════════════════════════════════════════════════

/** Data collected during an assessment session. */
export interface AssessmentData {
  language: string;
  intake_text: string;
  patient_age_days: number | null;
  patient_sex: string;
  patient_weight_kg: number | null;
  birth_setting: string;
  include_placenta: boolean;
  images: Record<string, string>;   // { face: base64, eyes: base64, ... }
  respiratory_rate: number | null;
  respiratory_confidence: string | null;
  breaths_counted: number | null;
  /** Base64-encoded audio clip for cry/sound analysis (optional) */
  audio_clip: string | null;
  /** Video frames (base64 JPEGs) for respiratory video analysis (optional) */
  video_frames: string[];
}

/** Create a fresh, empty assessment. */
export function createEmptyAssessment(): AssessmentData {
  return {
    language: 'en',
    intake_text: '',
    patient_age_days: null,
    patient_sex: '',
    patient_weight_kg: null,
    birth_setting: '',
    include_placenta: false,
    images: {},
    respiratory_rate: null,
    respiratory_confidence: null,
    breaths_counted: null,
    audio_clip: null,
    video_frames: [],
  };
}

// ═══════════════════════════════════════════════════════
// Streaming Events (from backend SSE)
// ═══════════════════════════════════════════════════════

export interface StreamEvent {
  type: 'content' | 'thinking' | 'tool_call' | 'tool_result' | 'pass_start' | 'pass_complete' | 'done' | 'error';
  text?: string;
  pass?: number;
  total?: number;
  label?: string;
  tool_name?: string;
  arguments?: Record<string, unknown>;
  result?: Record<string, unknown>;
  tool_call_id?: string;
  message?: string;
}

// ═══════════════════════════════════════════════════════
// Encounter Records
// ═══════════════════════════════════════════════════════

export interface EncounterSummary {
  encounter_id: string;
  timestamp: string;
  classification: string;
  severity: string;
  patient_age_days: number | null;
  patient_sex: string | null;
  language: string;
}

export interface ToolOutput {
  tool_name: string;
  arguments: Record<string, unknown>;
  result: Record<string, unknown>;
}

// Training Mode

export type LocalizedText = Record<string, string>;

export interface TrainingOption {
  id: string;
  label: LocalizedText;
}

export interface TrainingCasePublic {
  id: string;
  type: string;
  title: LocalizedText;
  prompt: LocalizedText;
  asset_id?: string | null;
  options: TrainingOption[];
}

export interface TrainingModuleSummary {
  id: string;
  title: LocalizedText;
  description: LocalizedText;
  icon: string;
  case_count: number;
  progress?: TrainingModuleProgress;
}

export interface TrainingModule extends TrainingModuleSummary {
  cases: TrainingCasePublic[];
}

export interface TrainingModuleProgress {
  module_id: string;
  case_count: number;
  attempted_cases: number;
  correct_cases: number;
  best_score: number;
}

export interface TrainingProgressSummary {
  total_cases: number;
  attempted_cases: number;
  correct_cases: number;
  average_best_score: number;
  module_stats: TrainingModuleProgress[];
  recommended: {
    module_id: string;
    case_id: string;
    module_title: LocalizedText;
    case_title: LocalizedText;
    reason: string;
  } | null;
  recent_attempts: Array<Record<string, unknown>>;
}

export interface TrainingResult {
  module_id: string;
  case_id: string;
  correct: boolean;
  score: number;
  selected_option_ids: string[];
  correct_option_ids: string[];
  selected_labels: LocalizedText[];
  correct_labels: LocalizedText[];
  classification: string;
  rationale: LocalizedText;
  missed_signs: LocalizedText[];
  action: LocalizedText;
  memory_cue: LocalizedText;
  annotations: Array<Record<string, unknown>>;
}
