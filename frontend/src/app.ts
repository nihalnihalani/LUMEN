/**
 * LUMEN Application State Machine
 * =================================
 * The core controller that drives the entire assessment flow.
 *
 * The app follows a linear state machine:
 *   HOME → INTAKE → VISUAL_FACE → VISUAL_EYES → VISUAL_CHEST →
 *   RESPIRATORY → VISUAL_UMBILICUS → VISUAL_BODY → VISUAL_FOOT →
 *   [VISUAL_PLACENTA] → REASONING → RESULTS
 *
 * Improvements over Phase 1:
 *   - Full i18n: all UI labels switch dynamically when language changes
 *   - 7 camera steps: added foot sole + optional placenta
 *   - Capture flash animation for visual feedback
 *   - Flashlight/torch toggle for dim environments
 *   - Pre-reasoning data summary showing what will be sent to the model
 *   - "Referral Not Possible" button triggering PSBI protocol
 *   - Disclaimer banner on results screen
 *   - Form reset on new assessment
 *   - Accessibility: icon shapes paired with severity colors
 */

import {
  Phase,
  PHASE_ORDER,
  CAMERA_STEPS,
  type AssessmentData,
  type CameraStep,
  type LocalizedText,
  type TrainingCasePublic,
  type TrainingModule,
  type TrainingModuleSummary,
  type TrainingProgressSummary,
  type TrainingResult,
  createEmptyAssessment,
} from './types';
import { CameraManager } from './camera';
import { RespiratoryCounter } from './respiratory';
import { AudioRecorder, recordAudioClip } from './audio';
import { speak, stopSpeaking, stripMarkdown } from './tts';
import {
  streamAssessment,
  checkRuntimeHealth,
  saveEncounter,
  executeClinicalTool,
  fetchEncounters,
  fetchTrainingModules,
  fetchTrainingModule,
  fetchTrainingProgress,
  submitTrainingAttempt,
  streamTrainingCoach,
  getTrainingAssetUrl,
} from './api';
import {
  createStreamState,
  processStreamEvent,
  classifyFromText,
  renderClassification,
  renderEncounterList,
  updateConnectionStatus,
  updateProgress,
  hideProgress,
  resetReasoningScreen,
  renderDataSummary,
  parseChecklist,
  renderChecklistHTML,
} from './ui';
import { t, setLanguage, getLang, LANGUAGE_NAMES, type Language } from './i18n';

type ResultSeverity = 'urgent' | 'treatment' | 'home' | 'unknown';

export class LUMENApp {
  private phase: Phase = Phase.HOME;
  private assessment: AssessmentData = createEmptyAssessment();
  private camera: CameraManager;
  private respCounter: RespiratoryCounter;
  private audioRecorder: AudioRecorder;
  private currentCameraStepIndex = 0;
  private fullResponseText = '';
  /** Filtered CAMERA_STEPS for the current assessment (excludes placenta if not enabled) */
  private activeSteps: CameraStep[] = [];
  private _isSpeaking = false;
  private trainingModules: TrainingModuleSummary[] = [];
  private trainingProgress: TrainingProgressSummary | null = null;
  private activeTrainingModule: TrainingModule | null = null;
  private activeTrainingCaseIndex = 0;
  private selectedTrainingOptionId = '';
  private lastTrainingResult: TrainingResult | null = null;

  constructor() {
    this.camera = new CameraManager('camera-video', 'camera-overlay');
    this.respCounter = new RespiratoryCounter(15);
    this.audioRecorder = new AudioRecorder();
    this.setupAudioRecorder();
    this.populateLanguageSelector();
    this.bindEvents();
    this.checkConnection();
  }

  // ═══════════════════════════════════════════════════════
  // Audio Recorder Setup
  // ═══════════════════════════════════════════════════════

  private setupAudioRecorder(): void {
    this.audioRecorder.onStateChange = (state) => {
      const btn = this.el('btn-voice-input');
      const status = this.el('voice-status');
      const icon = btn?.querySelector('.material-symbols-outlined');

      if (state === 'recording') {
        btn?.classList.add('recording');
        if (icon) icon.textContent = 'stop';
        status?.classList.remove('hidden');
        const statusText = this.el('voice-status-text');
        if (statusText) statusText.textContent = t('voice_listening');
      } else if (state === 'processing') {
        btn?.classList.add('processing');
        if (icon) icon.textContent = 'hourglass_top';
        const statusText = this.el('voice-status-text');
        if (statusText) statusText.textContent = t('voice_processing');
      } else {
        btn?.classList.remove('recording', 'processing');
        if (icon) icon.textContent = 'mic';
        status?.classList.add('hidden');
      }
    };

    this.audioRecorder.onTranscription = (text) => {
      const textarea = this.el('input-observations') as HTMLTextAreaElement;
      if (textarea) {
        // Append transcribed text with a space separator
        const existing = textarea.value.trim();
        textarea.value = existing ? `${existing} ${text}` : text;
      }
    };

    this.audioRecorder.onError = (message) => {
      console.warn('[Voice Input]', message);
      const statusText = this.el('voice-status-text');
      if (statusText) {
        statusText.textContent = message;
        setTimeout(() => {
          this.el('voice-status')?.classList.add('hidden');
        }, 3000);
      }
    };

    this.audioRecorder.onAudioLevel = (level) => {
      const bar = this.el('voice-level');
      if (bar) {
        bar.style.width = `${Math.round(level * 100)}%`;
      }
    };
  }

  // ═══════════════════════════════════════════════════════
  // Language Selector Population
  // ═══════════════════════════════════════════════════════

  /**
   * Populate the language dropdown with all 12 supported languages.
   * Each option shows the language name in its native script.
   */
  private populateLanguageSelector(): void {
    const select = this.el('input-language') as HTMLSelectElement;
    if (!select) return;

    select.innerHTML = '';
    for (const [code, name] of Object.entries(LANGUAGE_NAMES)) {
      const option = document.createElement('option');
      option.value = code;
      option.textContent = name;
      select.appendChild(option);
    }
    select.value = 'en';
  }

  // ═══════════════════════════════════════════════════════
  // Event Binding
  // ═══════════════════════════════════════════════════════

  private bindEvents(): void {
    // ── Home screen ──
    this.el('btn-new-assessment')?.addEventListener('click', () => this.startNewAssessment());
    this.el('btn-history')?.addEventListener('click', () => this.showHistory());
    this.el('btn-followups')?.addEventListener('click', () => this.showHistory()); // Same view for now
    this.el('btn-training')?.addEventListener('click', () => this.showTraining());

    // ── Back button ──
    this.el('btn-back')?.addEventListener('click', () => this.goHome());

    // ── Intake screen ──
    this.el('btn-start-capture')?.addEventListener('click', () => this.startCapture());

    // ── Language change → live UI translation ──
    this.el('input-language')?.addEventListener('change', (e) => {
      const lang = (e.target as HTMLSelectElement).value as Language;
      setLanguage(lang);
    });

    // ── Camera screen ──
    this.el('btn-capture')?.addEventListener('click', () => this.captureAndAdvance());
    this.el('btn-skip-capture')?.addEventListener('click', () => this.skipCapture());
    this.el('btn-upload-fallback')?.addEventListener('click', () => this.triggerFileUpload());
    this.el('file-upload')?.addEventListener('change', (e) => this.handleFileUpload(e));
    this.el('btn-flash-toggle')?.addEventListener('click', () => this.toggleFlash());

    // ── Respiratory screen ──
    this.el('btn-start-counting')?.addEventListener('click', () => this.startRespiratoryCount());
    this.el('btn-tap-breath')?.addEventListener('click', () => this.respCounter.tap());
    this.el('btn-skip-respiratory')?.addEventListener('click', () => this.skipRespiratory());
    this.el('btn-record-cry')?.addEventListener('click', () => this.recordCryAudio());

    // ── Settings ──
    this.el('btn-settings')?.addEventListener('click', () => this.openSettings());
    this.el('btn-close-settings')?.addEventListener('click', () => this.closeSettings());
    this.el('settings-overlay')?.addEventListener('click', (e) => {
      if ((e.target as HTMLElement).id === 'settings-overlay') this.closeSettings();
    });

    // ── Results screen ──
    this.el('btn-save-encounter')?.addEventListener('click', () => this.saveCurrentEncounter());
    this.el('btn-new-from-results')?.addEventListener('click', () => this.startNewAssessment());
    this.el('btn-referral-not-possible')?.addEventListener('click', () => this.handleReferralNotPossible());
    this.el('btn-read-aloud')?.addEventListener('click', () => this.toggleReadAloud());

    // ── Voice input ──
    this.el('btn-voice-input')?.addEventListener('click', () => this.toggleVoiceInput());
    this.el('btn-voice-cancel')?.addEventListener('click', () => this.cancelVoiceInput());

    // ── Thinking toggle ──
    this.el('btn-toggle-thinking')?.addEventListener('click', () => this.toggleThinking());
  }

  // ═══════════════════════════════════════════════════════
  // Connection Check
  // ═══════════════════════════════════════════════════════

  private async checkConnection(): Promise<void> {
    updateConnectionStatus('checking');

    const result = await checkRuntimeHealth();
    if (result.status === 'ok') {
      updateConnectionStatus('ok');
    } else {
      updateConnectionStatus('error', result.message);
    }

    // Also update encounter count on home screen
    const encounters = await fetchEncounters();
    const badge = this.el('encounter-count');
    if (badge && encounters.length > 0) {
      badge.textContent = String(encounters.length);
      badge.classList.remove('hidden');
    }
  }

  // ═══════════════════════════════════════════════════════
  // Phase Transitions
  // ═══════════════════════════════════════════════════════

  private setPhase(phase: Phase): void {
    this.phase = phase;

    // Hide all screens, show the target screen
    document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
    const screenId = this.getScreenId(phase);
    const screen = document.getElementById(screenId);
    if (screen) screen.classList.add('active');

    // Update progress bar
    const phaseIndex = PHASE_ORDER.indexOf(phase);
    if (phaseIndex >= 0) {
      const labels: Record<Phase, string> = {
        [Phase.HOME]: '',
        [Phase.INTAKE]: t('intake_title'),
        [Phase.VISUAL_FACE]: t('camera_step_face'),
        [Phase.VISUAL_EYES]: t('camera_step_eyes'),
        [Phase.VISUAL_CHEST]: t('camera_step_chest'),
        [Phase.RESPIRATORY]: t('respiratory_title'),
        [Phase.VISUAL_UMBILICUS]: t('camera_step_umbilicus'),
        [Phase.VISUAL_BODY]: t('camera_step_body'),
        [Phase.VISUAL_FOOT]: t('camera_step_foot'),
        [Phase.VISUAL_PLACENTA]: t('camera_step_placenta'),
        [Phase.REASONING]: t('reasoning_title'),
        [Phase.RESULTS]: t('results_unknown'),
        [Phase.HISTORY]: '',
        [Phase.TRAINING]: t('training_title'),
      };
      updateProgress(phaseIndex + 1, PHASE_ORDER.length, labels[phase] || '');
    }

    // Show/hide back button and progress
    const backBtn = this.el('btn-back');
    if (backBtn) {
      backBtn.classList.toggle('hidden', phase === Phase.HOME);
    }

    if (phase === Phase.HOME || phase === Phase.HISTORY || phase === Phase.TRAINING) {
      hideProgress();
    }
  }

  private getScreenId(phase: Phase): string {
    if (phase === Phase.HOME) return 'screen-home';
    if (phase === Phase.INTAKE) return 'screen-intake';
    if (phase === Phase.HISTORY) return 'screen-history';
    if (phase === Phase.TRAINING) return 'screen-training';
    if (phase === Phase.RESPIRATORY) return 'screen-respiratory';
    if (phase === Phase.REASONING) return 'screen-reasoning';
    if (phase === Phase.RESULTS) return 'screen-results';
    // All visual capture phases share the camera screen
    return 'screen-camera';
  }

  // Training Mode

  private localize(text: LocalizedText | undefined | null): string {
    if (!text) return '';
    const lang = getLang();
    return text[lang] || text.en || Object.values(text)[0] || '';
  }

  private escapeHtml(value: string): string {
    return value
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  private async showTraining(): Promise<void> {
    this.camera.stop();
    this.setPhase(Phase.TRAINING);
    await this.loadTrainingDashboard();
  }

  private async loadTrainingDashboard(): Promise<void> {
    const summary = this.el('training-progress-summary');
    const modules = this.el('training-module-list');
    const panel = this.el('training-case-panel');
    if (summary) {
      summary.innerHTML = `
        <div class="loading-indicator compact">
          <div class="loading-dots"><span></span><span></span><span></span></div>
          <p>Loading curriculum...</p>
        </div>`;
    }
    if (modules) modules.innerHTML = '';
    panel?.classList.add('hidden');

    try {
      const data = await fetchTrainingModules();
      this.trainingModules = data.modules;
      this.trainingProgress = data.progress;
      this.renderTrainingDashboard();
    } catch (err) {
      if (summary) {
        summary.innerHTML = `
          <div class="training-error">
            <span class="material-symbols-outlined">error</span>
            <span>${this.escapeHtml(err instanceof Error ? err.message : String(err))}</span>
          </div>`;
      }
    }
  }

  private renderTrainingDashboard(): void {
    this.renderTrainingSummary();
    this.renderTrainingModules();
    this.renderTrainingRecommendation();
  }

  private renderTrainingSummary(): void {
    const summary = this.el('training-progress-summary');
    const progress = this.trainingProgress;
    if (!summary || !progress) return;
    const pct = progress.total_cases > 0
      ? Math.round((progress.correct_cases / progress.total_cases) * 100)
      : 0;
    summary.innerHTML = `
      <div class="training-stat">
        <span class="training-stat-value">${progress.attempted_cases}/${progress.total_cases}</span>
        <span class="training-stat-label">cases tried</span>
      </div>
      <div class="training-stat">
        <span class="training-stat-value">${progress.correct_cases}</span>
        <span class="training-stat-label">mastered</span>
      </div>
      <div class="training-stat">
        <span class="training-stat-value">${progress.average_best_score}%</span>
        <span class="training-stat-label">best average</span>
      </div>
      <div class="training-progress-bar" aria-label="${pct}% mastered">
        <span style="width: ${pct}%"></span>
      </div>`;
  }

  private renderTrainingRecommendation(): void {
    const box = this.el('training-recommended');
    const rec = this.trainingProgress?.recommended;
    if (!box) return;
    if (!rec) {
      box.classList.add('hidden');
      box.innerHTML = '';
      return;
    }
    box.classList.remove('hidden');
    box.innerHTML = `
      <div>
        <span class="eyebrow">Recommended next</span>
        <strong>${this.escapeHtml(this.localize(rec.case_title))}</strong>
        <p>${this.escapeHtml(this.localize(rec.module_title))}</p>
      </div>
      <button id="btn-training-recommended" class="btn-secondary">
        <span class="material-symbols-outlined">play_arrow</span>
        <span>Start</span>
      </button>`;
    this.el('btn-training-recommended')?.addEventListener('click', () => {
      this.openTrainingModule(rec.module_id, rec.case_id);
    });
  }

  private renderTrainingModules(): void {
    const container = this.el('training-module-list');
    if (!container) return;
    if (this.trainingModules.length === 0) {
      container.innerHTML = `
        <div class="empty-state">
          <span class="material-symbols-outlined">school</span>
          <p>No training modules available</p>
        </div>`;
      return;
    }

    container.innerHTML = this.trainingModules.map(module => {
      const p = this.trainingProgress?.module_stats.find(item => item.module_id === module.id) || module.progress;
      const attempted = p?.attempted_cases ?? 0;
      const correct = p?.correct_cases ?? 0;
      const total = module.case_count;
      return `
        <button class="training-module-card" data-training-module="${this.escapeHtml(module.id)}">
          <span class="material-symbols-outlined">${this.escapeHtml(module.icon || 'school')}</span>
          <span class="training-module-main">
            <strong>${this.escapeHtml(this.localize(module.title))}</strong>
            <span>${this.escapeHtml(this.localize(module.description))}</span>
          </span>
          <span class="training-module-score">${correct}/${total}</span>
          <span class="training-module-subscore">${attempted} tried</span>
        </button>`;
    }).join('');

    container.querySelectorAll<HTMLElement>('[data-training-module]').forEach(card => {
      card.addEventListener('click', () => {
        const moduleId = card.dataset.trainingModule;
        if (moduleId) this.openTrainingModule(moduleId);
      });
    });
  }

  private async openTrainingModule(moduleId: string, caseId?: string): Promise<void> {
    const panel = this.el('training-case-panel');
    if (panel) {
      panel.classList.remove('hidden');
      panel.innerHTML = `
        <div class="loading-indicator compact">
          <div class="loading-dots"><span></span><span></span><span></span></div>
          <p>Loading cases...</p>
        </div>`;
    }
    try {
      const data = await fetchTrainingModule(moduleId);
      this.activeTrainingModule = data.module;
      this.trainingProgress = data.progress;
      this.selectedTrainingOptionId = '';
      this.lastTrainingResult = null;
      const index = caseId ? data.module.cases.findIndex(item => item.id === caseId) : 0;
      this.activeTrainingCaseIndex = Math.max(0, index);
      this.renderTrainingDashboard();
      this.renderActiveTrainingCase();
      panel?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      if (panel) {
        panel.innerHTML = `
          <div class="training-error">
            <span class="material-symbols-outlined">error</span>
            <span>${this.escapeHtml(err instanceof Error ? err.message : String(err))}</span>
          </div>`;
      }
    }
  }

  private activeTrainingCase(): TrainingCasePublic | null {
    return this.activeTrainingModule?.cases[this.activeTrainingCaseIndex] ?? null;
  }

  private renderActiveTrainingCase(): void {
    const panel = this.el('training-case-panel');
    const module = this.activeTrainingModule;
    const trainingCase = this.activeTrainingCase();
    if (!panel || !module || !trainingCase) return;

    panel.classList.remove('hidden');
    const result = this.lastTrainingResult?.case_id === trainingCase.id ? this.lastTrainingResult : null;
    const assetHtml = trainingCase.asset_id
      ? `<div class="training-asset-wrap">
           <img src="${getTrainingAssetUrl(trainingCase.asset_id)}" alt="${this.escapeHtml(this.localize(trainingCase.title))}" />
         </div>`
      : '';
    const optionsHtml = trainingCase.options.map(option => {
      const selected = option.id === this.selectedTrainingOptionId;
      const correct = result?.correct_option_ids.includes(option.id);
      const wrongSelected = result && selected && !correct;
      const classes = [
        'training-option',
        selected ? 'selected' : '',
        correct ? 'correct' : '',
        wrongSelected ? 'incorrect' : '',
      ].filter(Boolean).join(' ');
      return `
        <button class="${classes}" data-training-option="${this.escapeHtml(option.id)}">
          <span class="material-symbols-outlined">${selected ? 'radio_button_checked' : 'radio_button_unchecked'}</span>
          <span>${this.escapeHtml(this.localize(option.label))}</span>
        </button>`;
    }).join('');

    panel.innerHTML = `
      <div class="training-case-header">
        <button id="btn-training-back-modules" class="btn-text">
          <span class="material-symbols-outlined">arrow_back</span>
          <span>Modules</span>
        </button>
        <span class="training-case-count">${this.activeTrainingCaseIndex + 1} / ${module.cases.length}</span>
      </div>
      <div class="training-case-title">
        <span class="material-symbols-outlined">${this.escapeHtml(module.icon || 'school')}</span>
        <div>
          <span>${this.escapeHtml(this.localize(module.title))}</span>
          <h3>${this.escapeHtml(this.localize(trainingCase.title))}</h3>
        </div>
      </div>
      ${assetHtml}
      <p class="training-prompt">${this.escapeHtml(this.localize(trainingCase.prompt))}</p>
      <div class="training-options">${optionsHtml}</div>
      <button id="btn-training-submit" class="btn-primary btn-large" ${!this.selectedTrainingOptionId ? 'disabled' : ''}>
        <span class="material-symbols-outlined">check</span>
        <span>Check answer</span>
      </button>
      <div id="training-feedback" class="training-feedback ${result ? '' : 'hidden'}">
        ${result ? this.renderTrainingFeedback(result) : ''}
      </div>
      <div class="training-case-nav">
        <button id="btn-training-prev" class="btn-secondary" ${this.activeTrainingCaseIndex === 0 ? 'disabled' : ''}>
          <span class="material-symbols-outlined">chevron_left</span>
          <span>Previous</span>
        </button>
        <button id="btn-training-next" class="btn-secondary" ${this.activeTrainingCaseIndex >= module.cases.length - 1 ? 'disabled' : ''}>
          <span>Next</span>
          <span class="material-symbols-outlined">chevron_right</span>
        </button>
      </div>`;

    panel.querySelectorAll<HTMLElement>('[data-training-option]').forEach(button => {
      button.addEventListener('click', () => {
        this.selectedTrainingOptionId = button.dataset.trainingOption || '';
        this.lastTrainingResult = null;
        this.renderActiveTrainingCase();
      });
    });
    this.el('btn-training-submit')?.addEventListener('click', () => this.submitActiveTrainingAnswer());
    this.el('btn-training-back-modules')?.addEventListener('click', () => {
      this.activeTrainingModule = null;
      panel.classList.add('hidden');
    });
    this.el('btn-training-prev')?.addEventListener('click', () => this.moveTrainingCase(-1));
    this.el('btn-training-next')?.addEventListener('click', () => this.moveTrainingCase(1));
    this.el('btn-training-coach')?.addEventListener('click', () => this.runTrainingCoach());
  }

  private renderTrainingFeedback(result: TrainingResult): string {
    const missed = result.missed_signs.length
      ? `<ul>${result.missed_signs.map(item => `<li>${this.escapeHtml(this.localize(item))}</li>`).join('')}</ul>`
      : '<p>No missed danger signs for this answer key.</p>';
    const annotations = result.annotations.length
      ? `<div class="training-annotations">${result.annotations.map(item => {
          const label = typeof item.label === 'string' ? item.label : 'cue';
          return `<span>${this.escapeHtml(label)}</span>`;
        }).join('')}</div>`
      : '';
    return `
      <div class="training-result-banner ${result.correct ? 'correct' : 'incorrect'}">
        <span class="material-symbols-outlined">${result.correct ? 'check_circle' : 'error'}</span>
        <div>
          <strong>${result.correct ? 'Correct' : 'Review needed'} - ${result.score}%</strong>
          <span>Classification: ${this.escapeHtml(result.classification || 'training')}</span>
        </div>
      </div>
      <div class="training-feedback-block">
        <strong>Correct answer</strong>
        <p>${result.correct_labels.map(label => this.escapeHtml(this.localize(label))).join(', ')}</p>
      </div>
      <div class="training-feedback-block">
        <strong>Why</strong>
        <p>${this.escapeHtml(this.localize(result.rationale))}</p>
      </div>
      <div class="training-feedback-block">
        <strong>Missed signs</strong>
        ${missed}
      </div>
      <div class="training-feedback-block">
        <strong>Safe action</strong>
        <p>${this.escapeHtml(this.localize(result.action))}</p>
      </div>
      <div class="training-memory-cue">
        <span class="material-symbols-outlined">tips_and_updates</span>
        <span>${this.escapeHtml(this.localize(result.memory_cue))}</span>
      </div>
      ${annotations}
      <button id="btn-training-coach" class="btn-secondary">
        <span class="material-symbols-outlined">psychology</span>
        <span>Ask Gemma coach</span>
      </button>
      <div id="training-coach-output" class="training-coach-output hidden"></div>`;
  }

  private async submitActiveTrainingAnswer(): Promise<void> {
    const module = this.activeTrainingModule;
    const trainingCase = this.activeTrainingCase();
    if (!module || !trainingCase || !this.selectedTrainingOptionId) return;

    const submit = this.el('btn-training-submit') as HTMLButtonElement | null;
    if (submit) {
      submit.disabled = true;
      submit.innerHTML = '<span class="material-symbols-outlined spinning">sync</span><span>Checking...</span>';
    }

    try {
      this.lastTrainingResult = await submitTrainingAttempt({
        module_id: module.id,
        case_id: trainingCase.id,
        selected_option_id: this.selectedTrainingOptionId,
        language: getLang(),
      });
      this.trainingProgress = await fetchTrainingProgress();
      this.renderTrainingDashboard();
      this.renderActiveTrainingCase();
    } catch (err) {
      const feedback = this.el('training-feedback');
      if (feedback) {
        feedback.classList.remove('hidden');
        feedback.innerHTML = `
          <div class="training-error">
            <span class="material-symbols-outlined">error</span>
            <span>${this.escapeHtml(err instanceof Error ? err.message : String(err))}</span>
          </div>`;
      }
    }
  }

  private moveTrainingCase(delta: number): void {
    if (!this.activeTrainingModule) return;
    const next = this.activeTrainingCaseIndex + delta;
    if (next < 0 || next >= this.activeTrainingModule.cases.length) return;
    this.activeTrainingCaseIndex = next;
    this.selectedTrainingOptionId = '';
    this.lastTrainingResult = null;
    this.renderActiveTrainingCase();
  }

  private async runTrainingCoach(): Promise<void> {
    const module = this.activeTrainingModule;
    const trainingCase = this.activeTrainingCase();
    if (!module || !trainingCase || !this.selectedTrainingOptionId) return;
    const output = this.el('training-coach-output');
    if (!output) return;
    output.classList.remove('hidden');
    output.textContent = 'Gemma coach is preparing feedback...';

    let visible = '';
    await streamTrainingCoach({
      module_id: module.id,
      case_id: trainingCase.id,
      selected_option_id: this.selectedTrainingOptionId,
      language: getLang(),
    }, (event) => {
      if (event.type === 'content' || event.type === 'thinking') {
        visible += event.text || '';
        output.textContent = visible;
      } else if (event.type === 'error') {
        output.textContent = `${visible}\n\nCoach unavailable: ${event.message || 'llama-server is offline'}`.trim();
      }
    });
  }

  // ═══════════════════════════════════════════════════════
  // Assessment Flow
  // ═══════════════════════════════════════════════════════

  private startNewAssessment(): void {
    this.assessment = createEmptyAssessment();
    this.currentCameraStepIndex = 0;
    this.fullResponseText = '';
    resetReasoningScreen();
    // Clear intake form fields (GAP 13 fix)
    this.resetIntakeForm();
    this.setPhase(Phase.INTAKE);
  }

  /** Reset all intake form fields to blank state */
  private resetIntakeForm(): void {
    const age = this.el('input-age') as HTMLInputElement;
    const sex = this.el('input-sex') as HTMLSelectElement;
    const weight = this.el('input-weight') as HTMLInputElement;
    const observations = this.el('input-observations') as HTMLTextAreaElement;
    const language = this.el('input-language') as HTMLSelectElement;
    const birthSetting = this.el('input-birth-setting') as HTMLSelectElement;
    const placenta = this.el('input-placenta') as HTMLInputElement;

    if (age) age.value = '';
    if (sex) sex.value = '';
    if (weight) weight.value = '';
    if (observations) observations.value = '';
    if (language) language.value = getLang();
    if (birthSetting) birthSetting.value = '';
    if (placenta) placenta.checked = false;
  }

  private goHome(): void {
    this.camera.stop();
    this.setPhase(Phase.HOME);
    this.checkConnection();
  }

  // ── Intake ──

  private startCapture(): void {
    // Save intake data
    const age = (this.el('input-age') as HTMLInputElement)?.value;
    const sex = (this.el('input-sex') as HTMLSelectElement)?.value;
    const weight = (this.el('input-weight') as HTMLInputElement)?.value;
    const observations = (this.el('input-observations') as HTMLTextAreaElement)?.value;
    const language = (this.el('input-language') as HTMLSelectElement)?.value;
    const birthSetting = (this.el('input-birth-setting') as HTMLSelectElement)?.value;
    const placenta = (this.el('input-placenta') as HTMLInputElement)?.checked;

    // ── Soft validation — warn if critical fields are missing ──
    // Age is needed for clinical classification (IMNCI thresholds differ by age).
    // Weight is needed for medication dosing and z-score calculation.
    // We warn but don't block — field conditions may prevent data collection.
    const missing: string[] = [];
    if (!age) missing.push(t('label_age'));
    if (!weight) missing.push(t('label_weight'));
    if (missing.length > 0) {
      const proceed = confirm(
        `⚠️ ${missing.join(', ')} ${missing.length === 1 ? 'is' : 'are'} empty.\n\n` +
        `Without this data, medication dosing and growth assessment tools will not work.\n\n` +
        `Continue anyway?`
      );
      if (!proceed) return;
    }

    this.assessment.patient_age_days = age ? parseInt(age) : null;
    this.assessment.patient_sex = sex || '';
    this.assessment.patient_weight_kg = weight ? parseFloat(weight) : null;
    this.assessment.intake_text = observations || '';
    this.assessment.language = language || 'en';
    this.assessment.birth_setting = birthSetting || '';
    this.assessment.include_placenta = !!placenta;

    // Apply language to UI
    setLanguage(this.assessment.language as Language);

    // Build active camera steps (filter optional steps like placenta)
    this.activeSteps = CAMERA_STEPS.filter(step => {
      if (step.optional && step.key === 'placenta' && !this.assessment.include_placenta) {
        return false;
      }
      return true;
    });

    // Start camera and go to first visual step
    this.currentCameraStepIndex = 0;
    this.setupCameraStep(this.activeSteps[0]);
    this.setPhase(this.activeSteps[0].phase);
    this.camera.start();
  }

  // ── Camera Capture ──

  private setupCameraStep(step: CameraStep): void {
    this.camera.setOverlay(step.overlayType);

    const stepLabel = this.el('camera-step-label');
    if (stepLabel) {
      const icon = stepLabel.querySelector('.material-symbols-outlined');
      const text = stepLabel.querySelector('.label-text');
      if (icon) icon.textContent = step.icon;
      if (text) text.textContent = t(step.labelKey as any);
    }

    const counter = this.el('camera-step-counter');
    if (counter) {
      counter.textContent = `${this.currentCameraStepIndex + 1} / ${this.activeSteps.length}`;
    }

    const instruction = this.el('camera-instruction');
    if (instruction) instruction.textContent = t(step.instructionKey as any);
  }

  private captureAndAdvance(): void {
    const step = this.activeSteps[this.currentCameraStepIndex];

    // Capture the image
    if (this.camera.isActive) {
      this.assessment.images[step.key] = this.camera.captureImage();
    }

    this.advanceFromCamera();
  }

  private skipCapture(): void {
    this.advanceFromCamera();
  }

  private advanceFromCamera(): void {
    this.currentCameraStepIndex++;

    if (this.currentCameraStepIndex < this.activeSteps.length) {
      const nextStep = this.activeSteps[this.currentCameraStepIndex];

      // If the next step is after chest (index 2), insert respiratory step
      // Respiratory goes between chest and umbilicus
      if (nextStep.key === 'umbilicus' && this.activeSteps[this.currentCameraStepIndex - 1]?.key === 'chest') {
        this.camera.stop();
        this.setPhase(Phase.RESPIRATORY);
        return;
      }

      this.setupCameraStep(nextStep);
      this.setPhase(nextStep.phase);
    } else {
      // All captures done — proceed to reasoning
      this.camera.stop();
      this.runAssessment();
    }
  }

  // ── Flashlight Toggle ──

  private async toggleFlash(): Promise<void> {
    const isOn = await this.camera.toggleFlash();
    const btn = this.el('btn-flash-toggle');
    if (btn) {
      const icon = btn.querySelector('.material-symbols-outlined');
      if (icon) icon.textContent = isOn ? 'flash_on' : 'flash_off';
      btn.classList.toggle('flash-on', isOn);
    }
  }

  // ── File Upload Fallback ──

  private triggerFileUpload(): void {
    this.el('file-upload')?.click();
  }

  private handleFileUpload(event: Event): void {
    const file = (event.target as HTMLInputElement)?.files?.[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = () => {
      const step = this.activeSteps[this.currentCameraStepIndex];
      const base64 = (reader.result as string).split(',')[1];
      this.assessment.images[step.key] = base64;
      this.advanceFromCamera();
    };
    reader.readAsDataURL(file);
  }

  // ── Respiratory Assessment ──

  private startRespiratoryCount(): void {
    const tapBtn = this.el('btn-tap-breath') as HTMLButtonElement;
    const startBtn = this.el('btn-start-counting') as HTMLButtonElement;
    const timerDisplay = this.el('timer-seconds');
    const breathCount = this.el('breath-count');
    const timerProgress = document.getElementById('timer-progress');

    if (tapBtn) tapBtn.disabled = false;
    if (startBtn) startBtn.style.display = 'none';

    // SVG circle circumference for animation
    const circumference = 2 * Math.PI * 54; // r=54

    this.respCounter.onTick = (remaining: number) => {
      if (timerDisplay) timerDisplay.textContent = String(remaining);
      // Animate the circular progress
      if (timerProgress) {
        const progress = 1 - (remaining / 15);
        timerProgress.style.strokeDashoffset = String(circumference * (1 - progress));
      }
    };

    this.respCounter.onTapRegistered = (count: number) => {
      if (breathCount) breathCount.textContent = String(count);
      // Quick pulse animation on tap
      if (tapBtn) {
        tapBtn.style.transform = 'scale(0.95)';
        setTimeout(() => { tapBtn.style.transform = ''; }, 100);
      }
    };

    // Capture video frames during respiratory counting if camera is still accessible
    // This gives the model sequential frames to analyze chest movement
    if (this.camera.isActive) {
      this.camera.recordVideoClip(15000, 2).then(frames => {
        this.assessment.video_frames = frames;
      });
    }

    this.respCounter.onComplete = (result) => {
      if (tapBtn) tapBtn.disabled = true;

      // Save result
      this.assessment.respiratory_rate = result.rate;
      this.assessment.respiratory_confidence = result.confidence;
      this.assessment.breaths_counted = result.breaths_counted;

      // Show result
      const resultDiv = this.el('resp-result');
      const rateDisplay = this.el('resp-rate-display');
      if (resultDiv) resultDiv.classList.remove('hidden');
      if (rateDisplay) rateDisplay.innerHTML = `<strong>${result.message}</strong>`;

      // Continue to next camera step after a brief pause
      setTimeout(() => {
        // Resume camera for umbilicus step
        this.camera.start();
        this.setupCameraStep(this.activeSteps[this.currentCameraStepIndex]);
        this.setPhase(this.activeSteps[this.currentCameraStepIndex].phase);
      }, 2000);
    };

    this.respCounter.start();
  }

  private skipRespiratory(): void {
    // Resume camera for the next step
    this.camera.start();
    this.setupCameraStep(this.activeSteps[this.currentCameraStepIndex]);
    this.setPhase(this.activeSteps[this.currentCameraStepIndex].phase);
  }

  // ── Cry Recording ──

  private async recordCryAudio(): Promise<void> {
    const btn = this.el('btn-record-cry') as HTMLButtonElement;
    const status = this.el('cry-recording-status');
    const statusText = this.el('cry-status-text');

    if (btn) btn.disabled = true;
    status?.classList.remove('hidden');
    if (statusText) statusText.textContent = t('voice_listening');

    const clip = await recordAudioClip(10000);
    if (clip) {
      this.assessment.audio_clip = clip;
      if (statusText) statusText.textContent = 'Cry recorded';
    } else {
      if (statusText) statusText.textContent = 'Recording failed';
    }

    if (btn) btn.disabled = false;
    setTimeout(() => status?.classList.add('hidden'), 2000);
  }

  // ── Assessment Execution ──

  private async runAssessment(): Promise<void> {
    this.setPhase(Phase.REASONING);
    resetReasoningScreen();

    // Show data summary chips before sending
    renderDataSummary(this.assessment);

    let state = createStreamState();

    await streamAssessment(this.assessment, (event) => {
      state = processStreamEvent(event, state);

      if (event.type === 'done') {
        this.fullResponseText = state.visibleText;
        this.showResults(state);
      }
    });
  }

  private showResults(state: ReturnType<typeof createStreamState>): void {
    // Determine classification from the model's response
    const { severity, classification } = classifyFromText(state.visibleText);
    renderClassification(severity, classification);

    // Parse the 21-check checklist from model output
    const checks = parseChecklist(state.visibleText);
    const checklistContainer = this.el('result-checklist');
    if (checklistContainer) {
      checklistContainer.innerHTML = renderChecklistHTML(checks);
    }

    this.renderClassificationDetail(severity, checks);
    this.renderActionItems(severity, state.visibleText);
    this.removePsbiRegimenCard();

    // Set the full text in the details section
    const fullText = this.el('full-assessment-text');
    if (fullText) fullText.textContent = state.visibleText;

    // Copy tool results to the results screen
    const resultTools = this.el('result-tools');
    const toolResults = this.el('tool-results');
    if (resultTools && toolResults) {
      resultTools.innerHTML = toolResults.innerHTML;
    }

    // Show "Referral Not Possible" button only for urgent classifications
    const referralSection = this.el('referral-not-possible');
    if (referralSection) {
      referralSection.classList.toggle('hidden', severity !== 'urgent');
    }

    this.setPhase(Phase.RESULTS);
  }

  // Results rendering helpers

  private renderClassificationDetail(
    severity: ResultSeverity,
    checks: ReturnType<typeof parseChecklist>,
  ): void {
    const detail = this.el('classification-detail');
    if (!detail) return;

    const detectedCount = checks.filter(check => check.status === 'DETECTED').length;
    const testedCount = checks.filter(check => check.status !== 'NOT_TESTED').length;
    const dangerSigns = detectedCount === 1 ? 'danger sign' : 'danger signs';

    if (severity === 'urgent') {
      detail.textContent = detectedCount > 0
        ? `${detectedCount} WHO IMNCI ${dangerSigns}. Refer urgently after first-dose treatment if locally authorized.`
        : 'Urgent referral pathway. Refer now and provide pre-referral care per local protocol.';
    } else if (severity === 'treatment') {
      const findings = detectedCount === 1 ? '1 finding' : `${detectedCount} findings`;
      detail.textContent = detectedCount > 0
        ? `${findings} need local treatment and close follow-up.`
        : 'Treatment pathway. Review the checklist and follow local protocol.';
    } else if (severity === 'home') {
      detail.textContent = testedCount > 0
        ? 'No danger signs detected in the tested checks. Give home care advice and routine follow-up.'
        : 'No urgent classification detected. Complete missing checks if clinical concern remains.';
    } else {
      detail.textContent = 'Review the checklist, tool cards, and full assessment before acting.';
    }
  }

  private renderActionItems(severity: ResultSeverity, text: string): void {
    const container = this.el('action-items');
    if (!container) return;

    const parsedActions = this.extractActionLines(text);
    const actions = parsedActions.length > 0
      ? parsedActions.map(action => ({
          icon: this.iconForAction(action),
          tone: this.toneForAction(action, severity),
          text: action,
        }))
      : this.defaultActionItems(severity);

    container.innerHTML = actions.map(action => `
      <div class="action-item severity-${action.tone}">
        <span class="material-symbols-outlined">${this.escapeHtml(action.icon)}</span>
        <span>${this.escapeHtml(action.text)}</span>
      </div>
    `).join('');
  }

  private extractActionLines(text: string): string[] {
    const match = text.match(/ACTIONS\s*\n([\s\S]*?)(?:\n\s*STRUCTURED_SUMMARY_JSON|\n\s*\{|\s*$)/i);
    if (!match) return [];

    const lines: string[] = [];
    for (const rawLine of match[1].split(/\r?\n/)) {
      const cleaned = rawLine
        .replace(/^\s*(?:\d+[\).]|[-*])\s*/, '')
        .trim();
      if (!cleaned) continue;
      if (/^(classification|structured_summary_json)$/i.test(cleaned)) continue;
      lines.push(cleaned);
      if (lines.length >= 6) break;
    }
    return lines;
  }

  private defaultActionItems(severity: ResultSeverity): Array<{ icon: string; tone: ResultSeverity; text: string }> {
    if (severity === 'urgent') {
      return [
        { icon: 'vaccines', tone: 'urgent', text: 'Give first-dose antibiotics now if authorized; use the Medication Dosing tool card for exact doses.' },
        { icon: 'local_hospital', tone: 'urgent', text: 'Refer URGENTLY to the nearest hospital or newborn care unit.' },
        { icon: 'thermostat', tone: 'treatment', text: 'Keep baby warm with wrapping and skin-to-skin contact during transport.' },
        { icon: 'restaurant', tone: 'treatment', text: 'Support breastfeeding or expressed milk if the baby can safely feed.' },
        { icon: 'description', tone: 'home', text: 'Send the referral letter and captured findings with the family.' },
      ];
    }

    if (severity === 'treatment') {
      return [
        { icon: 'medical_services', tone: 'treatment', text: 'Treat the local condition using the tool cards and local protocol.' },
        { icon: 'event', tone: 'treatment', text: 'Schedule the follow-up visit shown in the Follow-up Scheduling card.' },
        { icon: 'warning', tone: 'urgent', text: 'Refer immediately if feeding stops, fever/cold, convulsions, fast breathing, or lethargy appear.' },
      ];
    }

    if (severity === 'home') {
      return [
        { icon: 'home_health', tone: 'home', text: 'Continue home care: warmth, hygiene, and exclusive breastfeeding support.' },
        { icon: 'event', tone: 'home', text: 'Attend the routine postnatal follow-up visit.' },
        { icon: 'warning', tone: 'urgent', text: 'Return immediately if any neonatal danger sign develops.' },
      ];
    }

    return [
      { icon: 'description', tone: 'unknown', text: 'Review the full assessment text and tool cards with a supervisor.' },
      { icon: 'checklist', tone: 'unknown', text: 'Repeat or complete missing checks before treatment decisions.' },
    ];
  }

  private iconForAction(action: string): string {
    const lower = action.toLowerCase();
    if (lower.includes('amoxicillin') || lower.includes('gentamicin') || lower.includes('antibiotic') || lower.includes('dose')) return 'vaccines';
    if (lower.includes('refer') || lower.includes('hospital') || lower.includes('facility')) return 'local_hospital';
    if (lower.includes('warm') || lower.includes('skin-to-skin') || lower.includes('temperature')) return 'thermostat';
    if (lower.includes('feed') || lower.includes('breast') || lower.includes('milk') || lower.includes('hypogly')) return 'restaurant';
    if (lower.includes('letter') || lower.includes('document') || lower.includes('record')) return 'description';
    if (lower.includes('follow') || lower.includes('visit')) return 'event';
    if (lower.includes('monitor') || lower.includes('reassess') || lower.includes('watch')) return 'monitoring';
    if (lower.includes('danger') || lower.includes('urgent') || lower.includes('immediate')) return 'warning';
    return 'check_circle';
  }

  private toneForAction(action: string, severity: ResultSeverity): ResultSeverity {
    const lower = action.toLowerCase();
    if (
      lower.includes('urgent') ||
      lower.includes('refer') ||
      lower.includes('hospital') ||
      lower.includes('immediate') ||
      lower.includes('antibiotic') ||
      lower.includes('amoxicillin') ||
      lower.includes('gentamicin')
    ) {
      return 'urgent';
    }
    if (
      lower.includes('treat') ||
      lower.includes('warm') ||
      lower.includes('feed') ||
      lower.includes('follow') ||
      lower.includes('monitor') ||
      lower.includes('reassess')
    ) {
      return 'treatment';
    }
    if (severity === 'home') return 'home';
    return severity === 'unknown' ? 'unknown' : 'home';
  }

  private removePsbiRegimenCard(): void {
    document.getElementById('psbi-regimen-card')?.remove();
  }

  private async renderPsbiRegimenCard(): Promise<void> {
    const referralSection = this.el('referral-not-possible');
    const parent = referralSection?.parentElement;
    if (!referralSection || !parent) return;

    this.removePsbiRegimenCard();
    const doses = await this.getPsbiDoseDisplay();

    const card = document.createElement('div');
    card.id = 'psbi-regimen-card';
    card.className = 'tool-card psbi-regimen-card';
    card.innerHTML = `
      <div class="tool-card-header">
        <span class="material-symbols-outlined">medical_information</span>
        <span>WHO PSBI Outpatient Regimen</span>
        <span class="psbi-status">Active</span>
      </div>
      <div class="tool-card-body">
        <table>
          <tr><td>Day 1 - at home</td><td>${this.escapeHtml(doses.amoxicillin)} every 12 h + ${this.escapeHtml(doses.gentamicin)} once daily</td></tr>
          <tr><td>Days 2-7</td><td>${this.escapeHtml(doses.amoxicillin)} every 12 h</td></tr>
          <tr><td>Daily home review</td><td>CHW visit + danger-sign re-screen</td></tr>
          <tr><td>Escalate if</td><td>worsens, stops feeding, fever >=38 C, convulsions, or breathing difficulty</td></tr>
        </table>
        <p class="psbi-warning">Use only when referral is genuinely impossible. WHO 2015 PSBI guideline. Verify every dose before administration.</p>
      </div>`;

    parent.insertBefore(card, referralSection.nextSibling);
    card.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }

  private async getPsbiDoseDisplay(): Promise<{ amoxicillin: string; gentamicin: string }> {
    const weight = this.assessment.patient_weight_kg;
    if (weight == null || weight <= 0) {
      return {
        amoxicillin: 'Amoxicillin dose unavailable - enter weight',
        gentamicin: 'Gentamicin dose unavailable - enter weight',
      };
    }

    try {
      const [amoxicillin, gentamicin] = await Promise.all([
        executeClinicalTool('calculate_medication_dose', {
          medication: 'amoxicillin_oral',
          weight_kg: weight,
        }),
        executeClinicalTool('calculate_medication_dose', {
          medication: 'gentamicin_im',
          weight_kg: weight,
        }),
      ]);

      return {
        amoxicillin: this.formatDoseForPsbi(amoxicillin, 'Amoxicillin', 'PO'),
        gentamicin: this.formatDoseForPsbi(gentamicin, 'Gentamicin', 'IM'),
      };
    } catch {
      return {
        amoxicillin: 'Amoxicillin dose unavailable - use Medication Dosing card',
        gentamicin: 'Gentamicin dose unavailable - use Medication Dosing card',
      };
    }
  }

  private formatDoseForPsbi(result: Record<string, unknown>, fallbackName: string, route: string): string {
    if (typeof result.error === 'string') return `${fallbackName} dose unavailable`;
    const medication = typeof result.medication === 'string' ? result.medication : fallbackName;
    const dose = typeof result.dose_mg === 'number' ? `${result.dose_mg} mg` : 'dose unavailable';
    return `${medication}: ${dose} ${route}`;
  }

  // Referral Not Possible -> PSBI Protocol

  private async handleReferralNotPossible(): Promise<void> {
    // Send a follow-up message to the model requesting PSBI simplified protocol
    const psbiRequest = {
      ...this.assessment,
      intake_text: this.assessment.intake_text +
        '\n\n[SYSTEM: The CHW has indicated that hospital referral is NOT possible. ' +
        'The nearest health facility is unreachable. Please provide the WHO PSBI ' +
        '(Possible Serious Bacterial Infection) simplified outpatient management ' +
        'protocol. Include: specific medication dosing using the provided tools, ' +
        'daily follow-up schedule, danger signs for the family to watch for, ' +
        'and when to attempt referral again.]',
      images: {}, // Don't re-send images
    };

    // Reset and re-run reasoning for PSBI
    this.setPhase(Phase.REASONING);
    resetReasoningScreen();

    const referralButton = this.el('btn-referral-not-possible') as HTMLButtonElement;
    if (referralButton) {
      referralButton.disabled = true;
      referralButton.innerHTML = `
        <span class="material-symbols-outlined spinning">progress_activity</span>
        <span>Preparing PSBI regimen</span>`;
    }

    let state = createStreamState();

    await streamAssessment(psbiRequest, (event) => {
      state = processStreamEvent(event, state);
    });

    this.fullResponseText = state.visibleText;

    // Re-show results with PSBI content while preserving the original audit grid.
    const fullText = this.el('full-assessment-text');
    if (fullText) fullText.textContent = state.visibleText;

    const resultTools = this.el('result-tools');
    const toolResults = this.el('tool-results');
    if (resultTools && toolResults) {
      resultTools.innerHTML = toolResults.innerHTML;
    }

    // Hide the referral button since we're now showing PSBI.
    const referralSection = this.el('referral-not-possible');
    if (referralSection) referralSection.classList.add('hidden');
    this.setPhase(Phase.RESULTS);
    await this.renderPsbiRegimenCard();

    if (referralButton) {
      referralButton.disabled = false;
      referralButton.innerHTML = `
        <span class="material-symbols-outlined">block</span>
        <span>${t('btn_referral_not_possible')}</span>`;
    }
  }

  // ── Settings ──

  private openSettings(): void {
    const overlay = this.el('settings-overlay');
    if (overlay) {
      overlay.classList.remove('hidden');
      // Update runtime status
      checkRuntimeHealth().then((result) => {
        const badge = this.el('settings-runtime-status');
        if (badge) {
          badge.textContent = result.status === 'ok' ? 'Running' : 'Offline';
          badge.style.background = result.status === 'ok' ? 'var(--color-success-surface)' : 'var(--color-danger-surface)';
          badge.style.color = result.status === 'ok' ? 'var(--color-success)' : 'var(--color-danger)';
        }
      });
    }
  }

  private closeSettings(): void {
    this.el('settings-overlay')?.classList.add('hidden');
  }

  // ── Encounter Saving & Report ──

  private async saveCurrentEncounter(): Promise<void> {
    const { severity, classification } = classifyFromText(this.fullResponseText);

    const btn = this.el('btn-save-encounter') as HTMLButtonElement;
    if (btn) {
      btn.innerHTML = `<span class="material-symbols-outlined spinning">sync</span> Saving...`;
      btn.disabled = true;
    }

    const now = new Date();
    const encId = `VGL-${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}-${String(now.getHours()).padStart(2,'0')}${String(now.getMinutes()).padStart(2,'0')}${String(now.getSeconds()).padStart(2,'0')}-${Math.random().toString(36).substring(2, 6)}`;

    const record = {
      encounter_id: encId,
      timestamp: now.toISOString(),
      language: this.assessment.language,
      patient_age_days: this.assessment.patient_age_days,
      patient_sex: this.assessment.patient_sex,
      patient_weight_kg: this.assessment.patient_weight_kg,
      birth_setting: this.assessment.birth_setting,
      intake_text: this.assessment.intake_text,
      respiratory_rate: this.assessment.respiratory_rate,
      captured_images: Object.keys(this.assessment.images),
      reasoning_text: this.fullResponseText,
      classification: classification,
      severity: severity === 'urgent' ? 'urgent_referral' : severity === 'treatment' ? 'treatment' : 'home_care',
      actions: [],
      tool_outputs: [],
    };

    try {
      // 1. Save the encounter record
      const savedId = await saveEncounter(record);

      // 2. Save images if any
      const imageKeys = Object.keys(this.assessment.images);
      if (imageKeys.length > 0) {
        const images: Record<string, string> = {};
        for (const key of imageKeys) {
          images[key] = this.assessment.images[key];
        }
        try {
          await fetch(`http://127.0.0.1:8000/api/encounters/${savedId}/images`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(images),
          });
        } catch (imgErr) {
          console.warn('Failed to save images:', imgErr);
        }
      }

      // 3. Update button
      if (btn) {
        btn.innerHTML = `<span class="material-symbols-outlined">check</span> ${t('btn_saved')}`;
      }

      // 4. Show the professional report overlay
      this.showEncounterReport(encId, record, severity, classification);

    } catch (err) {
      console.error('Failed to save encounter:', err);
      if (btn) {
        btn.innerHTML = `<span class="material-symbols-outlined">error</span> Error`;
        btn.disabled = false;
      }
    }
  }

  /**
   * Show a professional encounter report as a modal overlay.
   * Includes patient metadata, classification, captured images, and full assessment.
   */
  private showEncounterReport(
    encId: string,
    record: Record<string, unknown>,
    severity: string,
    classification: string,
  ): void {
    // Remove any existing report overlay
    document.getElementById('report-overlay')?.remove();

    const overlay = document.createElement('div');
    overlay.id = 'report-overlay';
    overlay.className = 'report-overlay';

    const timestamp = new Date(record.timestamp as string).toLocaleString();
    const ageDays = record.patient_age_days as number | null;
    const sex = record.patient_sex as string || '—';
    const weight = record.patient_weight_kg as number | null;
    const birthSetting = record.birth_setting as string || '—';
    const respRate = record.respiratory_rate as number | null;
    const severityClass = severity === 'urgent' ? 'urgent' :
                          severity === 'treatment' ? 'treatment' : 'home';
    const severityIcon = severity === 'urgent' ? 'emergency' :
                         severity === 'treatment' ? 'medical_services' : 'check_circle';

    // Build image thumbnails from captured images
    const imageKeys = Object.keys(this.assessment.images);
    let imagesHtml = '';
    if (imageKeys.length > 0) {
      const thumbs = imageKeys.map(key => {
        const src = `data:image/jpeg;base64,${this.assessment.images[key]}`;
        return `<div class="report-image-item">
          <img src="${src}" alt="${key}" loading="lazy">
          <div class="img-label">${key}</div>
        </div>`;
      }).join('');
      imagesHtml = `
        <div class="report-section">
          <h3>Captured Images</h3>
          <div class="report-images">${thumbs}</div>
        </div>`;
    }

    // Clean assessment text for the report (strip markdown)
    const cleanAssessment = stripMarkdown(this.fullResponseText);

    // Parse checklist for the report
    const checks = parseChecklist(this.fullResponseText);
    const checklistHtml = renderChecklistHTML(checks);

    overlay.innerHTML = `
      <div class="report-panel">
        <div class="report-header">
          <h2>
            <span class="material-symbols-outlined">clinical_notes</span>
            LUMEN Encounter Report
          </h2>
          <span style="font-size: 0.75rem; opacity: 0.8;">${encId}</span>
        </div>
        <div class="report-body">
          <div class="report-meta">
            <div class="report-meta-item">
              <div class="label">Date & Time</div>
              <div class="value">${timestamp}</div>
            </div>
            <div class="report-meta-item">
              <div class="label">Age</div>
              <div class="value">${ageDays != null ? ageDays + ' days' : '\u2014'}</div>
            </div>
            <div class="report-meta-item">
              <div class="label">Sex</div>
              <div class="value">${sex}</div>
            </div>
            <div class="report-meta-item">
              <div class="label">Weight</div>
              <div class="value">${weight != null ? weight + ' kg' : '\u2014'}</div>
            </div>
            <div class="report-meta-item">
              <div class="label">Birth Setting</div>
              <div class="value">${birthSetting}</div>
            </div>
            <div class="report-meta-item">
              <div class="label">Resp. Rate</div>
              <div class="value">${respRate != null ? respRate + '/min' : '\u2014'}</div>
            </div>
          </div>

          <div class="report-classification ${severityClass}">
            <span class="material-symbols-outlined">${severityIcon}</span>
            ${classification}
          </div>

          <div class="report-section">
            <h3>Danger Sign Checklist (21 checks)</h3>
            ${checklistHtml}
          </div>

          ${imagesHtml}

          <div class="report-section">
            <h3>Chief Complaint</h3>
            <p>${record.intake_text || '\u2014'}</p>
          </div>

          <div class="report-section">
            <h3>Clinical Assessment</h3>
            <div class="report-text">${cleanAssessment}</div>
          </div>

          <div class="report-section">
            <p style="font-size: 0.7rem; color: var(--color-on-surface-subtle); font-style: italic;">
              This report was generated by LUMEN, an AI-assisted neonatal danger sign detection tool
              following WHO IMNCI protocols. All assessments are decision-support only and must be
              verified by a qualified health professional.
            </p>
          </div>
        </div>
        <div class="report-footer">
          <button class="btn-secondary" id="btn-close-report">
            <span class="material-symbols-outlined">close</span>
            Close
          </button>
          <button class="btn-primary" id="btn-print-report">
            <span class="material-symbols-outlined">print</span>
            Print Report
          </button>
        </div>
      </div>`;

    document.body.appendChild(overlay);

    // Bind close button
    document.getElementById('btn-close-report')?.addEventListener('click', () => {
      overlay.remove();
    });

    // Bind print button
    document.getElementById('btn-print-report')?.addEventListener('click', () => {
      window.print();
    });

    // Click outside to close
    overlay.addEventListener('click', (e) => {
      if ((e.target as HTMLElement).id === 'report-overlay') {
        overlay.remove();
      }
    });
  }

  // ── History ──

  private async showHistory(): Promise<void> {
    this.setPhase(Phase.HISTORY);
    const encounters = await fetchEncounters();
    renderEncounterList(encounters);
  }

  // ── Voice Input ──

  private toggleVoiceInput(): void {
    if (this.audioRecorder.state === 'recording') {
      this.audioRecorder.stopRecording();
    } else if (this.audioRecorder.state === 'idle') {
      this.audioRecorder.startRecording();
    }
  }

  private cancelVoiceInput(): void {
    this.audioRecorder.cancel();
  }

  // ── Text-to-Speech ──

  private async toggleReadAloud(): Promise<void> {
    const btn = this.el('btn-read-aloud');
    const icon = btn?.querySelector('.material-symbols-outlined');

    if (this._isSpeaking) {
      stopSpeaking();
      this._isSpeaking = false;
      if (icon) icon.textContent = 'volume_up';
      return;
    }

    if (!this.fullResponseText) return;

    this._isSpeaking = true;
    if (icon) icon.textContent = 'stop';

    // Strip markdown formatting so TTS reads clean text
    const cleanText = stripMarkdown(this.fullResponseText);
    // Use the assessment language for voice (the model responds in that language)
    const success = await speak(cleanText, this.assessment.language);
    // Reset button after speech ends (or fails)
    this._isSpeaking = false;
    if (icon) icon.textContent = 'volume_up';

    if (!success) {
      console.log('[TTS] No TTS engine available');
    }
  }

  // ── Thinking Toggle ──

  private toggleThinking(): void {
    const content = this.el('thinking-content');
    const btn = this.el('btn-toggle-thinking');
    if (content && btn) {
      const isHidden = content.style.display === 'none';
      content.style.display = isHidden ? '' : 'none';
      const icon = btn.querySelector('.material-symbols-outlined');
      if (icon) icon.textContent = isHidden ? 'expand_less' : 'expand_more';
    }
  }

  // ═══════════════════════════════════════════════════════
  // Utility
  // ═══════════════════════════════════════════════════════

  private el(id: string): HTMLElement | null {
    return document.getElementById(id);
  }
}
