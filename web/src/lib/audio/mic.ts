import workletUrl from "./pcm-worklet.ts?worker&url";

export interface MicHandlers {
  /** 100 ms of 16 kHz mono Int16 PCM. */
  onPcm?: (frame: Int16Array) => void;
  /** Loudness 0..1, about 20 times a second. */
  onLevel?: (level: number) => void;
}

export interface Mic {
  stop: () => void;
}

/** An AudioContext made in a tap on another screen, waiting for the one that records. */
let warmed: { ctx: AudioContext; timer: number } | null = null;

/**
 * Call in a tap that leads to recording on the next screen (Today's glass mic, whose camera
 * flies in first). iOS only lets audio start from the tap itself, which is over by the time
 * that screen opens; the context made here is picked up by `createAudioContext` there. Closed
 * by itself if nothing records within a few seconds.
 */
export function warmAudio() {
  if (warmed || typeof AudioContext === "undefined") return;
  const ctx = new AudioContext({ latencyHint: "interactive" });
  const timer = window.setTimeout(() => {
    warmed = null;
    void ctx.close();
  }, 5000);
  warmed = { ctx, timer };
}

/**
 * Create the AudioContext synchronously inside the tap handler, before any await: iOS only
 * lets audio start from a user gesture (lib/audio/README.md). Uses the one `warmAudio` made,
 * when the tap was on the screen before.
 */
export function createAudioContext(): AudioContext {
  if (warmed) {
    const { ctx, timer } = warmed;
    warmed = null;
    window.clearTimeout(timer);
    return ctx;
  }
  return new AudioContext({ latencyHint: "interactive" });
}

/** Speech RMS rarely passes ~0.25; scale so normal talking fills most of the meter. */
export const rmsToLevel = (rms: number) => Math.min(1, Math.sqrt(rms * 4));

/**
 * Open the microphone through the PCM worklet. The mic is held only while recording: `stop`
 * releases the tracks and closes the context, so the browser's mic indicator goes away.
 */
export async function openMic(ctx: AudioContext, handlers: MicHandlers): Promise<Mic> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      channelCount: 1,
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
  });
  try {
    if (ctx.state === "suspended") await ctx.resume();
    await ctx.audioWorklet.addModule(workletUrl);
    const source = ctx.createMediaStreamSource(stream);
    const node = new AudioWorkletNode(ctx, "pcm-capture", {
      numberOfInputs: 1,
      numberOfOutputs: 1,
    });
    node.port.onmessage = (
      e: MessageEvent<{ type: "pcm"; frame: Int16Array } | { type: "level"; rms: number }>,
    ) => {
      if (e.data.type === "pcm") handlers.onPcm?.(e.data.frame);
      else handlers.onLevel?.(rmsToLevel(e.data.rms));
    };
    // Some browsers only run a worklet that reaches the destination; a muted gain keeps it
    // pulled without playing the mic back through the speaker.
    const mute = ctx.createGain();
    mute.gain.value = 0;
    source.connect(node).connect(mute).connect(ctx.destination);
    return {
      stop: () => {
        node.port.onmessage = null;
        source.disconnect();
        node.disconnect();
        mute.disconnect();
        for (const track of stream.getTracks()) track.stop();
        void ctx.close();
      },
    };
  } catch (e) {
    for (const track of stream.getTracks()) track.stop();
    void ctx.close();
    throw e;
  }
}
