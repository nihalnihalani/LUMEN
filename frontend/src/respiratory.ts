/**
 * LUMEN Respiratory Counter
 * ==========================
 * Tap-to-count respiratory rate measurement.
 *
 * The CHW taps a button each time the baby breathes in during a 15-second
 * window. The system uses median-filtered inter-tap intervals to calculate
 * the breathing rate, which is more robust to timing errors than simple
 * count-based methods.
 *
 * Why median filtering?
 *   CHWs often mistime individual taps. By taking the median inter-tap
 *   interval (rather than total count / time), we eliminate outlier taps
 *   caused by hesitation or double-taps.
 */

export class RespiratoryCounter {
  private taps: number[] = [];
  private _isActive = false;
  private timerId: number | null = null;
  private startTime: number | null = null;
  private durationSec: number;

  // Callbacks for UI updates
  onTick?: (secondsRemaining: number) => void;
  onComplete?: (result: RespiratoryResult) => void;
  onTapRegistered?: (count: number) => void;

  constructor(durationSec = 15) {
    this.durationSec = durationSec;
  }

  get isActive(): boolean { return this._isActive; }
  get tapCount(): number { return this.taps.length; }

  /**
   * Start the counting timer.
   * The CHW taps the button with each breath until the timer finishes.
   */
  start(): void {
    this.taps = [];
    this._isActive = true;
    this.startTime = Date.now();

    let remaining = this.durationSec;

    // Tick every second to update the countdown UI
    this.timerId = window.setInterval(() => {
      remaining -= 1;
      this.onTick?.(remaining);

      if (remaining <= 0) {
        this.stop();
      }
    }, 1000);
  }

  /**
   * Register a single breath tap.
   * Called each time the CHW taps the screen.
   */
  tap(): void {
    if (!this._isActive) return;
    this.taps.push(Date.now());
    this.onTapRegistered?.(this.taps.length);
  }

  /**
   * Stop counting and calculate the result.
   */
  stop(): void {
    if (this.timerId !== null) {
      clearInterval(this.timerId);
      this.timerId = null;
    }
    this._isActive = false;

    const result = this.calculateRate();
    this.onComplete?.(result);
  }

  /**
   * Calculate the respiratory rate from recorded taps.
   *
   * Method: Compute all inter-tap intervals, take the median,
   * and extrapolate to breaths per minute.
   *
   * @returns Respiratory rate result with confidence indicator.
   */
  private calculateRate(): RespiratoryResult {
    if (this.taps.length < 2) {
      return {
        rate: null,
        breaths_counted: this.taps.length,
        confidence: 'low',
        message: 'Not enough taps recorded. Please try again.',
      };
    }

    // Calculate inter-tap intervals (in ms)
    const intervals: number[] = [];
    for (let i = 1; i < this.taps.length; i++) {
      intervals.push(this.taps[i] - this.taps[i - 1]);
    }

    // Sort for median computation
    const sorted = [...intervals].sort((a, b) => a - b);
    const medianInterval = sorted[Math.floor(sorted.length / 2)];

    // Extrapolate to breaths per minute
    const ratePerMin = Math.round(60000 / medianInterval);

    // Determine confidence based on tap count
    let confidence: 'high' | 'moderate' | 'low';
    if (this.taps.length >= 8) {
      confidence = 'high';
    } else if (this.taps.length >= 4) {
      confidence = 'moderate';
    } else {
      confidence = 'low';
    }

    // Clinical interpretation (WHO threshold: ≥60/min = fast breathing in neonate)
    let message = `${ratePerMin} breaths/min`;
    if (ratePerMin >= 60) {
      message += ' — ⚠️ Fast breathing (above WHO threshold of 60/min)';
    } else if (ratePerMin < 30) {
      message += ' — ⚠️ Slow breathing (below normal range)';
    } else {
      message += ' — Within normal range';
    }

    return {
      rate: ratePerMin,
      breaths_counted: this.taps.length,
      confidence,
      message,
    };
  }
}

/** Result of a respiratory rate measurement. */
export interface RespiratoryResult {
  rate: number | null;
  breaths_counted: number;
  confidence: 'high' | 'moderate' | 'low';
  message: string;
}
