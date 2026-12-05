import { useState } from "react";
import { Button } from "@/components/ui/button";

export function DonePanel({
  path,
  filename,
  notice,
  onAgain,
  onReveal,
}: {
  path: string;
  filename: string;
  notice?: string;
  onAgain: () => void;
  onReveal: () => void;
}) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(path);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <section className="grid gap-6">
      <header className="grid gap-2">
        <p className="text-sm text-[hsl(164_42%_26%)]">已写入 Obsidian</p>
        <h1 className="font-serif text-4xl font-semibold tracking-tight">{filename}</h1>
        <p className="max-w-xl text-base leading-7 text-muted-foreground">
          如果 Obsidian 正开着，这篇笔记应当马上出现在库里。
        </p>
      </header>
      {notice ? (
        <p className="rounded-lg border border-primary/30 bg-primary/5 px-4 py-3 text-sm leading-6">{notice}</p>
      ) : null}
      <div className="rounded-xl border border-border bg-card px-4 py-4">
        <p className="break-all font-mono text-sm leading-6">{path}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => void copy()}>
          {copied ? "已复制路径" : "复制路径"}
        </Button>
        <Button variant="outline" onClick={onReveal}>
          打开所在文件夹
        </Button>
        <Button variant="pine" onClick={onAgain}>
          再录一条
        </Button>
      </div>
    </section>
  );
}
