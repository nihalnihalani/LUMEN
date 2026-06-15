/**
 * Edge–Cloud status badge
 * =======================
 * A small floating widget that makes the EdgeAgent behaviour visible:
 *   - which provider is active (Qwen Cloud ✓ / Local fallback / Offline)
 *   - cloud latency + how many encounters are queued for OSS sync
 *   - a privacy toggle (force on-device) and a patient-id field (memory)
 *   - a "Sync now" button to flush the offline queue on reconnect
 *
 * Self-contained and mounted from main.ts, so it never touches app.ts.
 */

import { getEdgeStatus, syncOffline } from './api';
import { getEdgeState, setPrivacySensitive, setPatientId } from './edgeState';
import { isNativePlatform, nativeOnDeviceAvailable } from './native';

const POLL_MS = 5000;
let onDeviceReady = false; // native on-device Qwen3-VL-4B bridge loaded

function el(tag: string, cls?: string, text?: string): HTMLElement {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

export function mountEdgeBadge(): void {
  if (document.getElementById('edge-badge')) return;

  const root = el('div');
  root.id = 'edge-badge';
  root.setAttribute(
    'style',
    'position:fixed;bottom:12px;right:12px;z-index:9999;font-family:system-ui,sans-serif;' +
      'background:#101418;color:#e8eaed;border:1px solid #2a2f36;border-radius:10px;' +
      'padding:10px 12px;box-shadow:0 4px 16px rgba(0,0,0,.35);min-width:220px;font-size:12px;',
  );

  const title = el('div', undefined, 'Edge ⇄ Cloud');
  title.setAttribute('style', 'font-weight:700;margin-bottom:6px;letter-spacing:.3px;');
  const dot = el('span');
  dot.id = 'edge-dot';
  dot.setAttribute('style', 'display:inline-block;width:9px;height:9px;border-radius:50%;background:#888;margin-right:6px;');
  title.prepend(dot);

  const line = el('div');
  line.id = 'edge-line';
  line.textContent = 'checking…';
  line.setAttribute('style', 'margin-bottom:8px;color:#aeb4bd;');

  // Patient id (memory)
  const pidWrap = el('div');
  pidWrap.setAttribute('style', 'display:flex;gap:6px;align-items:center;margin-bottom:6px;');
  const pidLabel = el('span', undefined, 'Patient');
  const pid = document.createElement('input');
  pid.type = 'text';
  pid.placeholder = 'patient id (memory)';
  pid.value = getEdgeState().patientId;
  pid.setAttribute('style', 'flex:1;background:#0b0e11;border:1px solid #2a2f36;color:#e8eaed;border-radius:6px;padding:3px 6px;font-size:12px;');
  pid.addEventListener('change', () => setPatientId(pid.value));
  pidWrap.append(pidLabel, pid);

  // Privacy toggle (force local)
  const privWrap = el('label');
  privWrap.setAttribute('style', 'display:flex;gap:6px;align-items:center;margin-bottom:8px;cursor:pointer;');
  const priv = document.createElement('input');
  priv.type = 'checkbox';
  priv.checked = getEdgeState().privacySensitive;
  priv.addEventListener('change', () => setPrivacySensitive(priv.checked));
  privWrap.append(priv, el('span', undefined, 'Privacy: force on-device'));

  // Sync button
  const sync = document.createElement('button');
  sync.textContent = 'Sync now';
  sync.setAttribute('style', 'width:100%;background:#1a73e8;color:#fff;border:0;border-radius:6px;padding:5px;cursor:pointer;font-size:12px;');
  sync.addEventListener('click', async () => {
    sync.disabled = true;
    sync.textContent = 'Syncing…';
    const res = await syncOffline();
    sync.textContent = `Synced ${res.synced ?? 0} · ${res.remaining ?? 0} left`;
    setTimeout(() => {
      sync.textContent = 'Sync now';
      sync.disabled = false;
    }, 2500);
  });

  root.append(title, line, pidWrap, privWrap, sync);
  document.body.appendChild(root);

  // On a device, check whether the native on-device model is ready (shown in badge).
  if (isNativePlatform()) {
    void nativeOnDeviceAvailable().then((ok) => {
      onDeviceReady = ok;
    });
  }

  void refresh();
  setInterval(refresh, POLL_MS);
}

async function refresh(): Promise<void> {
  const dot = document.getElementById('edge-dot');
  const line = document.getElementById('edge-line');
  if (!dot || !line) return;
  const s = await getEdgeStatus();
  if (!s) {
    dot.style.background = '#888';
    line.textContent = 'backend offline';
    return;
  }
  const cloudOk = s.cloud?.status === 'ok';
  const localOk = s.local?.status === 'ok';
  const active = s.active === 'cloud' && cloudOk ? 'cloud' : localOk ? 'local' : 'none';

  if (active === 'cloud') {
    dot.style.background = '#34a853';
    line.textContent = `Qwen Cloud ✓  ${s.cloud?.latency_ms ?? '–'}ms`;
  } else if (active === 'local') {
    dot.style.background = '#fbbc04';
    line.textContent = cloudOk ? 'Local (forced)' : 'Local fallback (cloud unreachable)';
  } else {
    dot.style.background = '#ea4335';
    line.textContent = 'no provider reachable';
  }
  const queued = s.oss?.pending_offline ?? 0;
  if (queued > 0) line.textContent += `  ·  ${queued} queued`;
  if (onDeviceReady) line.textContent += '  ·  on-device ✓';
}
