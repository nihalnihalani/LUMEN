/**
 * Shared edge state
 * =================
 * Tiny module-level store for the EdgeAgent controls so both the status badge
 * (edge.ts) and the API client (api.ts) can read them without coupling to the
 * big app.ts state machine.
 */

interface EdgeState {
  privacySensitive: boolean; // force on-device reasoning (never call the cloud)
  patientId: string; // stable id for cross-visit memory
}

const state: EdgeState = {
  privacySensitive: false,
  patientId: '',
};

type Listener = (s: EdgeState) => void;
const listeners = new Set<Listener>();

export function getEdgeState(): EdgeState {
  return { ...state };
}

export function setPrivacySensitive(value: boolean): void {
  state.privacySensitive = value;
  listeners.forEach((l) => l(getEdgeState()));
}

export function setPatientId(value: string): void {
  state.patientId = value.trim();
  listeners.forEach((l) => l(getEdgeState()));
}

export function onEdgeStateChange(listener: Listener): void {
  listeners.add(listener);
}
