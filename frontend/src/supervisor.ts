/**
 * Supervisor triage view
 * ======================
 * Standalone page (supervisor.html) for the human-in-the-loop step: lists the
 * RED/YELLOW encounters the Triage Agent escalated, and lets a supervisor
 * acknowledge and resolve them. Kept separate from the CHW app.
 */

import {
  fetchTriageQueue,
  acknowledgeTriage,
  resolveTriage,
  type TriageItem,
} from './api';

function supervisorName(): string {
  return (document.getElementById('supervisor') as HTMLInputElement)?.value || 'supervisor';
}

function itemView(item: TriageItem): HTMLElement {
  const wrap = document.createElement('div');
  wrap.className = 'item';

  const row = document.createElement('div');
  row.className = 'row';
  const pill = document.createElement('span');
  pill.className = `pill ${item.traffic_light}`;
  pill.textContent = `${item.traffic_light} · ${item.priority}`;
  const cls = document.createElement('strong');
  cls.textContent = item.classification || '(unclassified)';
  const meta = document.createElement('span');
  meta.className = 'muted';
  const bits = [
    item.patient_id ? `patient ${item.patient_id}` : null,
    item.age_days != null ? `${item.age_days}d` : null,
    item.served_by ? `via ${item.served_by}` : null,
    item.status,
  ].filter(Boolean);
  meta.textContent = bits.join(' · ');
  row.append(pill, cls, meta);

  const signs = document.createElement('div');
  signs.className = 'signs';
  signs.textContent = (item.danger_signs || []).length
    ? `Danger signs: ${item.danger_signs.join(', ')}`
    : 'No coded danger signs';

  const summary = document.createElement('div');
  summary.className = 'summary';
  summary.textContent = item.summary || '';

  const actions = document.createElement('div');
  actions.className = 'row';
  actions.style.marginTop = '10px';
  const note = document.createElement('input');
  note.placeholder = 'note (optional)';
  note.style.flex = '1';

  const ackBtn = document.createElement('button');
  ackBtn.className = 'secondary';
  ackBtn.textContent = 'Acknowledge';
  ackBtn.disabled = item.status !== 'open';
  ackBtn.addEventListener('click', async () => {
    await acknowledgeTriage(item.id, supervisorName(), note.value);
    await render();
  });

  const resolveBtn = document.createElement('button');
  resolveBtn.textContent = 'Resolve / sign off';
  resolveBtn.addEventListener('click', async () => {
    await resolveTriage(item.id, supervisorName(), note.value, 'reviewed');
    await render();
  });

  actions.append(note, ackBtn, resolveBtn);
  wrap.append(row, signs, summary, actions);
  return wrap;
}

async function render(): Promise<void> {
  const queueEl = document.getElementById('queue')!;
  const statsEl = document.getElementById('stats')!;
  const { items, stats } = await fetchTriageQueue('open');
  statsEl.textContent = `${stats.open ?? 0} open · ${stats.high ?? 0} high-priority · ${stats.resolved ?? 0} resolved`;
  queueEl.innerHTML = '';
  if (!items.length) {
    const empty = document.createElement('div');
    empty.className = 'empty';
    empty.textContent = 'No open escalations. 🎉';
    queueEl.appendChild(empty);
    return;
  }
  for (const item of items) queueEl.appendChild(itemView(item));
}

document.getElementById('refresh')?.addEventListener('click', () => void render());
void render();
setInterval(() => void render(), 8000);
