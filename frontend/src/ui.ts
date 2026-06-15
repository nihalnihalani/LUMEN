/**
 * LUMEN UI Renderer
 * ==================
 * DOM rendering utilities for the streaming display, tool cards,
 * classification banners, and encounter history.
 *
 * This module handles all visual updates during the assessment flow:
 *   - Real-time streamed text rendering
 *   - Thinking/reasoning block detection and display
 *   - Tool call result cards
 *   - Classification severity banners
 *   - Encounter history list
 */

import { StreamEvent, ToolOutput, EncounterSummary, AssessmentData } from './types';
import { t } from './i18n';

// ═══════════════════════════════════════════════════════
// 21-Check Checklist Types
// ═══════════════════════════════════════════════════════

export interface CheckItem {
  id: number;
  name: string;
  status: 'NORMAL' | 'DETECTED' | 'NOT_TESTED';
  detail: string;
}

/** The canonical list of 21 check names, in order. */
const CHECK_NAMES: string[] = [
  'Jaundice', 'Cyanosis', 'Pallor', 'Skin pustules', 'Omphalitis',
  'Chest indrawing', 'Nasal flaring', 'Visible wasting', 'Bulging fontanelle',
  'Lethargy or poor tone', 'Dysmorphic features', 'Gestational age',
  'Visual weight estimate', 'Fast breathing', 'Cry quality',
  'Grunting or stridor', "Mother's report", 'Hypothermia risk',
  'Dehydration', 'Breastfeeding assessment', 'Mother health screen',
];

// ═══════════════════════════════════════════════════════
// Streaming Content Display
// ═══════════════════════════════════════════════════════

/**
 * State tracker for the streaming display.
 * Tracks whether we're inside a thinking block to route
 * content to the correct panel.
 */
interface StreamState {
  fullText: string;
  thinkingText: string;
  visibleText: string;
  inThinkingBlock: boolean;
  toolOutputs: ToolOutput[];
}

/** Create a fresh stream state. */
export function createStreamState(): StreamState {
  return {
    fullText: '',
    thinkingText: '',
    visibleText: '',
    inThinkingBlock: false,
    toolOutputs: [],
  };
}

/**
 * Process a stream event and update the UI.
 *
 * The model emits reasoning in <|channel>thought\n...<channel|> blocks.
 * We detect these in real-time and route content to either the thinking
 * panel or the visible response panel.
 */
export function processStreamEvent(
  event: StreamEvent,
  state: StreamState,
): StreamState {
  switch (event.type) {
    case 'content': {
      const text = event.text || '';
      state.fullText += text;

      // Detect thinking block boundaries
      // Start: <|channel>thought
      if (state.fullText.includes('<|channel>thought') && !state.inThinkingBlock) {
        state.inThinkingBlock = true;
        // Show the thinking section
        const thinkingSection = document.getElementById('thinking-section');
        if (thinkingSection) thinkingSection.classList.remove('hidden');
      }

      // End: <channel|>
      if (state.inThinkingBlock && state.fullText.includes('<channel|>')) {
        state.inThinkingBlock = false;
      }

      if (state.inThinkingBlock) {
        // Route to thinking panel
        state.thinkingText += text;
        const thinkingContent = document.getElementById('thinking-content');
        if (thinkingContent) {
          // Strip the opening tag for display
          const displayText = state.thinkingText
            .replace(/<\|channel>thought\n?/g, '')
            .replace(/<channel\|>/g, '');
          thinkingContent.textContent = displayText;
          thinkingContent.scrollTop = thinkingContent.scrollHeight;
        }
      } else {
        // Route to visible response panel
        // Strip any thinking block remnants
        const cleanText = text
          .replace(/<\|channel>thought\n?/g, '')
          .replace(/<channel\|>/g, '');
        if (cleanText) {
          state.visibleText += cleanText;
          const responseContent = document.getElementById('response-content');
          if (responseContent) {
            // Clear loading indicator on first content
            if (responseContent.querySelector('.loading-indicator')) {
              responseContent.innerHTML = '';
            }
            responseContent.textContent = state.visibleText;
          }
        }
      }
      break;
    }

    case 'tool_call': {
      renderToolCall(event.tool_name || 'unknown', event.arguments || {});
      break;
    }

    case 'tool_result': {
      const output: ToolOutput = {
        tool_name: event.tool_name || 'unknown',
        arguments: event.arguments || {},
        result: event.result || {},
      };
      state.toolOutputs.push(output);
      renderToolResult(output);
      break;
    }

    case 'error': {
      const responseContent = document.getElementById('response-content');
      if (responseContent) {
        responseContent.innerHTML = `
          <div style="color: var(--color-danger); display: flex; align-items: center; gap: 8px;">
            <span class="material-symbols-outlined">error</span>
            <span>${event.message || 'An error occurred'}</span>
          </div>`;
      }
      break;
    }

    case 'done':
      // Assessment complete — content has been fully streamed
      break;

    // Multi-pass progress events
    case 'pass_start' as any: {
      const passNum = (event as any).pass || 0;
      const totalPasses = (event as any).total || 3;
      const passLabel = (event as any).label || `Pass ${passNum}`;

      // Update a pass progress indicator
      const responseContent = document.getElementById('response-content');
      if (responseContent) {
        // Add a pass separator
        if (passNum > 1) {
          const separator = document.createElement('div');
          separator.className = 'pass-separator';
          separator.innerHTML = `
            <span class="material-symbols-outlined" style="font-size: 16px; color: var(--color-primary);">check_circle</span>
            <span>Pass ${passNum - 1} complete</span>`;
          responseContent.appendChild(separator);
        }
        // Clear loading indicator and add pass header
        if (responseContent.querySelector('.loading-indicator')) {
          responseContent.innerHTML = '';
        }
        const passHeader = document.createElement('div');
        passHeader.className = 'pass-header';
        passHeader.innerHTML = `
          <span class="material-symbols-outlined spinning" style="font-size: 18px; color: var(--color-primary);">progress_activity</span>
          <span>Pass ${passNum}/${totalPasses}: ${passLabel}</span>`;
        responseContent.appendChild(passHeader);
      }
      break;
    }

    case 'pass_complete' as any:
      // Pass complete — next pass will start or assessment is done
      break;
  }

  return state;
}

// ═══════════════════════════════════════════════════════
// Tool Call & Result Rendering
// ═══════════════════════════════════════════════════════

/** Tool display metadata mapping */
const TOOL_DISPLAY: Record<string, { icon: string; label: string }> = {
  calculate_zscore: { icon: 'monitoring', label: 'WHO Z-Score Calculation' },
  calculate_medication_dose: { icon: 'medication', label: 'Medication Dosing' },
  generate_referral_letter: { icon: 'clinical_notes', label: 'Referral Letter' },
  calculate_ors_volume: { icon: 'water_drop', label: 'ORS Volume Calculation' },
  suggest_followup_date: { icon: 'event', label: 'Follow-up Scheduling' },
  estimate_weight_from_image: { icon: 'photo_camera', label: 'Visual Weight Estimate' },
  estimate_gestational_age: { icon: 'footprint', label: 'Gestational Age Estimate' },
  assess_dehydration: { icon: 'water_drop', label: 'Dehydration Assessment' },
  assess_hypothermia: { icon: 'ac_unit', label: 'Hypothermia Risk Assessment' },
  get_psbi_protocol: { icon: 'medical_information', label: 'PSBI Outpatient Protocol' },
  screen_dysmorphic_features: { icon: 'face', label: 'Dysmorphic Feature Screen' },
  assess_breastfeeding: { icon: 'restaurant', label: 'Breastfeeding Assessment' },
};

function renderToolCall(name: string, args: Record<string, unknown>): void {
  const container = document.getElementById('tool-results');
  if (!container) return;

  const display = TOOL_DISPLAY[name] || { icon: 'build', label: name };

  const card = document.createElement('div');
  card.className = 'tool-card';
  card.innerHTML = `
    <div class="tool-card-header">
      <span class="material-symbols-outlined">${display.icon}</span>
      <span>${display.label}</span>
      <span style="margin-left: auto; font-size: 0.75rem; color: var(--color-on-surface-subtle);">
        Calculating…
      </span>
    </div>
    <div class="tool-card-body">
      <table>
        ${Object.entries(args).map(([k, v]) =>
          `<tr><td>${formatKey(k)}</td><td>${v}</td></tr>`
        ).join('')}
      </table>
    </div>`;
  container.appendChild(card);
}

function renderToolResult(output: ToolOutput): void {
  const container = document.getElementById('tool-results');
  if (!container) return;

  const display = TOOL_DISPLAY[output.tool_name] || { icon: 'build', label: output.tool_name };

  // Replace the "Calculating…" card with the result
  const cards = container.querySelectorAll('.tool-card');
  const lastCard = cards[cards.length - 1];
  if (lastCard) {
    lastCard.innerHTML = `
      <div class="tool-card-header">
        <span class="material-symbols-outlined">${display.icon}</span>
        <span>${display.label}</span>
        <span style="margin-left: auto; font-size: 0.75rem; color: var(--color-success);">
          ✓ Complete
        </span>
      </div>
      <div class="tool-card-body">
        <table>
          ${Object.entries(output.result)
            .filter(([k]) => !k.startsWith('⚠️'))
            .map(([k, v]) =>
              `<tr><td>${formatKey(k)}</td><td>${formatValue(v)}</td></tr>`
            ).join('')}
        </table>
        ${output.result['⚠️ disclaimer'] ?
          `<p style="margin-top: 8px; font-size: 0.75rem; color: var(--color-warning); font-style: italic;">
            ⚠️ ${output.result['⚠️ disclaimer']}
          </p>` : ''}
      </div>`;
  }
}

// ═══════════════════════════════════════════════════════
// Classification & Results Rendering
// ═══════════════════════════════════════════════════════

/**
 * Classify the severity from the model's response text.
 * Uses keyword matching to determine the traffic-light classification.
 */
function classifyFromStructuredSummary(text: string): {
  severity: 'urgent' | 'treatment' | 'home' | 'unknown';
  classification: string;
} | null {
  const match = text.match(/STRUCTURED_SUMMARY_JSON\s*:?\s*(?:\r?\n)?\s*(\{[^\r\n]+\})/i);
  if (!match) return null;

  try {
    const summary = JSON.parse(match[1]) as {
      classification?: string;
      traffic_light?: string;
    };
    const value = `${summary.classification || ''} ${summary.traffic_light || ''}`.toUpperCase();
    if (value.includes('URGENT_REFERRAL') || value.includes('RED')) {
      return { severity: 'urgent', classification: 'Possible Serious Bacterial Infection â€” URGENT REFERRAL' };
    }
    if (value.includes('TREATMENT_NEEDED') || value.includes('YELLOW')) {
      return { severity: 'treatment', classification: 'Local Bacterial Infection â€” Treatment Required' };
    }
    if (value.includes('HOME_CARE') || value.includes('GREEN')) {
      return { severity: 'home', classification: 'No Danger Signs â€” Home Care Advice' };
    }
  } catch {
    return null;
  }

  return null;
}

export function classifyFromText(text: string): {
  severity: 'urgent' | 'treatment' | 'home' | 'unknown';
  classification: string;
} {
  const structured = classifyFromStructuredSummary(text);
  if (structured) return structured;

  const lower = text.toLowerCase();
  const finalSections = [...text.matchAll(/CLASSIFICATION\s*\n([^\n]+)/gi)];
  const finalLine = finalSections.length > 0
    ? finalSections[finalSections.length - 1][1].toLowerCase()
    : '';

  if (finalLine.includes('urgent referral') || finalLine.includes('possible serious bacterial infection') ||
      /\bred\b/.test(finalLine)) {
    return { severity: 'urgent', classification: 'Possible Serious Bacterial Infection â€” URGENT REFERRAL' };
  }

  if (finalLine.includes('treatment needed') || finalLine.includes('local bacterial infection') ||
      /\byellow\b/.test(finalLine)) {
    return { severity: 'treatment', classification: 'Local Bacterial Infection â€” Treatment Required' };
  }

  if (finalLine.includes('home care') || finalLine.includes('no infection') ||
      finalLine.includes('healthy') || /\bgreen\b/.test(finalLine)) {
    return { severity: 'home', classification: 'No Danger Signs â€” Home Care Advice' };
  }

  if (lower.includes('urgent referral') || lower.includes('serious bacterial infection') ||
      lower.includes('🔴') || lower.includes('pink classification') ||
      lower.includes('refer urgently')) {
    return { severity: 'urgent', classification: 'Possible Serious Bacterial Infection — URGENT REFERRAL' };
  }

  if (lower.includes('local bacterial infection') || lower.includes('local infection') ||
      lower.includes('🟡') || lower.includes('yellow classification') ||
      lower.includes('treatment needed') || lower.includes('treatment at home')) {
    return { severity: 'treatment', classification: 'Local Bacterial Infection — Treatment Required' };
  }

  if (lower.includes('no infection') || lower.includes('healthy') ||
      lower.includes('🟢') || lower.includes('green classification') ||
      lower.includes('home care') || lower.includes('no danger signs')) {
    return { severity: 'home', classification: 'No Danger Signs — Home Care Advice' };
  }

  return { severity: 'unknown', classification: 'Assessment Complete' };
}

/**
 * Update the classification banner on the results screen.
 */
export function renderClassification(
  severity: 'urgent' | 'treatment' | 'home' | 'unknown',
  classification: string,
): void {
  const banner = document.getElementById('classification-banner');
  const icon = document.getElementById('classification-icon');
  const label = document.getElementById('classification-label');
  if (!banner || !icon || !label) return;

  // Remove previous severity classes
  banner.className = 'classification-banner';

  switch (severity) {
    case 'urgent':
      banner.classList.add('severity-urgent');
      icon!.textContent = 'emergency';
      break;
    case 'treatment':
      banner.classList.add('severity-treatment');
      icon!.textContent = 'medical_services';
      break;
    case 'home':
      banner.classList.add('severity-home');
      icon!.textContent = 'check_circle';
      break;
    default:
      banner.classList.add('severity-unknown');
      icon!.textContent = 'pending';
  }

  label!.textContent = classification;
}

// ═══════════════════════════════════════════════════════
// Encounter History Rendering
// ═══════════════════════════════════════════════════════

export function renderEncounterList(encounters: EncounterSummary[]): void {
  const container = document.getElementById('encounter-list');
  if (!container) return;

  if (encounters.length === 0) {
    container.innerHTML = `
      <div class="empty-state">
        <span class="material-symbols-outlined">folder_open</span>
        <p>No encounters yet</p>
      </div>`;
    return;
  }

  container.innerHTML = encounters.map(enc => {
    const severityClass = enc.severity === 'urgent_referral' ? 'urgent' :
                          enc.severity === 'treatment' ? 'treatment' : 'home';
    const date = new Date(enc.timestamp).toLocaleString();
    const ageStr = enc.patient_age_days != null ? `${enc.patient_age_days} days old` : '';
    const sexStr = enc.patient_sex || '';
    const detail = [ageStr, sexStr].filter(Boolean).join(' · ');

    return `
      <div class="encounter-card" data-id="${enc.encounter_id}">
        <div class="encounter-severity-dot ${severityClass}"></div>
        <div class="encounter-info">
          <strong>${enc.encounter_id}</strong>
          <span>${date}${detail ? ' · ' + detail : ''}</span>
        </div>
        <span class="material-symbols-outlined" style="color: var(--color-on-surface-subtle)">
          chevron_right
        </span>
      </div>`;
  }).join('');
}

// ═══════════════════════════════════════════════════════
// Connection Status
// ═══════════════════════════════════════════════════════

export function updateConnectionStatus(status: 'checking' | 'ok' | 'error', message?: string): void {
  const chip = document.getElementById('connection-status');
  if (!chip) return;

  chip.className = `status-chip status-${status}`;
  const text = chip.querySelector('.status-text');
  if (text) {
    text.textContent = status === 'ok' ? t('status_connected') :
                       status === 'error' ? (message || t('status_offline')) :
                       t('status_checking');
  }
}

// ═══════════════════════════════════════════════════════
// Progress Bar
// ═══════════════════════════════════════════════════════

export function updateProgress(current: number, total: number, label: string): void {
  const progressBar = document.getElementById('phase-progress');
  const fill = document.getElementById('progress-fill');
  const phaseLabel = document.getElementById('phase-label');

  if (progressBar) progressBar.classList.remove('hidden');
  if (fill) fill.style.width = `${(current / total) * 100}%`;
  if (phaseLabel) phaseLabel.textContent = label;
}

export function hideProgress(): void {
  const progressBar = document.getElementById('phase-progress');
  if (progressBar) progressBar.classList.add('hidden');
}

// ═══════════════════════════════════════════════════════
// Utility Helpers
// ═══════════════════════════════════════════════════════

/** Convert snake_case keys to Title Case for display. */
function formatKey(key: string): string {
  return key.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
}

/** Format values for display in tool result tables. */
function formatValue(value: unknown): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'number') return String(value);
  if (Array.isArray(value)) return value.join(', ');
  if (typeof value === 'object') return JSON.stringify(value, null, 2);
  return String(value);
}

/**
 * Reset the reasoning screen for a new assessment.
 * Clears all streamed content and shows the loading indicator.
 */
export function resetReasoningScreen(): void {
  const thinkingSection = document.getElementById('thinking-section');
  const thinkingContent = document.getElementById('thinking-content');
  const responseContent = document.getElementById('response-content');
  const toolResults = document.getElementById('tool-results');

  if (thinkingSection) thinkingSection.classList.add('hidden');
  if (thinkingContent) thinkingContent.textContent = '';
  if (toolResults) toolResults.innerHTML = '';

  if (responseContent) {
    responseContent.innerHTML = `
      <div class="loading-indicator">
        <div class="loading-dots">
          <span></span><span></span><span></span>
        </div>
        <p>${t('loading_text')}</p>
      </div>`;
  }
}

// ═══════════════════════════════════════════════════════
// Data Summary (pre-reasoning overview)
// ═══════════════════════════════════════════════════════

/**
 * Render a chip-based summary of all data collected before sending
 * to the model. Builds trust and lets the CHW verify what's being sent.
 */
export function renderDataSummary(data: AssessmentData): void {
  const container = document.getElementById('data-summary');
  if (!container) return;

  const chips: string[] = [];

  // Image count
  const imgCount = Object.keys(data.images).length;
  if (imgCount > 0) {
    chips.push(`<div class="summary-chip"><span class="material-symbols-outlined">photo_camera</span>${imgCount} ${t('summary_images')}</div>`);
  }

  // Respiratory rate
  if (data.respiratory_rate != null) {
    chips.push(`<div class="summary-chip"><span class="material-symbols-outlined">pulmonology</span>${t('summary_resp_rate')}: ${data.respiratory_rate}/min</div>`);
  }

  // Weight
  if (data.patient_weight_kg != null) {
    chips.push(`<div class="summary-chip"><span class="material-symbols-outlined">monitor_weight</span>${t('summary_weight')}: ${data.patient_weight_kg} kg</div>`);
  }

  // Age
  if (data.patient_age_days != null) {
    chips.push(`<div class="summary-chip"><span class="material-symbols-outlined">calendar_today</span>${data.patient_age_days} ${t('label_age')}</div>`);
  }

  container.innerHTML = chips.join('');
}

// ═══════════════════════════════════════════════════════
// 21-Check Checklist Parser & Renderer
// ═══════════════════════════════════════════════════════

/**
 * Parse the model's structured checklist output into an array of CheckItems.
 * Handles the numbered format: "1. Jaundice: DETECTED — yellow skin on trunk"
 */
export function parseChecklist(text: string): CheckItem[] {
  const checks: CheckItem[] = [];

  for (let i = 0; i < CHECK_NAMES.length; i++) {
    const id = i + 1;
    const name = CHECK_NAMES[i];

    // Try to find this check in the text using multiple patterns
    // Pattern: "N. Name: STATUS — detail" or "N. Name: STATUS - detail"
    const escapedName = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const regex = new RegExp(
      `${id}\\.\\s*${escapedName}[^:]*:\\s*(NORMAL|DETECTED|NOT_TESTED|NOT TESTED)\\s*[—\-]\\s*(.*)`,
      'i'
    );
    const match = text.match(regex);

    if (match) {
      let status = match[1].toUpperCase().replace(' ', '_') as CheckItem['status'];
      if (status === 'NOT_TESTED' || status === ('NOT TESTED' as any)) status = 'NOT_TESTED';
      checks.push({
        id,
        name,
        status: status as CheckItem['status'],
        detail: match[2].trim(),
      });
    } else {
      // Check not found in text — mark as NOT_TESTED
      checks.push({
        id,
        name,
        status: 'NOT_TESTED',
        detail: 'Not evaluated',
      });
    }
  }

  return checks;
}

/**
 * Render the 21-check checklist as an HTML grid.
 * Returns HTML string for embedding in results or report.
 */
export function renderChecklistHTML(checks: CheckItem[]): string {
  const rows = checks.map(c => {
    const statusIcon =
      c.status === 'NORMAL' ? '<span class="check-icon check-normal">check_circle</span>' :
      c.status === 'DETECTED' ? '<span class="check-icon check-detected">warning</span>' :
      '<span class="check-icon check-skipped">radio_button_unchecked</span>';
    const statusClass =
      c.status === 'NORMAL' ? 'check-row-normal' :
      c.status === 'DETECTED' ? 'check-row-detected' :
      'check-row-skipped';

    return `
      <div class="check-row ${statusClass}">
        <span class="material-symbols-outlined">${statusIcon.match(/>([^<]+)</)?.[1] || 'help'}</span>
        <span class="check-name">${c.name}</span>
        <span class="check-detail">${c.detail}</span>
      </div>`;
  }).join('');

  // Count stats
  const normalCount = checks.filter(c => c.status === 'NORMAL').length;
  const detectedCount = checks.filter(c => c.status === 'DETECTED').length;
  const skippedCount = checks.filter(c => c.status === 'NOT_TESTED').length;

  return `
    <div class="checklist-summary">
      <span class="checklist-stat stat-normal">${normalCount} normal</span>
      <span class="checklist-stat stat-detected">${detectedCount} detected</span>
      <span class="checklist-stat stat-skipped">${skippedCount} not tested</span>
    </div>
    <div class="checklist-grid">
      ${rows}
    </div>`;
}
