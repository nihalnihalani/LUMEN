/**
 * LUMEN API Client
 * =================
 * Handles all communication with the backend (FastAPI on port 8000)
 * and llama-server (port 8080 for direct health checks).
 *
 * Assessment flow:
 *   1. Frontend sends assessment data to backend via POST /api/assessments
 *   2. Backend constructs multimodal prompt and forwards to llama-server
 *   3. Backend streams SSE events back to frontend
 *   4. Frontend renders content, tool calls, and results in real-time
 */

import {
  AssessmentData,
  StreamEvent,
  EncounterSummary,
  type TrainingModule,
  type TrainingModuleSummary,
  type TrainingProgressSummary,
  type TrainingResult,
} from './types';
import { getEdgeState } from './edgeState';

// ── API base URLs ──
// Configurable so the same frontend works as a local app, a cloud-hosted web
// app, or a mobile (Capacitor) shell pointing at the Alibaba Cloud backend.
// Set VITE_BACKEND_URL at build time (e.g. the Function Compute URL).
const BACKEND_URL =
  ((import.meta as unknown as { env?: Record<string, string> }).env?.VITE_BACKEND_URL) ||
  'http://127.0.0.1:8000';
const LLAMA_URL = 'http://127.0.0.1:8080';

// ═══════════════════════════════════════════════════════
// Health Checks
// ═══════════════════════════════════════════════════════

/**
 * Check if the backend FastAPI server is running.
 */
export async function checkBackendHealth(): Promise<boolean> {
  try {
    const res = await fetch(`${BACKEND_URL}/api/health`, { signal: AbortSignal.timeout(3000) });
    return res.ok;
  } catch {
    return false;
  }
}

/**
 * Check if llama-server is running and responsive.
 * Calls the backend's runtime check endpoint, which in turn pings llama-server.
 */
export async function checkRuntimeHealth(): Promise<{ status: string; message?: string }> {
  try {
    const res = await fetch(`${BACKEND_URL}/api/runtime/check`, {
      method: 'POST',
      signal: AbortSignal.timeout(5000),
    });
    return await res.json();
  } catch {
    return { status: 'error', message: 'Backend not reachable' };
  }
}

// ═══════════════════════════════════════════════════════
// Assessment Streaming
// ═══════════════════════════════════════════════════════

/**
 * Start a new assessment and stream the results.
 *
 * This sends all captured data (images, text, respiratory rate) to the
 * backend, which forwards it to llama-server and streams back SSE events.
 *
 * @param data - The assessment data collected from the UI
 * @param onEvent - Callback for each SSE event (content, tool_call, etc.)
 */
export async function streamAssessment(
  data: AssessmentData,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  // Build the request body matching the backend's AssessmentRequest model
  const body: Record<string, unknown> = {
    language: data.language,
    intake_text: data.intake_text,
    patient_age_days: data.patient_age_days,
    patient_sex: data.patient_sex,
    patient_weight_kg: data.patient_weight_kg,
    birth_setting: data.birth_setting,
    respiratory_rate: data.respiratory_rate,
    respiratory_confidence: data.respiratory_confidence,
    breaths_counted: data.breaths_counted,
  };

  // EdgeAgent controls: longitudinal memory id + privacy (force on-device).
  const edge = getEdgeState();
  if (edge.patientId) body.patient_id = edge.patientId;
  if (edge.privacySensitive) body.privacy_sensitive = true;

  // Add images with their specific field names
  if (data.images.face) body.image_face = data.images.face;
  if (data.images.eyes) body.image_eyes = data.images.eyes;
  if (data.images.chest) body.image_chest = data.images.chest;
  if (data.images.umbilicus) body.image_umbilicus = data.images.umbilicus;
  if (data.images.body) body.image_body = data.images.body;
  if (data.images.foot) body.image_foot = data.images.foot;
  if (data.images.placenta) body.image_placenta = data.images.placenta;

  // Add audio clip for cry analysis
  if (data.audio_clip) body.audio_clip = data.audio_clip;

  // Add video frames for respiratory video analysis
  if (data.video_frames.length > 0) body.video_frames = data.video_frames;

  try {
    const response = await fetch(`${BACKEND_URL}/api/assessments`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      onEvent({ type: 'error', message: `Backend returned HTTP ${response.status}` });
      return;
    }

    if (!response.body) {
      onEvent({ type: 'error', message: 'No response body (streaming not supported)' });
      return;
    }

    // Read the SSE stream
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });

      // Process complete SSE events (each ends with \n\n)
      const events = buffer.split('\n\n');
      buffer = events.pop() || ''; // Keep incomplete event in buffer

      for (const eventStr of events) {
        for (const line of eventStr.split('\n')) {
          if (!line.startsWith('data: ')) continue;
          const jsonStr = line.slice(6); // Strip "data: "
          if (jsonStr === '[DONE]') {
            onEvent({ type: 'done' });
            return;
          }
          try {
            const event: StreamEvent = JSON.parse(jsonStr);
            onEvent(event);
          } catch (e) {
            console.warn('Failed to parse SSE event:', jsonStr, e);
          }
        }
      }
    }

    // If we exit the loop without a 'done' event, send one
    onEvent({ type: 'done' });
  } catch (err) {
    onEvent({
      type: 'error',
      message: `Connection failed: ${err instanceof Error ? err.message : String(err)}`,
    });
  }
}

// ═══════════════════════════════════════════════════════
// Encounter Persistence
// ═══════════════════════════════════════════════════════

/**
 * Save a completed encounter to the backend.
 */
export async function saveEncounter(record: Record<string, unknown>): Promise<string> {
  const res = await fetch(`${BACKEND_URL}/api/encounters`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(record),
  });

  if (!res.ok) throw new Error(`Failed to save encounter: HTTP ${res.status}`);
  const data = await res.json();
  return data.encounter_id;
}

/**
 * Execute one deterministic clinical tool through the backend.
 * Used for UI cards that need exact tool-backed values without asking the LLM
 * to invent safety-critical numbers.
 */
export async function executeClinicalTool(
  toolName: string,
  arguments_: Record<string, unknown>,
): Promise<Record<string, unknown>> {
  const res = await fetch(`${BACKEND_URL}/api/tools/${encodeURIComponent(toolName)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(arguments_),
  });

  if (!res.ok) throw new Error(`Clinical tool failed: HTTP ${res.status}`);
  return await res.json();
}

/**
 * Fetch the list of all past encounters.
 */
export async function fetchEncounters(): Promise<EncounterSummary[]> {
  try {
    const res = await fetch(`${BACKEND_URL}/api/encounters`);
    if (!res.ok) return [];
    return await res.json();
  } catch {
    return [];
  }
}

/**
 * Fetch a single encounter's full record.
 */
export async function fetchEncounter(id: string): Promise<Record<string, unknown> | null> {
  try {
    const res = await fetch(`${BACKEND_URL}/api/encounters/${id}`);
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

// Training Mode

export interface TrainingModulesResponse {
  modules: TrainingModuleSummary[];
  progress: TrainingProgressSummary;
}

export interface TrainingModuleResponse {
  module: TrainingModule;
  progress: TrainingProgressSummary;
}

export function getTrainingAssetUrl(assetId: string): string {
  return `${BACKEND_URL}/api/training/assets/${encodeURIComponent(assetId)}`;
}

export async function fetchTrainingModules(): Promise<TrainingModulesResponse> {
  const res = await fetch(`${BACKEND_URL}/api/training/modules`);
  if (!res.ok) throw new Error(`Failed to load training modules: HTTP ${res.status}`);
  return await res.json();
}

export async function fetchTrainingModule(moduleId: string): Promise<TrainingModuleResponse> {
  const res = await fetch(`${BACKEND_URL}/api/training/modules/${encodeURIComponent(moduleId)}`);
  if (!res.ok) throw new Error(`Failed to load training module: HTTP ${res.status}`);
  return await res.json();
}

export async function fetchTrainingProgress(): Promise<TrainingProgressSummary> {
  const res = await fetch(`${BACKEND_URL}/api/training/progress`);
  if (!res.ok) throw new Error(`Failed to load training progress: HTTP ${res.status}`);
  return await res.json();
}

export async function submitTrainingAttempt(body: {
  module_id: string;
  case_id: string;
  selected_option_id: string;
  language: string;
}): Promise<TrainingResult> {
  const res = await fetch(`${BACKEND_URL}/api/training/attempts`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`Failed to submit training attempt: HTTP ${res.status}`);
  return await res.json();
}

export async function streamTrainingCoach(
  body: {
    module_id: string;
    case_id: string;
    selected_option_id: string;
    language: string;
  },
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  try {
    const response = await fetch(`${BACKEND_URL}/api/training/coach`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      onEvent({ type: 'error', message: `Training coach returned HTTP ${response.status}` });
      return;
    }
    if (!response.body) {
      onEvent({ type: 'error', message: 'No response body from training coach' });
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split('\n\n');
      buffer = events.pop() || '';

      for (const eventStr of events) {
        for (const line of eventStr.split('\n')) {
          if (!line.startsWith('data: ')) continue;
          const jsonStr = line.slice(6);
          if (jsonStr === '[DONE]') {
            onEvent({ type: 'done' });
            return;
          }
          try {
            onEvent(JSON.parse(jsonStr));
          } catch (e) {
            console.warn('Failed to parse training coach event:', jsonStr, e);
          }
        }
      }
    }
    onEvent({ type: 'done' });
  } catch (err) {
    onEvent({
      type: 'error',
      message: `Training coach failed: ${err instanceof Error ? err.message : String(err)}`,
    });
  }
}

// ═══════════════════════════════════════════════════════
// EdgeAgent: routing status, offline sync, triage, memory
// ═══════════════════════════════════════════════════════

export interface EdgeStatus {
  active: 'cloud' | 'local';
  policy: { force_local: boolean; disable_cloud: boolean };
  cloud: { status: string; latency_ms?: number; message?: string };
  local: { status: string; latency_ms?: number; message?: string };
  oss?: { enabled: boolean; pending_offline?: number; reachable?: boolean | null };
}

export async function getEdgeStatus(): Promise<EdgeStatus | null> {
  try {
    const res = await fetch(`${BACKEND_URL}/api/edge/status`, { signal: AbortSignal.timeout(6000) });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

export async function syncOffline(): Promise<{ synced?: number; failed?: number; remaining?: number }> {
  try {
    const res = await fetch(`${BACKEND_URL}/api/edge/sync`, { method: 'POST' });
    if (!res.ok) return { remaining: -1 };
    return await res.json();
  } catch {
    return { remaining: -1 };
  }
}

export interface TriageItem {
  id: string;
  created_at: string;
  status: string;
  priority: string;
  traffic_light: string;
  classification: string;
  danger_signs: string[];
  patient_id?: string;
  age_days?: number;
  served_by?: string;
  summary?: string;
  supervisor?: string | null;
  note?: string | null;
}

export async function fetchTriageQueue(
  status = 'open',
): Promise<{ items: TriageItem[]; stats: Record<string, number> }> {
  const res = await fetch(`${BACKEND_URL}/api/triage/queue?status=${encodeURIComponent(status)}`);
  if (!res.ok) return { items: [], stats: {} };
  return await res.json();
}

export async function acknowledgeTriage(id: string, supervisor: string, note = ''): Promise<TriageItem> {
  const res = await fetch(`${BACKEND_URL}/api/triage/${encodeURIComponent(id)}/acknowledge`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ supervisor, note }),
  });
  if (!res.ok) throw new Error(`acknowledge failed: HTTP ${res.status}`);
  return await res.json();
}

export async function resolveTriage(
  id: string,
  supervisor: string,
  note = '',
  outcome = '',
): Promise<TriageItem> {
  const res = await fetch(`${BACKEND_URL}/api/triage/${encodeURIComponent(id)}/resolve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ supervisor, note, outcome }),
  });
  if (!res.ok) throw new Error(`resolve failed: HTTP ${res.status}`);
  return await res.json();
}

export async function fetchPatientMemory(patientId: string): Promise<Record<string, unknown> | null> {
  try {
    const res = await fetch(`${BACKEND_URL}/api/patients/${encodeURIComponent(patientId)}/memory`);
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}
