import { useEffect, useRef, useState } from "react";
import { Settings } from "lucide-react";
import { DonePanel } from "@/components/DonePanel";
import { RecordPanel } from "@/components/RecordPanel";
import { ReviewPanel } from "@/components/ReviewPanel";
import { SettingsDialog } from "@/components/SettingsDialog";
import { WritePanel } from "@/components/WritePanel";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { adoptSegment, composeDraft, getHealth, revealNote, saveNote } from "@/lib/api";
import { buildDraft } from "@/lib/draft";
import { describeMediaError, Recorder } from "@/lib/recorder";
import type { Health, Phase, Segment } from "@/types";

const STEPS: { id: Phase; label: string }[] = [
  { id: "record", label: "录音" },
  { id: "review", label: "整理" },
  { id: "write", label: "成文" },
  { id: "done", label: "保存" },
];

export default function App() {
  const [phase, setPhase] = useState<Phase>("record");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState("");
  const [recording, setRecording] = useState(false);
  const [arming, setArming] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [startedAt, setStartedAt] = useState(0);
  const [level, setLevel] = useState(0);
  const [status, setStatus] = useState("按下面的按钮开始录音");
  const [error, setError] = useState("");
  const [partial, setPartial] = useState("");
  const [segments, setSegments] = useState<Segment[]>([]);
  const [title, setTitle] = useState("");
  const [article, setArticle] = useState("");
  const [notice, setNotice] = useState("");
  const [composeMode, setComposeMode] = useState<"local" | "llm" | null>(null);
  const [composedDraft, setComposedDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [savedPath, setSavedPath] = useState("");
  const [savedName, setSavedName] = useState("");
  const [confirmNew, setConfirmNew] = useState(false);
  const [revealError, setRevealError] = useState("");
  const [sessionId, setSessionId] = useState("");
  const recorderRef = useRef<Recorder | null>(null);
  const recordingRef = useRef(false);
  const stoppingRef = useRef(false);

  async function refreshHealth() {
    try {
      setHealth(await getHealth());
      setOffline("");
    } catch {
      setOffline("声稿服务没有连上。请在终端运行 ./start.sh，并用浏览器打开 http://127.0.0.1:8741 。");
    }
  }

  useEffect(() => {
    void refreshHealth();
  }, []);

  useEffect(() => {
    if (!recording) return;
    const timer = window.setInterval(() => {
      const next = Math.floor((Date.now() - startedAt) / 1000);
      setElapsed(next);
      if (next >= 60 * 60) void recorderRef.current?.stop();
    }, 250);
    return () => window.clearInterval(timer);
  }, [recording, startedAt]);

  async function start() {
    setError("");
    setSegments([]);
    setPartial("");
    setTitle("");
    setArticle("");
    setNotice("");
    setComposeMode(null);
    setSavedPath("");
    setSessionId("");
    setPhase("record");
    setElapsed(0);
    setArming(true);
    const recorder = new Recorder({
      onSession: setSessionId,
      onStatus: (message) => setStatus(message || "正在听…"),
      onPartial: setPartial,
      onSegment: (raw) => setSegments((current) => [...current, adoptSegment(raw)]),
      onLevel: setLevel,
      onError: (message) => {
        setError(message);
        if (recordingRef.current && !stoppingRef.current) void halt();
      },
      onStopped: () => {
        recordingRef.current = false;
        setRecording(false);
        setStopping(false);
        setArming(false);
        setLevel(0);
        setPhase("review");
        setStatus("录音结束");
      },
    });
    recorderRef.current = recorder;
    try {
      await recorder.start();
      recordingRef.current = true;
      setRecording(true);
      setArming(false);
      setStartedAt(Date.now());
      setStatus("正在听…");
    } catch (reason) {
      setArming(false);
      setError(describeMediaError(reason));
      setStatus("按下面的按钮开始录音");
    }
  }

  async function halt() {
    if (stoppingRef.current) return;
    stoppingRef.current = true;
    setStopping(true);
    setStatus("正在结束，最后一段还在转写…");
    try {
      await recorderRef.current?.stop();
    } finally {
      stoppingRef.current = false;
      recordingRef.current = false;
      setRecording(false);
      setStopping(false);
      setArming(false);
      setLevel(0);
    }
  }

  function resetForNewRecording() {
    stoppingRef.current = false;
    recordingRef.current = false;
    recorderRef.current = null;
    setRecording(false);
    setArming(false);
    setStopping(false);
    setSegments([]);
    setPartial("");
    setError("");
    setTitle("");
    setArticle("");
    setNotice("");
    setComposeMode(null);
    setComposedDraft("");
    setSavedPath("");
    setSavedName("");
    setRevealError("");
    setSessionId("");
    setLevel(0);
    setElapsed(0);
    setPhase("record");
    setStatus("按下面的按钮开始录音");
  }

  function requestAnotherRecording() {
    const unsaved = phase !== "done" && segments.some((segment) => segment.text.trim());
    if (unsaved) {
      setConfirmNew(true);
      return;
    }
    resetForNewRecording();
  }

  async function generate(mode: "auto" | "local") {
    const draft = buildDraft(segments);
    if (!draft.trim()) return;
    setBusy(true);
    setError("");
    setPhase("write");
    try {
      const result = await composeDraft(draft, mode);
      setTitle(result.title);
      setArticle(result.article);
      setNotice(result.notice);
      setComposeMode(result.mode);
      setComposedDraft(draft);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "没有生成成文。");
      setPhase("review");
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    setBusy(true);
    setError("");
    try {
      const saved = await saveNote({
        title,
        article,
        draft: buildDraft(segments),
        sessionId,
        segments,
      });
      setSavedPath(saved.path);
      setSavedName(saved.filename);
      setPhase("done");
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "没有保存。";
      setError(message);
      if (message.includes("库路径") || message.includes("路径")) setSettingsOpen(true);
    } finally {
      setBusy(false);
    }
  }

  const draftNow = buildDraft(segments);

  return (
    <div className="mx-auto grid min-h-screen max-w-6xl gap-8 px-4 py-6 md:grid-cols-[220px_minmax(0,1fr)] md:px-8 md:py-10">
      <aside className="md:sticky md:top-8 md:self-start">
        <div className="flex items-center justify-between gap-3 md:block">
          <div>
            <div className="flex items-center gap-2">
              <span className="grid h-9 w-9 place-items-center rounded-full border border-primary font-serif text-lg">声</span>
              <span className="font-serif text-2xl font-semibold">声稿</span>
            </div>
            <p className="mt-2 hidden text-sm leading-6 text-muted-foreground md:block">把说的话，收成一篇笔记。</p>
          </div>
          <Button className="md:mt-6" variant="outline" onClick={() => setSettingsOpen(true)}>
            <Settings className="h-4 w-4" />
            设置
          </Button>
        </div>
        <ol className="mt-4 flex gap-2 overflow-x-auto md:mt-8 md:flex-col">
          {STEPS.map((step, index) => {
            const current = STEPS.findIndex((item) => item.id === phase);
            const active = step.id === phase;
            const done = index < current;
            return (
              <li
                key={step.id}
                className={`flex shrink-0 items-center gap-2 whitespace-nowrap rounded-full px-3 py-1.5 text-sm md:rounded-md ${
                  active ? "bg-card text-foreground shadow-sm" : "text-muted-foreground"
                }`}
              >
                <span
                  className={`grid h-5 w-5 place-items-center rounded-full text-[11px] ${
                    active || done ? "bg-[hsl(164_42%_22%)] text-[hsl(40_45%_97%)]" : "bg-secondary"
                  }`}
                >
                  {index + 1}
                </span>
                {step.label}
              </li>
            );
          })}
        </ol>
        <p className="mt-6 hidden text-xs leading-5 text-muted-foreground md:block">{engineLabel(health, offline)}</p>
      </aside>
      <main className="min-w-0 pb-16">
        {offline ? (
          <div className="rounded-xl border border-primary/30 bg-card px-5 py-6">
            <h1 className="font-serif text-3xl">服务还没起来</h1>
            <p className="mt-3 max-w-xl text-sm leading-6 text-muted-foreground">{offline}</p>
            <Button className="mt-4" variant="pine" onClick={() => void refreshHealth()}>
              重试
            </Button>
          </div>
        ) : null}
        {!offline && phase === "record" ? (
          <RecordPanel
            recording={recording}
            arming={arming}
            stopping={stopping}
            elapsed={elapsed}
            level={level}
            status={status}
            error={error || health?.engine_error || ""}
            partial={partial}
            segments={segments}
            onStart={() => void start()}
            onStop={() => void halt()}
          />
        ) : null}
        {!offline && error && phase === "review" ? (
          <p className="mb-4 rounded-lg border border-primary/30 bg-primary/5 px-4 py-3 text-sm leading-6">{error}</p>
        ) : null}
        {!offline && phase === "review" ? (
          <ReviewPanel
            segments={segments}
            onChange={setSegments}
            onCompose={() => void generate("auto")}
            onRerecord={requestAnotherRecording}
          />
        ) : null}
        {!offline && phase === "write" ? (
          <WritePanel
            title={title}
            article={article}
            notice={notice}
            mode={composeMode}
            draftChanged={Boolean(composedDraft) && draftNow !== composedDraft}
            busy={busy}
            error={error}
            onTitle={setTitle}
            onArticle={setArticle}
            onRegenerate={() => void generate("auto")}
            onLocal={() => void generate("local")}
            onBack={() => setPhase("review")}
            onSave={() => void save()}
          />
        ) : null}
        {!offline && phase === "done" ? (
          <DonePanel
            path={savedPath}
            filename={savedName}
            notice={revealError}
            onAgain={resetForNewRecording}
            onReveal={() =>
              void revealNote(savedPath).catch((reason: unknown) => {
                setRevealError(reason instanceof Error ? reason.message : "没有打开文件夹。路径可以复制。");
              })
            }
          />
        ) : null}
      </main>
      <SettingsDialog open={settingsOpen} onOpenChange={setSettingsOpen} onSaved={() => void refreshHealth()} />
      <Dialog open={confirmNew} onOpenChange={setConfirmNew}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>再录一条？</DialogTitle>
            <DialogDescription>当前还没保存的分段会被清掉。已经写入 Obsidian 的笔记不会受影响。</DialogDescription>
          </DialogHeader>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setConfirmNew(false)}>
              留下
            </Button>
            <Button
              variant="pine"
              onClick={() => {
                setConfirmNew(false);
                resetForNewRecording();
              }}
            >
              清空并重录
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function engineLabel(health: Health | null, offline: string) {
  if (offline) return "未连接到本机服务";
  if (!health) return "正在连接本机服务…";
  if (health.engine_error) return health.engine_error;
  if (health.backend === "mlx") return `本地转写 · Apple MLX`;
  if (health.backend === "faster-whisper") return `本地转写 · CPU · ${health.model}`;
  return "还没有可用的转写引擎";
}
