import type { ServerSegment } from "@/types";

export type RecorderHandlers = {
  onStatus: (message: string, phase: string) => void;
  onPartial: (text: string) => void;
  onSegment: (segment: ServerSegment) => void;
  onLevel: (level: number) => void;
  onError: (message: string) => void;
  onStopped: () => void;
  onSession: (id: string) => void;
};

type SocketPayload = {
  type: string;
  id?: string;
  message?: string;
  phase?: string;
  text?: string;
  segment?: ServerSegment;
};

export function describeMediaError(error: unknown) {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") {
    return "浏览器没有拿到麦克风权限。";
  }
  if (name === "NotFoundError" || name === "OverconstrainedError") {
    return "没有找到可用的麦克风。请在系统设置的“声音 → 输入”里确认设备。";
  }
  if (error instanceof Error && error.message) return error.message;
  return "录音没有开始。";
}

export class Recorder {
  private handlers: RecorderHandlers;
  private stream: MediaStream | null = null;
  private context: AudioContext | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private node: AudioWorkletNode | null = null;
  private gain: GainNode | null = null;
  private socket: WebSocket | null = null;
  private sampleRate = 16000;
  private pending: Float32Array[] = [];
  private pendingSamples = 0;
  private live = false;
  private stopping = false;
  private expectClose = false;
  private stopped = false;
  private reported = false;
  private finishers: Array<() => void> = [];
  private lastLevelAt = 0;
  private meter = 0;

  constructor(handlers: RecorderHandlers) {
    this.handlers = handlers;
  }

  async start() {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("这个浏览器不能录音。请用 Safari、Chrome 或 Edge 打开 http://127.0.0.1:8741 。");
    }
    // Create and resume the audio context in this click, before any await.
    // WKWebView drops the user-gesture after getUserMedia, so a context
    // created later stays suspended and the second recording captures nothing.
    const context = new AudioContext();
    this.context = context;
    const resumed = context.resume();
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
        video: false,
      });
      await resumed;
      this.sampleRate = context.sampleRate;
      await this.context.audioWorklet.addModule("/capture-worklet.js");
      const protocol = location.protocol === "https:" ? "wss" : "ws";
      this.socket = new WebSocket(`${protocol}://${location.host}/ws/transcribe`);
      await this.waitUntilOpen();
      this.attachSocket();
      this.socket.send(JSON.stringify({ type: "start", sample_rate: this.sampleRate }));
      this.node = new AudioWorkletNode(this.context, "shenggao-capture");
      this.source = this.context.createMediaStreamSource(this.stream);
      this.gain = this.context.createGain();
      this.gain.gain.value = 0;
      this.source.connect(this.node);
      this.node.connect(this.gain);
      this.gain.connect(this.context.destination);
      this.node.port.onmessage = (event: MessageEvent<Float32Array>) => {
        this.capture(event.data);
      };
      this.live = true;
    } catch (error) {
      this.releaseMedia();
      this.closeSocket();
      throw error instanceof Error ? error : new Error("录音没有开始。");
    }
  }

  async stop() {
    if (this.stopping || (this.stopped && !this.live)) return;
    this.stopping = true;
    this.live = false;
    this.node?.disconnect();
    this.source?.disconnect();
    this.gain?.disconnect();
    this.flush(true);
    this.releaseMedia();
    if (this.socket && this.socket.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify({ type: "stop" }));
      await this.waitUntilStopped();
      this.expectClose = true;
      this.socket.close();
    } else {
      this.finish();
    }
  }

  private waitUntilOpen() {
    const socket = this.socket;
    if (!socket) return Promise.reject(new Error("连不上本机的声稿服务。"));
    return new Promise<void>((resolve, reject) => {
      const timer = window.setTimeout(() => {
        reject(new Error("连不上本机的声稿服务。请确认 ./start.sh 还在运行。"));
      }, 8000);
      socket.onopen = () => {
        window.clearTimeout(timer);
        resolve();
      };
      socket.onerror = () => {
        window.clearTimeout(timer);
        reject(new Error("连不上本机的声稿服务。请确认 ./start.sh 还在运行。"));
      };
    });
  }

  private attachSocket() {
    const socket = this.socket;
    if (!socket) return;
    socket.onmessage = (event: MessageEvent<string>) => {
      let payload: SocketPayload;
      try {
        payload = JSON.parse(event.data) as SocketPayload;
      } catch {
        return;
      }
      if (payload.type === "session" && payload.id) {
        this.handlers.onSession(payload.id);
      } else if (payload.type === "status") {
        this.handlers.onStatus(payload.message ?? "", payload.phase ?? "");
      } else if (payload.type === "partial") {
        this.handlers.onPartial(payload.text ?? "");
      } else if (payload.type === "segment" && payload.segment) {
        this.handlers.onSegment(payload.segment);
      } else if (payload.type === "error") {
        this.reported = true;
        this.handlers.onError(payload.message || "转写中断了。");
      } else if (payload.type === "stopped") {
        this.finish();
        this.handlers.onStopped();
      }
    };
    socket.onclose = () => {
      if (this.expectClose || this.stopped) return;
      if (!this.reported) {
        this.handlers.onError("和本机服务的连接断了。请确认声稿还在运行。");
      }
      this.live = false;
      this.finish();
      this.handlers.onStopped();
    };
  }

  private capture(chunk: Float32Array) {
    if (!this.live) return;
    let sum = 0;
    for (let index = 0; index < chunk.length; index += 1) sum += chunk[index] * chunk[index];
    const rms = Math.sqrt(sum / Math.max(1, chunk.length));
    this.meter = this.meter * 0.65 + rms * 0.35;
    const now = performance.now();
    if (now - this.lastLevelAt > 70) {
      this.lastLevelAt = now;
      this.handlers.onLevel(Math.min(1, this.meter * 4));
    }
    this.pending.push(chunk);
    this.pendingSamples += chunk.length;
    this.flush(false);
  }

  private flush(force: boolean) {
    const threshold = Math.round(this.sampleRate * 0.1);
    if (!force && this.pendingSamples < threshold) return;
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN || this.pendingSamples === 0) return;
    const merged = new Float32Array(this.pendingSamples);
    let offset = 0;
    for (const chunk of this.pending) {
      merged.set(chunk, offset);
      offset += chunk.length;
    }
    this.pending = [];
    this.pendingSamples = 0;
    const pcm = new Int16Array(merged.length);
    for (let index = 0; index < merged.length; index += 1) {
      const sample = Math.max(-1, Math.min(1, merged[index]));
      pcm[index] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
    }
    this.socket.send(pcm.buffer);
  }

  private waitUntilStopped() {
    if (this.stopped) return Promise.resolve();
    return new Promise<void>((resolve) => {
      this.finishers.push(resolve);
      window.setTimeout(resolve, 10 * 60 * 1000);
    });
  }

  private finish() {
    this.stopped = true;
    const waiting = this.finishers;
    this.finishers = [];
    waiting.forEach((resolve) => resolve());
  }

  private releaseMedia() {
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
    const context = this.context;
    this.context = null;
    this.source = null;
    this.node = null;
    this.gain = null;
    if (context && context.state !== "closed") void context.close();
  }

  private closeSocket() {
    if (this.socket && this.socket.readyState <= WebSocket.OPEN) {
      this.expectClose = true;
      this.socket.close();
    }
  }
}
