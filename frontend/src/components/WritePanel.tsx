import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { countChars } from "@/lib/draft";

export function WritePanel({
  title,
  article,
  notice,
  mode,
  draftChanged,
  busy,
  error,
  onTitle,
  onArticle,
  onRegenerate,
  onLocal,
  onBack,
  onSave,
}: {
  title: string;
  article: string;
  notice: string;
  mode: "local" | "llm" | null;
  draftChanged: boolean;
  busy: boolean;
  error: string;
  onTitle: (value: string) => void;
  onArticle: (value: string) => void;
  onRegenerate: () => void;
  onLocal: () => void;
  onBack: () => void;
  onSave: () => void;
}) {
  return (
    <section className="grid gap-6">
      <header className="grid gap-2">
        <h1 className="font-serif text-4xl font-semibold tracking-tight">写成一篇笔记</h1>
        <p className="max-w-xl text-base leading-7 text-muted-foreground">
          成文可以继续改。保存进 Obsidian 的是你现在看到的这一篇，不是最初的录音原文。
        </p>
      </header>
      {notice ? (
        <div
          className={`rounded-lg border px-4 py-3 text-sm leading-6 ${
            mode === "llm"
              ? "border-[hsl(164_30%_72%)] bg-[hsl(156_30%_94%)]"
              : "border-[hsl(36_30%_72%)] bg-[hsl(40_40%_95%)]"
          }`}
        >
          {notice}
        </div>
      ) : null}
      {draftChanged ? (
        <p className="text-sm text-[hsl(32_70%_32%)]">口述稿已经改过，这篇成文可能对不上。可以重新生成。</p>
      ) : null}
      <div className="grid gap-2">
        <label htmlFor="note-title" className="text-sm font-medium">
          标题
        </label>
        <Input id="note-title" value={title} onChange={(event) => onTitle(event.target.value)} />
      </div>
      <Textarea
        value={article}
        onChange={(event) => onArticle(event.target.value)}
        className="min-h-[340px] font-serif text-lg leading-8"
        aria-label="成文"
      />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">{countChars(article)} 字</p>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={onBack} disabled={busy}>
            返回整理
          </Button>
          <Button variant="outline" onClick={onLocal} disabled={busy}>
            只做本地整理
          </Button>
          <Button variant="outline" onClick={onRegenerate} disabled={busy}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            重新生成
          </Button>
          <Button variant="pine" onClick={onSave} disabled={busy || !article.trim()}>
            保存到 Obsidian
          </Button>
        </div>
      </div>
      {error ? <p className="text-sm leading-6 text-primary">{error}</p> : null}
    </section>
  );
}
