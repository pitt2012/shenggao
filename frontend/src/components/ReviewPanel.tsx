import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { buildDraft, countChars, formatSpan } from "@/lib/draft";
import type { Segment } from "@/types";

export function ReviewPanel({
  segments,
  onChange,
  onCompose,
  onRerecord,
}: {
  segments: Segment[];
  onChange: (segments: Segment[]) => void;
  onCompose: () => void;
  onRerecord: () => void;
}) {
  const draft = buildDraft(segments);
  const suggestions = segments.filter((segment) => segment.kept && segment.suggestDrop).length;

  function patch(id: string, next: Partial<Segment>) {
    onChange(segments.map((segment) => (segment.id === id ? { ...segment, ...next } : segment)));
  }

  function dropSuggestions() {
    onChange(segments.map((segment) => (segment.suggestDrop ? { ...segment, kept: false } : segment)));
  }

  function mergeUp(id: string) {
    const index = segments.findIndex((segment) => segment.id === id);
    if (index <= 0) return;
    const previous = segments[index - 1];
    const current = segments[index];
    const left = previous.text.trim();
    const right = current.text.trim();
    const text = !left ? right : !right ? left : `${/[。！？!?…]$/.test(left) ? left : `${left}。`}${right}`;
    const merged: Segment = {
      ...previous,
      end: current.end,
      text,
      suggestDrop: previous.suggestDrop && current.suggestDrop,
      reason: previous.suggestDrop && current.suggestDrop ? previous.reason : "",
      kept: previous.kept || current.kept,
    };
    onChange([...segments.slice(0, index - 1), merged, ...segments.slice(index + 1)]);
  }

  return (
    <section className="grid gap-6">
      <header className="grid gap-2">
        <h1 className="font-serif text-4xl font-semibold tracking-tight">去掉用不上的</h1>
        <p className="max-w-xl text-base leading-7 text-muted-foreground">
          标了「建议删去」的是空白、口头禅或太短的片段。不点就不会删。文字可以直接改。
        </p>
      </header>

      {segments.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border bg-card px-5 py-10 text-center">
          <p className="font-serif text-xl">这次没有听到可以写下的话。</p>
          <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-muted-foreground">
            靠近一点，或在系统设置里确认输入设备，然后再录一次。
          </p>
          <Button className="mt-5" variant="pine" onClick={onRerecord}>
            返回录音
          </Button>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" onClick={dropSuggestions} disabled={suggestions === 0}>
              删去建议的 {suggestions} 段
            </Button>
            <Button variant="ghost" onClick={() => onChange(segments.map((segment) => ({ ...segment, kept: true })))}>
              全部保留
            </Button>
            <span className="text-sm text-muted-foreground">
              保留 {segments.filter((segment) => segment.kept).length} 段 · {countChars(draft)} 字
            </span>
          </div>
          <div className="grid gap-3">
            {segments.map((segment, index) => (
              <article
                key={segment.id}
                className={`rounded-xl border bg-card px-4 py-3 shadow-sm ${
                  segment.suggestDrop && segment.kept ? "border-[hsl(36_45%_62%)]" : "border-border"
                } ${segment.kept ? "" : "opacity-55"}`}
              >
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                    <span className="tabular-nums">{formatSpan(segment.start, segment.end)}</span>
                    {segment.suggestDrop && segment.kept ? (
                      <span className="rounded-full bg-[hsl(36_55%_90%)] px-2 py-0.5 text-[hsl(28_45%_28%)]">
                        建议删去{segment.reason ? ` · ${segment.reason}` : ""}
                      </span>
                    ) : null}
                    {!segment.kept ? <span>已删去，仍可恢复</span> : null}
                  </div>
                  <div className="flex gap-1">
                    <Button size="sm" variant="ghost" onClick={() => mergeUp(segment.id)} disabled={index === 0}>
                      并入上一段
                    </Button>
                    <Button
                      size="sm"
                      variant={segment.kept ? "outline" : "secondary"}
                      onClick={() => patch(segment.id, { kept: !segment.kept })}
                    >
                      {segment.kept ? "删去" : "保留"}
                    </Button>
                  </div>
                </div>
                <Textarea
                  value={segment.text}
                  className="min-h-20 border-0 bg-transparent px-0 font-serif text-lg leading-8 shadow-none focus-visible:ring-0"
                  onChange={(event) =>
                    patch(segment.id, { text: event.target.value, suggestDrop: false, reason: "" })
                  }
                />
              </article>
            ))}
          </div>
          <div className="sticky bottom-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card/95 px-4 py-3 shadow-lg backdrop-blur">
            <p className="text-sm text-muted-foreground">成稿预览会只用你保留下来的字。</p>
            <div className="flex gap-2">
              <Button variant="ghost" onClick={onRerecord}>
                重新录
              </Button>
              <Button variant="pine" onClick={onCompose} disabled={!draft.trim()}>
                生成成文
              </Button>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
