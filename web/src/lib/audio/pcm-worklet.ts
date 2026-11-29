/**
 * AudioWorklet: microphone → 16 kHz mono Int16 PCM frames (100 ms each) for /ws/stt, plus a
 * level reading every ~50 ms for the glass mic. Runs on the audio thread.
 *
 * Resampling is a box filter: average every `sampleRate / 16000` input samples. Cheap, and it
 * low-passes enough for speech recognition.
 */

// AudioWorkletGlobalScope is not in TypeScript's DOM lib; declare what we use.
declare const sampleRate: number;
declare class AudioWorkletProcessor {
  readonly port: MessagePort;
}
declare function registerProcessor(name: string, ctor: new () => AudioWorkletProcessor): void;

const TARGET_RATE = 16_000;
const FRAME_SAMPLES = 1_600; // 100 ms at 16 kHz

class PcmCapture extends AudioWorkletProcessor {
  private readonly step = sampleRate / TARGET_RATE;
  private phase = 0;
  private acc = 0;
  private accN = 0;
  private frame = new Int16Array(FRAME_SAMPLES);
  private filled = 0;
  private sumSq = 0;
  private levelN = 0;
  private readonly levelEvery = Math.round(sampleRate * 0.05);

  process(inputs: Float32Array[][]): boolean {
    const channel = inputs[0]?.[0];
    if (!channel) return true;
    for (let i = 0; i < channel.length; i++) {
      const s = channel[i] ?? 0;
      this.sumSq += s * s;
      this.levelN++;
      this.acc += s;
      this.accN++;
      this.phase += 1;
      if (this.phase >= this.step) {
        this.phase -= this.step;
        const v = Math.max(-1, Math.min(1, this.acc / this.accN));
        this.frame[this.filled++] = v < 0 ? v * 0x8000 : v * 0x7fff;
        this.acc = 0;
        this.accN = 0;
        if (this.filled === FRAME_SAMPLES) {
          this.port.postMessage({ type: "pcm", frame: this.frame }, [this.frame.buffer]);
          this.frame = new Int16Array(FRAME_SAMPLES);
          this.filled = 0;
        }
      }
      if (this.levelN >= this.levelEvery) {
        this.port.postMessage({ type: "level", rms: Math.sqrt(this.sumSq / this.levelN) });
        this.sumSq = 0;
        this.levelN = 0;
      }
    }
    return true;
  }
}

registerProcessor("pcm-capture", PcmCapture);
