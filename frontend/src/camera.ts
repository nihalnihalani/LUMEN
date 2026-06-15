/**
 * LUMEN Camera System
 * =====================
 * Handles the camera feed, guided overlay rendering, image capture,
 * and flashlight/torch control for field use in dim environments.
 *
 * The overlay system draws semi-transparent masks on a canvas layer over
 * the live video feed. Each assessment step has a specific overlay shape
 * (oval for face, circle for umbilicus, foot outline, etc.) that guides
 * the CHW to position the baby correctly.
 *
 * Supports 7 overlay types:
 *   - face: Oval for facial assessment (jaundice, dysmorphic features)
 *   - eyes: Twin ovals for scleral icterus check
 *   - chest: Rectangle for respiratory/skin assessment
 *   - umbilicus: Circle for cord infection check
 *   - body: Full-frame rectangle for overall assessment
 *   - foot: Foot-shaped outline for gestational age (plantar creases)
 *   - placenta: Large circle for placenta inspection
 *
 * Fallback: If camera permission is denied or no camera is available,
 * the system falls back to file upload.
 */

import { OverlayType } from './types';

export class CameraManager {
  private video: HTMLVideoElement;
  private canvas: HTMLCanvasElement;
  private ctx: CanvasRenderingContext2D;
  private stream: MediaStream | null = null;
  private currentOverlay: OverlayType | null = null;
  private animationFrame: number | null = null;
  private _isActive = false;
  private _flashOn = false;

  constructor(videoId: string, canvasId: string) {
    this.video = document.getElementById(videoId) as HTMLVideoElement;
    this.canvas = document.getElementById(canvasId) as HTMLCanvasElement;
    this.ctx = this.canvas.getContext('2d')!;
  }

  get isActive(): boolean { return this._isActive; }
  get flashOn(): boolean { return this._flashOn; }

  /**
   * Start the camera feed.
   * Prefers the rear camera (environment) for field use.
   * Falls back gracefully if camera is unavailable.
   */
  async start(): Promise<boolean> {
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: 'environment',
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      });

      this.video.srcObject = this.stream;
      await this.video.play();

      // Match canvas dimensions to video
      this.video.addEventListener('loadedmetadata', () => {
        this.canvas.width = this.video.videoWidth;
        this.canvas.height = this.video.videoHeight;
      });

      this._isActive = true;
      this.startOverlayRendering();
      return true;
    } catch (err) {
      console.warn('Camera unavailable:', err);
      this._isActive = false;
      return false;
    }
  }

  /** Stop the camera feed and release resources. */
  stop(): void {
    if (this.animationFrame) {
      cancelAnimationFrame(this.animationFrame);
      this.animationFrame = null;
    }
    // Turn off flash before stopping
    if (this._flashOn) {
      this.toggleFlash();
    }
    if (this.stream) {
      this.stream.getTracks().forEach(t => t.stop());
      this.stream = null;
    }
    this.video.srcObject = null;
    this._isActive = false;
  }

  /** Set the current overlay type (determines the guide shape). */
  setOverlay(type: OverlayType): void {
    this.currentOverlay = type;
  }

  /**
   * Toggle the device flashlight/torch.
   * Uses the ImageCapture API constraint. Falls back silently if unsupported.
   * Especially useful in dim huts and rural homes.
   */
  async toggleFlash(): Promise<boolean> {
    if (!this.stream) return false;

    const track = this.stream.getVideoTracks()[0];
    if (!track) return false;

    try {
      // Check if torch is supported via capabilities
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const capabilities = track.getCapabilities?.() as any;
      if (!capabilities?.torch) {
        console.warn('Torch not supported on this device');
        return false;
      }

      this._flashOn = !this._flashOn;
      await track.applyConstraints({
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        advanced: [{ torch: this._flashOn } as any],
      });
      return this._flashOn;
    } catch (err) {
      console.warn('Could not toggle flash:', err);
      return false;
    }
  }

  /**
   * Capture a still image from the video feed.
   * Returns base64-encoded JPEG (no data URL prefix).
   * Also triggers a visual flash animation for feedback.
   */
  captureImage(): string {
    // Trigger flash animation
    const flash = document.getElementById('capture-flash');
    if (flash) {
      flash.classList.add('flash-active');
      setTimeout(() => flash.classList.remove('flash-active'), 150);
    }

    const captureCanvas = document.createElement('canvas');
    captureCanvas.width = this.video.videoWidth;
    captureCanvas.height = this.video.videoHeight;
    const ctx = captureCanvas.getContext('2d')!;
    ctx.drawImage(this.video, 0, 0);
    // Return base64 without the "data:image/jpeg;base64," prefix
    const dataUrl = captureCanvas.toDataURL('image/jpeg', 0.85);
    return dataUrl.split(',')[1];
  }

  /**
   * Continuously render the overlay guide on the canvas.
   * Uses requestAnimationFrame for smooth rendering.
   */
  private startOverlayRendering(): void {
    const render = () => {
      if (!this._isActive) return;
      this.renderOverlay();
      this.animationFrame = requestAnimationFrame(render);
    };
    this.animationFrame = requestAnimationFrame(render);
  }

  /**
   * Draw the overlay for the current assessment step.
   * The overlay is a dark semi-transparent mask with a clear cutout
   * showing where the CHW should position the subject.
   */
  private renderOverlay(): void {
    const w = this.canvas.width;
    const h = this.canvas.height;
    if (w === 0 || h === 0) return;

    this.ctx.clearRect(0, 0, w, h);

    if (!this.currentOverlay) return;

    // ── Draw the dark overlay mask ──
    this.ctx.fillStyle = 'rgba(0, 0, 0, 0.45)';
    this.ctx.fillRect(0, 0, w, h);

    // ── Cut out the guide shape ──
    this.ctx.globalCompositeOperation = 'destination-out';
    this.ctx.fillStyle = 'rgba(0, 0, 0, 1)';

    switch (this.currentOverlay) {
      case 'face':
        this.drawEllipse(w * 0.5, h * 0.4, w * 0.22, h * 0.3);
        break;
      case 'eyes':
        // Two small ovals for the eyes
        this.drawEllipse(w * 0.35, h * 0.45, w * 0.12, h * 0.07);
        this.drawEllipse(w * 0.65, h * 0.45, w * 0.12, h * 0.07);
        break;
      case 'chest':
        this.drawRoundedRect(w * 0.15, h * 0.15, w * 0.7, h * 0.6, 20);
        break;
      case 'umbilicus':
        this.drawCircle(w * 0.5, h * 0.45, Math.min(w, h) * 0.18);
        break;
      case 'body':
        this.drawRoundedRect(w * 0.08, h * 0.05, w * 0.84, h * 0.85, 20);
        break;
      case 'foot':
        // Foot-shaped outline: a rounded rectangle ~ proportions of a baby foot
        this.drawFootShape(w * 0.5, h * 0.45, Math.min(w, h) * 0.35);
        break;
      case 'placenta':
        // Large circle for placenta — nearly fills the frame
        this.drawCircle(w * 0.5, h * 0.45, Math.min(w, h) * 0.35);
        break;
    }

    // ── Draw the guide border ──
    this.ctx.globalCompositeOperation = 'source-over';
    this.ctx.strokeStyle = 'rgba(255, 255, 255, 0.7)';
    this.ctx.lineWidth = 2;
    this.ctx.setLineDash([8, 6]); // Dashed line for the guide

    switch (this.currentOverlay) {
      case 'face':
        this.strokeEllipse(w * 0.5, h * 0.4, w * 0.22, h * 0.3);
        break;
      case 'eyes':
        this.strokeEllipse(w * 0.35, h * 0.45, w * 0.12, h * 0.07);
        this.strokeEllipse(w * 0.65, h * 0.45, w * 0.12, h * 0.07);
        break;
      case 'chest':
        this.strokeRoundedRect(w * 0.15, h * 0.15, w * 0.7, h * 0.6, 20);
        break;
      case 'umbilicus':
        this.strokeCircle(w * 0.5, h * 0.45, Math.min(w, h) * 0.18);
        break;
      case 'body':
        this.strokeRoundedRect(w * 0.08, h * 0.05, w * 0.84, h * 0.85, 20);
        break;
      case 'foot':
        this.strokeFootShape(w * 0.5, h * 0.45, Math.min(w, h) * 0.35);
        break;
      case 'placenta':
        this.strokeCircle(w * 0.5, h * 0.45, Math.min(w, h) * 0.35);
        break;
    }

    this.ctx.setLineDash([]); // Reset
  }

  // ── Shape drawing helpers ──

  private drawEllipse(cx: number, cy: number, rx: number, ry: number): void {
    this.ctx.beginPath();
    this.ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
    this.ctx.fill();
  }

  private strokeEllipse(cx: number, cy: number, rx: number, ry: number): void {
    this.ctx.beginPath();
    this.ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
    this.ctx.stroke();
  }

  private drawCircle(cx: number, cy: number, r: number): void {
    this.ctx.beginPath();
    this.ctx.arc(cx, cy, r, 0, Math.PI * 2);
    this.ctx.fill();
  }

  private strokeCircle(cx: number, cy: number, r: number): void {
    this.ctx.beginPath();
    this.ctx.arc(cx, cy, r, 0, Math.PI * 2);
    this.ctx.stroke();
  }

  private drawRoundedRect(x: number, y: number, w: number, h: number, r: number): void {
    this.ctx.beginPath();
    this.ctx.roundRect(x, y, w, h, r);
    this.ctx.fill();
  }

  private strokeRoundedRect(x: number, y: number, w: number, h: number, r: number): void {
    this.ctx.beginPath();
    this.ctx.roundRect(x, y, w, h, r);
    this.ctx.stroke();
  }

  /**
   * Draw a foot-shaped cutout (rounded oblong, narrow at heel, wider at toes).
   * Uses an elongated ellipse — sufficient for positioning guidance.
   */
  private drawFootShape(cx: number, cy: number, size: number): void {
    // Foot is roughly 2.5:1 ratio (length to width) for a neonate
    const halfW = size * 0.28;
    const halfH = size * 0.65;
    this.ctx.beginPath();
    this.ctx.ellipse(cx, cy, halfW, halfH, 0, 0, Math.PI * 2);
    this.ctx.fill();
  }

  private strokeFootShape(cx: number, cy: number, size: number): void {
    const halfW = size * 0.28;
    const halfH = size * 0.65;
    this.ctx.beginPath();
    this.ctx.ellipse(cx, cy, halfW, halfH, 0, 0, Math.PI * 2);
    this.ctx.stroke();
  }

  /**
   * Record a short video clip as a series of frames for respiratory video analysis.
   * Gemma 4 E4B can analyze multiple sequential frames to detect chest movement,
   * nasal flaring, and intercostal retractions over time.
   *
   * @param durationMs - Recording duration in milliseconds (default 5 seconds)
   * @param fps - Frames per second to capture (default 2)
   * @returns Array of base64-encoded JPEG frames
   */
  async recordVideoClip(durationMs = 5000, fps = 2): Promise<string[]> {
    if (!this._isActive || !this.video.videoWidth) return [];

    const frames: string[] = [];
    const interval = 1000 / fps;

    return new Promise((resolve) => {
      const captureCanvas = document.createElement('canvas');
      captureCanvas.width = this.video.videoWidth;
      captureCanvas.height = this.video.videoHeight;
      const ctx = captureCanvas.getContext('2d')!;

      const timer = window.setInterval(() => {
        ctx.drawImage(this.video, 0, 0);
        const dataUrl = captureCanvas.toDataURL('image/jpeg', 0.7);
        frames.push(dataUrl.split(',')[1]);
      }, interval);

      setTimeout(() => {
        clearInterval(timer);
        resolve(frames);
      }, durationMs);
    });
  }
}
