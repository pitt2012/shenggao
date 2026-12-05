import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import type { Segment } from "@/types";
import { formatElapsed } from "@/lib/draft";

export function RecordPanel({
  recording,
  arming,
  stopping,
  elapsed,
  level,
  status,
  error,
  partial,
  segments,
  onStart,
  onStop,
}: {
  recording: boolean;
  arming: boolean;
  stopping: boolean;
  elapsed: number;
  level: number;
  status: string;
  error: string;
  partial: string;
  segments: Segment[];
  onStart: () => void;
  onStop: () => void;
}) {
  const [bars, setBars] = useState<number[]>(() => Array.from({ length: 42 }, () => 0.04));
  const [helpOpen, setHelpOpen] = useState(false);
  const permission = error.includes("权限");
  const live = recording || stopping;
  const busy = arming || stopping;

  useEffect(() => {
    if (!recording) return;
    setBars((current) => [...current.slice(-41), Math.max(0.04, level)]);
  }, [level, recording]);

  useEffect(() => {
    if (!live) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      event.preventDefault();
      if (!stopping) onStop();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [live, stopping, onStop]);

  const transcript = segments.map((segment) => segment.text.trim()).filter(Boolean);

  return (
    <section className={`grid gap-8 ${live ? "pb-28" : ""}`}>
      <header className="grid gap-2">
        <h1 className="font-serif text-4xl font-semibold tracking-tight">开始说</h1>
        <p className="max-w-xl text-base leading-7 text-muted-foreground">
          用普通话就好，中间夹几个英文词也没关系。说的时候文字会跟着出现，停下来再决定哪些留下。
        </p>
      </header>

      {!live ? (
        <div className="flex flex-col items-center gap-4 py-2">
          <div className="relative grid h-36 w-36 place-items-center">
            <button
              type="button"
              className="relative z-10 grid h-28 w-28 place-items-center rounded-full bg-primary text-primary-foreground shadow-lg transition hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-70"
              onClick={onStart}
              disabled={busy}
              aria-label="开始录音"
            >
              {arming ? <Loader2 className="h-7 w-7 animate-spin" /> : <span className="text-base font-medium">录音</span>}
            </button>
          </div>
          <div className="text-center">
            <p className="font-serif text-3xl tabular-nums">{formatElapsed(elapsed)}</p>
            <p className="mt-1 text-sm text-muted-foreground" aria-live="polite">
              {arming && !status ? "正在连接麦克风…" : status}
            </p>
          </div>
        </div>
      ) : null}

      {error ? (
        <div className="rounded-lg border border-primary/30 bg-primary/5 px-4 py-3 text-sm leading-6">
          <p>{error}</p>
          {permission ? <MicSteps /> : null}
        </div>
      ) : null}

      <div className="rounded-xl border border-border bg-card px-5 py-5 shadow-sm">
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h2 className="text-sm font-medium">实时转写</h2>
          <span className="text-xs text-muted-foreground">{recording ? "正在听" : "尚未开始"}</span>
        </div>
        <div className="min-h-48 font-serif text-xl leading-loose" aria-live="polite">
          {transcript.length === 0 && !partial ? (
            <p className="text-base leading-7 text-muted-foreground">这里会逐段出现你说过的话。</p>
          ) : (
            transcript.map((line, index) => <p key={`${index}-${line.slice(0, 12)}`}>{line}</p>)
          )}
          {partial ? <p className="text-primary/80">{partial}</p> : null}
          {recording ? <span className="ml-0.5 inline-block h-5 w-px animate-pulse bg-primary align-middle" /> : null}
        </div>
      </div>

      <div className="text-sm leading-6 text-muted-foreground">
        <button type="button" className="underline-offset-4 hover:underline" onClick={() => setHelpOpen((open) => !open)}>
          {helpOpen ? "收起麦克风说明" : "如果浏览器询问，请允许麦克风"}
        </button>
        <p className="mt-1">音频只在这台电脑上转写，不会上传。除非你在设置里填写了成文接口。</p>
        {helpOpen ? <MicSteps /> : null}
      </div>

      {live ? (
        <div className="fixed inset-x-0 bottom-0 z-50 border-t border-border bg-background/95 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 backdrop-blur">
          <div className="mx-auto flex max-w-6xl items-center justify-center gap-5 px-4">
            <p className="font-serif text-2xl tabular-nums">{formatElapsed(elapsed)}</p>
            <button
              type="button"
              className="relative grid h-16 w-16 place-items-center rounded-full bg-primary text-primary-foreground shadow-lg transition hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-70"
              onClick={onStop}
              disabled={stopping}
              aria-label="停止录音"
            >
              {recording ? <span className="record-ring absolute -inset-1 rounded-full border border-primary" /> : null}
              {stopping ? (
                <Loader2 className="h-6 w-6 animate-spin" />
              ) : (
                <span className="h-5 w-5 rounded-[3px] bg-primary-foreground" />
              )}
            </button>
            <div className="min-w-24 text-sm leading-5 text-muted-foreground">
              <p className="font-medium text-foreground">{stopping ? "正在结束" : "停止"}</p>
              <p aria-live="polite">{stopping ? (status || "最后一段还在转写…") : "也可按 Esc"}</p>
            </div>
          </div>
          {recording ? (
            <div className="mx-auto mt-2 flex h-6 max-w-6xl items-end justify-center gap-0.5 px-4" aria-hidden="true">
              {bars.map((height, index) => (
                <span
                  key={index}
                  className="w-1 rounded-full bg-[hsl(6_66%_42%/0.85)]"
                  style={{ height: `${Math.max(3, Math.round(height * 24))}px` }}
                />
              ))}
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

function MicSteps() {
  return (
    <ol className="mt-3 list-decimal space-y-1 pl-5 text-sm leading-6">
      <li>用 Safari、Chrome 或 Edge 打开 http://127.0.0.1:8741 ，不要用局域网地址。</li>
      <li>点地址栏左侧的锁，把麦克风设为允许。</li>
      <li>打开 macOS「系统设置 → 隐私与安全性 → 麦克风」，勾选这个浏览器。</li>
      <li>改完权限后用 Command + Q 完全退出浏览器，再重新打开这个页面。</li>
    </ol>
  );
}
