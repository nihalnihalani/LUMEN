/**
 * LUMEN Audio Module
 * ====================
 * Handles microphone recording and speech-to-text transcription via
 * the Whisper.cpp server running locally on port 8178.
 *
 * Architecture:
 *   1. Browser getUserMedia captures audio from the microphone
 *   2. MediaRecorder encodes it as a WAV/webm blob
 *   3. The blob is sent to the LUMEN backend, which proxies to Whisper.cpp
 *   4. Transcribed text is returned for use in the assessment
 *
 * Fallback: If Whisper.cpp is unavailable, the module gracefully degrades
 * to manual text input (the textarea on the intake screen).
 *
 * Qwen also supports native ASR (cloud qwen3-omni-flash) — when llama.cpp adds audio input
 * support, speech can go directly to the model. This module provides the
 * reliable Whisper-based path for the competition demo.
 */

const BACKEND_URL = 'http://127.0.0.1:8000';

/** Recording state */
export type RecordingState = 'idle' | 'recording' | 'processing';

/**
 * Audio recorder and STT transcriber.
 * Manages microphone access, recording, and Whisper.cpp transcription.
 */
export class AudioRecorder {
  private mediaRecorder: MediaRecorder | null = null;
  private audioChunks: Blob[] = [];
  private stream: MediaStream | null = null;
  private _state: RecordingState = 'idle';

  /** Callbacks for UI updates */
  onStateChange?: (state: RecordingState) => void;
  onTranscription?: (text: string) => void;
  onError?: (message: string) => void;
  /** Called periodically with audio level (0-1) for visualisation */
  onAudioLevel?: (level: number) => void;

  private analyser: AnalyserNode | null = null;
  private audioContext: AudioContext | null = null;
  private levelInterval: number | null = null;

  get state(): RecordingState { return this._state; }

  /**
   * Start recording audio from the microphone.
   * Requests microphone permission on first call.
   */
  async startRecording(): Promise<boolean> {
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          sampleRate: 16000, // Whisper prefers 16kHz
        },
      });

      this.audioChunks = [];

      // Set up audio level monitoring for UI visualisation
      this.audioContext = new AudioContext();
      const source = this.audioContext.createMediaStreamSource(this.stream);
      this.analyser = this.audioContext.createAnalyser();
      this.analyser.fftSize = 256;
      source.connect(this.analyser);
      this.startLevelMonitoring();

      // Use a supported MIME type
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : 'audio/webm';

      this.mediaRecorder = new MediaRecorder(this.stream, { mimeType });

      this.mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          this.audioChunks.push(event.data);
        }
      };

      this.mediaRecorder.onstop = () => {
        this.processRecording();
      };

      this.mediaRecorder.start(250); // Collect data every 250ms
      this.setState('recording');
      return true;
    } catch (err) {
      console.warn('Microphone unavailable:', err);
      this.onError?.('Microphone access denied or unavailable. Use text input instead.');
      return false;
    }
  }

  /**
   * Stop recording and begin transcription.
   */
  stopRecording(): void {
    this.stopLevelMonitoring();
    if (this.mediaRecorder && this.mediaRecorder.state === 'recording') {
      this.mediaRecorder.stop();
      this.setState('processing');
    }
    if (this.stream) {
      this.stream.getTracks().forEach(t => t.stop());
      this.stream = null;
    }
    if (this.audioContext) {
      this.audioContext.close();
      this.audioContext = null;
    }
  }

  /**
   * Cancel recording without transcribing.
   */
  cancel(): void {
    this.stopLevelMonitoring();
    if (this.mediaRecorder && this.mediaRecorder.state === 'recording') {
      this.mediaRecorder.stop();
    }
    if (this.stream) {
      this.stream.getTracks().forEach(t => t.stop());
      this.stream = null;
    }
    this.audioChunks = [];
    this.setState('idle');
  }

  /**
   * Send recorded audio to the backend for Whisper.cpp transcription.
   */
  private async processRecording(): Promise<void> {
    if (this.audioChunks.length === 0) {
      this.setState('idle');
      return;
    }

    const audioBlob = new Blob(this.audioChunks, { type: 'audio/webm' });
    this.audioChunks = [];
    this.setState('processing');

    try {
      // Convert to base64 for JSON transport
      const base64 = await blobToBase64(audioBlob);

      const response = await fetch(`${BACKEND_URL}/api/stt/transcribe`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ audio: base64 }),
        signal: AbortSignal.timeout(30000), // 30s timeout for transcription
      });

      if (!response.ok) {
        throw new Error(`Transcription failed: HTTP ${response.status}`);
      }

      const result = await response.json();
      const text = result.text || '';

      if (text.trim()) {
        this.onTranscription?.(text.trim());
      } else {
        this.onError?.('No speech detected. Please try again or type your observations.');
      }
    } catch (err) {
      console.error('Transcription error:', err);
      this.onError?.(
        'Speech-to-text unavailable. Check that Whisper.cpp server is running, ' +
        'or type your observations in the text box.'
      );
    } finally {
      this.setState('idle');
    }
  }

  private setState(state: RecordingState): void {
    this._state = state;
    this.onStateChange?.(state);
  }

  /** Monitor audio input level for a VU meter / waveform visualisation. */
  private startLevelMonitoring(): void {
    if (!this.analyser) return;
    const dataArray = new Uint8Array(this.analyser.frequencyBinCount);

    this.levelInterval = window.setInterval(() => {
      if (!this.analyser) return;
      this.analyser.getByteTimeDomainData(dataArray);
      // Calculate RMS level
      let sum = 0;
      for (let i = 0; i < dataArray.length; i++) {
        const v = (dataArray[i] - 128) / 128;
        sum += v * v;
      }
      const rms = Math.sqrt(sum / dataArray.length);
      this.onAudioLevel?.(Math.min(1, rms * 3)); // Scale for visibility
    }, 50);
  }

  private stopLevelMonitoring(): void {
    if (this.levelInterval !== null) {
      clearInterval(this.levelInterval);
      this.levelInterval = null;
    }
  }
}

/**
 * Record a short audio clip for cry/sound analysis.
 * Returns base64-encoded audio that can be sent to the model.
 *
 * @param durationMs - Recording duration in milliseconds (default 10s)
 */
export async function recordAudioClip(durationMs = 10000): Promise<string | null> {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false },
    });

    return new Promise((resolve) => {
      const chunks: Blob[] = [];
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : 'audio/webm';
      const recorder = new MediaRecorder(stream, { mimeType });

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.push(e.data);
      };

      recorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        const blob = new Blob(chunks, { type: mimeType });
        const base64 = await blobToBase64(blob);
        resolve(base64);
      };

      recorder.start();
      setTimeout(() => {
        if (recorder.state === 'recording') recorder.stop();
      }, durationMs);
    });
  } catch {
    return null;
  }
}

/**
 * Check if the Whisper.cpp STT server is available.
 */
export async function checkSTTAvailable(): Promise<boolean> {
  try {
    const res = await fetch(`${BACKEND_URL}/api/stt/health`, {
      signal: AbortSignal.timeout(3000),
    });
    const data = await res.json();
    return data.status === 'ok';
  } catch {
    return false;
  }
}

// ── Utility ──

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const result = reader.result as string;
      // Strip the data URL prefix (data:audio/webm;base64,...)
      const base64 = result.includes(',') ? result.split(',')[1] : result;
      resolve(base64);
    };
    reader.onerror = reject;
    reader.readAsDataURL(blob);
  });
}
