/**
 * LUMEN Text-to-Speech Module
 * ==============================
 * Handles speech output via the Piper TTS server running locally
 * on port 5000. Piper is a fast, lightweight, offline TTS engine
 * supporting ~40 languages with natural-sounding voices.
 *
 * Architecture:
 *   1. Text is sent to the LUMEN backend /api/tts/speak endpoint
 *   2. Backend proxies to Piper HTTP server
 *   3. WAV audio is returned and played in the browser
 *
 * Language → Voice mapping:
 *   en → en_US-lessac-medium
 *   fr → fr_FR-siwis-medium
 *   sw → sw-default-medium (Swahili)
 *   hi → hi_IN-default-medium
 *   ar → ar_JO-kareem-medium
 *   es → es_ES-mls_10246-low
 *   pt → pt_BR-faber-medium
 *   ha → (not available in Piper — fallback to browser TTS or text-only)
 *
 * Fallback chain:
 *   1. Piper TTS server (offline, best quality)
 *   2. Browser SpeechSynthesis API (online, limited languages)
 *   3. Text-only (always works)
 */

const BACKEND_URL = 'http://127.0.0.1:8000';

/**
 * Strip markdown formatting from text for TTS readability.
 * Removes bold/italic markers, headers, list bullets, links, etc.
 */
export function stripMarkdown(text: string): string {
  return text
    // Remove headers (### Header → Header)
    .replace(/^#{1,6}\s+/gm, '')
    // Remove bold/italic (***text***, **text**, *text* → text)
    .replace(/\*{1,3}(.*?)\*{1,3}/g, '$1')
    // Remove __ bold/italic
    .replace(/_{1,3}(.*?)_{1,3}/g, '$1')
    // Remove inline code (`code` → code)
    .replace(/`([^`]+)`/g, '$1')
    // Remove markdown links [text](url) → text
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    // Remove list bullets (- item, * item, + item → item)
    .replace(/^[\s]*[-*+]\s+/gm, '')
    // Remove numbered lists (1. item → item)
    .replace(/^\s*\d+\.\s+/gm, '')
    // Remove horizontal rules (--- or ___)
    .replace(/^[-_]{3,}\s*$/gm, '')
    // Remove emoji circles used for classification
    .replace(/🔴|🟡|🟢/g, '')
    // Remove LaTeX-like math ($...$)
    .replace(/\$[^$]+\$/g, '')
    // Collapse multiple blank lines into one
    .replace(/\n{3,}/g, '\n\n')
    // Trim
    .trim();
}

/** Map of language codes to Piper voice names */
const PIPER_VOICES: Record<string, string> = {
  en: 'en_US-lessac-medium',
  fr: 'fr_FR-siwis-medium',
  sw: 'sw-default-medium',
  hi: 'hi_IN-default-medium',
  ar: 'ar_JO-kareem-medium',
  es: 'es_ES-mls_10246-low',
  pt: 'pt_BR-faber-medium',
  de: 'de_DE-thorsten-medium',
  am: 'am-default-medium',       // Amharic (check Piper availability)
  bn: 'bn_BD-default-medium',    // Bengali
  yo: 'yo-default-medium',       // Yoruba (may not be available)
  ha: '',                         // Hausa — no Piper voice, use fallback
};

/** Current audio playback element */
let currentAudio: HTMLAudioElement | null = null;
let _piperAvailable: boolean | null = null;

/**
 * Speak text aloud using the best available TTS method.
 *
 * @param text - The text to speak
 * @param language - ISO language code (e.g., 'en', 'fr', 'sw')
 * @returns true if speech started, false if text-only fallback
 */
export async function speak(text: string, language = 'en'): Promise<boolean> {
  // Stop any currently playing audio
  stopSpeaking();

  // Try Piper TTS first (offline, best quality)
  const piperVoice = PIPER_VOICES[language];
  if (piperVoice && await isPiperAvailable()) {
    const success = await speakViaPiper(text, piperVoice);
    if (success) return true;
  }

  // Fallback to browser SpeechSynthesis (may require internet on some browsers)
  if ('speechSynthesis' in window) {
    return speakViaBrowser(text, language);
  }

  // Final fallback: text-only (no audio)
  console.log('[TTS] No TTS available, text-only mode');
  return false;
}

/**
 * Stop any currently playing speech audio.
 */
export function stopSpeaking(): void {
  if (currentAudio) {
    currentAudio.pause();
    currentAudio.src = '';
    currentAudio = null;
  }
  if ('speechSynthesis' in window) {
    window.speechSynthesis.cancel();
  }
}

/**
 * Check if the Piper TTS server is available.
 * Result is cached for the session.
 */
export async function isPiperAvailable(): Promise<boolean> {
  if (_piperAvailable !== null) return _piperAvailable;

  try {
    const res = await fetch(`${BACKEND_URL}/api/tts/health`, {
      signal: AbortSignal.timeout(3000),
    });
    const data = await res.json();
    _piperAvailable = data.status === 'ok';
  } catch {
    _piperAvailable = false;
  }
  return _piperAvailable;
}

/**
 * Get the list of languages that have TTS support.
 */
export function getTTSLanguages(): string[] {
  return Object.entries(PIPER_VOICES)
    .filter(([, voice]) => voice !== '')
    .map(([lang]) => lang);
}

// ── Piper TTS (primary, offline) ──

async function speakViaPiper(text: string, voice: string): Promise<boolean> {
  try {
    const response = await fetch(`${BACKEND_URL}/api/tts/speak`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, voice }),
      signal: AbortSignal.timeout(15000),
    });

    if (!response.ok) return false;

    const audioBlob = await response.blob();
    const audioUrl = URL.createObjectURL(audioBlob);

    return new Promise((resolve) => {
      currentAudio = new Audio(audioUrl);
      currentAudio.onended = () => {
        URL.revokeObjectURL(audioUrl);
        currentAudio = null;
        resolve(true);
      };
      currentAudio.onerror = () => {
        URL.revokeObjectURL(audioUrl);
        currentAudio = null;
        resolve(false);
      };
      currentAudio.play().catch(() => resolve(false));
    });
  } catch {
    return false;
  }
}

// ── Browser SpeechSynthesis (fallback) ──

function speakViaBrowser(text: string, language: string): boolean {
  try {
    const utterance = new SpeechSynthesisUtterance(text);

    // Map our language codes to BCP47 tags
    const langMap: Record<string, string> = {
      en: 'en-US', fr: 'fr-FR', sw: 'sw-KE', hi: 'hi-IN',
      ar: 'ar-SA', es: 'es-ES', pt: 'pt-BR', de: 'de-DE',
      am: 'am-ET', bn: 'bn-BD', yo: 'yo-NG', ha: 'ha-NG',
    };
    utterance.lang = langMap[language] || language;
    utterance.rate = 0.9; // Slightly slower for medical content
    utterance.pitch = 1.0;

    // Try to find a matching voice
    const voices = window.speechSynthesis.getVoices();
    const matchingVoice = voices.find(v => v.lang.startsWith(utterance.lang.split('-')[0]));
    if (matchingVoice) {
      utterance.voice = matchingVoice;
    }

    window.speechSynthesis.speak(utterance);
    return true;
  } catch {
    return false;
  }
}
