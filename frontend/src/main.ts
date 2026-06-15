/**
 * LUMEN — Lifesaving Universal Monitoring for Every Newborn
 * ==================================================
 * Entry point for the LUMEN frontend application.
 *
 * LUMEN is an AI-powered neonatal danger sign assessment tool designed
 * for community health workers in low-resource settings. It uses
 * Qwen Cloud (DashScope) with an on-device Qwen3-VL-4B fallback via llama.cpp:
 *
 *   🔍 Vision — Camera-guided capture for jaundice, umbilical infection,
 *               respiratory distress, and other visual danger signs
 *
 *   🧠 Reasoning — WHO IMNCI protocol followed step-by-step with
 *                  transparent thinking displayed in real-time
 *
 *   💊 Actions — Automated medication dosing, WHO z-scores, and
 *                referral letter generation via function calling
 *
 *   🌍 Multilingual — 140+ languages for text, with Whisper.cpp (99 languages)
 *                     for speech input and Piper TTS for speech output
 *
 *   📴 Offline — Zero internet required. Everything runs locally.
 *
 * Architecture:
 *   Frontend (Vite, port 3000) → Backend (FastAPI, port 8000) → llama-server (port 8080)
 *
 * Built for the Global AI Hackathon with Qwen Cloud.
 * Author: Marc Donovici
 */

import { LUMENApp } from './app';
import { setLanguage } from './i18n';
import { mountEdgeBadge } from './edge';

// ═══════════════════════════════════════════════════════
// Initialize the application when the DOM is ready
// ═══════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
  console.log(
    '%c LUMEN %c Lifesaving Universal Monitoring for Every Newborn ',
    'background: #1a73e8; color: white; font-weight: bold; padding: 4px 8px; border-radius: 4px 0 0 4px;',
    'background: #e8f0fe; color: #1a73e8; font-weight: bold; padding: 4px 8px; border-radius: 0 4px 4px 0;',
  );
  console.log('Powered by Qwen Cloud · on-device Qwen3-VL fallback · WHO IMNCI protocols');
  console.log('12 languages · 7 camera steps · WHO IMNCI · PSBI protocol');
  console.log('───────────────────────────────────────────────');

  // Initialize i18n with default language (English)
  setLanguage('en');

  // Create the application instance — this kicks off
  // event binding and the initial connection check
  new LUMENApp();

  // Mount the edge⇄cloud status badge (active provider, failover, OSS sync,
  // privacy toggle, patient-memory id). Self-contained; does not touch app.ts.
  mountEdgeBadge();
});
