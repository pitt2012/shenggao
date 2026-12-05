import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { ApiError, checkVault, getSettings, pickVault, updateSettings, warmupModel } from "@/lib/api";
import type { Settings, VaultCheck } from "@/types";

const selectClass =
  "flex h-10 w-full rounded-md border border-input bg-card px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

export function SettingsDialog({
  open,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  const [form, setForm] = useState<Settings | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [error, setError] = useState("");
  const [vaultNote, setVaultNote] = useState<VaultCheck | null>(null);
  const [busy, setBusy] = useState("");

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setError("");
    setApiKey("");
    getSettings()
      .then((settings) => {
        if (!cancelled) setForm(settings);
      })
      .catch((reason: unknown) => {
        if (!cancelled) setError(reason instanceof Error ? reason.message : "读不到设置。");
      });
    return () => {
      cancelled = true;
    };
  }, [open]);

  async function inspect(path: string, subdir: string) {
    if (!path.trim()) {
      setVaultNote(null);
      return;
    }
    try {
      setVaultNote(await checkVault(path, subdir));
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "无法检查这个路径。";
      setVaultNote({ ok: false, message, warning: "", path });
    }
  }

  async function chooseFolder() {
    setBusy("pick");
    setError("");
    try {
      const chosen = await pickVault();
      if (!chosen.cancelled && chosen.path && form) {
        const next = { ...form, vault_path: chosen.path };
        setForm(next);
        await inspect(next.vault_path, next.vault_subdir);
      }
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "没有打开文件夹窗口。请直接粘贴路径。");
    } finally {
      setBusy("");
    }
  }

  async function save() {
    if (!form) return;
    setBusy("save");
    setError("");
    try {
      const payload: Record<string, unknown> = {
        vault_path: form.vault_path,
        vault_subdir: form.vault_subdir,
        include_transcript: form.include_transcript,
        include_segments: form.include_segments,
        stt_backend: form.stt_backend,
        stt_model: form.stt_model,
        stt_language: form.stt_language,
        llm_base_url: form.llm_base_url,
        llm_model: form.llm_model,
      };
      if (apiKey.trim()) payload.llm_api_key = apiKey.trim();
      const saved = await updateSettings(payload);
      setForm(saved);
      setApiKey("");
      onSaved();
      onOpenChange(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "没有保存。");
    } finally {
      setBusy("");
    }
  }

  async function clearKey() {
    setBusy("clear");
    try {
      const saved = await updateSettings({ clear_llm_api_key: true });
      setForm(saved);
      setApiKey("");
      onSaved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "没有清除密钥。");
    } finally {
      setBusy("");
    }
  }

  async function warm() {
    setBusy("warm");
    setError("");
    try {
      const result = await warmupModel();
      setError("");
      setForm((current) =>
        current ? { ...current, resolved_backend: result.backend, resolved_model: result.model, engine_error: "" } : current,
      );
      setVaultNote(null);
      setBusy("");
      setError(`模型已就绪：${result.backend} · ${result.model}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "模型没有准备好。");
      setBusy("");
    }
  }

  const mlx = form?.resolved_backend === "mlx" || form?.stt_backend === "mlx";

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>设置</DialogTitle>
          <DialogDescription>
            库路径和密钥保存在这台电脑的 ~/.shenggao/settings.json，不会写进笔记，也不会提交到任何仓库。
          </DialogDescription>
        </DialogHeader>
        {!form ? (
          <p className="text-sm text-muted-foreground">正在读取设置…</p>
        ) : (
          <div className="grid gap-5">
            <section className="grid gap-3">
              <div className="grid gap-2">
                <Label htmlFor="vault-path">Obsidian 库路径</Label>
                <div className="flex gap-2">
                  <Input
                    id="vault-path"
                    value={form.vault_path}
                    placeholder="/Users/你/Documents/笔记库"
                    onChange={(event) => setForm({ ...form, vault_path: event.target.value })}
                    onBlur={() => void inspect(form.vault_path, form.vault_subdir)}
                  />
                  <Button variant="outline" onClick={() => void chooseFolder()} disabled={busy === "pick"}>
                    {busy === "pick" ? "选择中…" : "选择…"}
                  </Button>
                </div>
                <p className="text-xs leading-5 text-muted-foreground">
                  选库的根目录，也就是能看到 .obsidian 文件夹的那一层。
                </p>
                {vaultNote ? (
                  <p className={`text-xs leading-5 ${vaultNote.ok && !vaultNote.warning ? "text-[hsl(164_42%_24%)]" : "text-[hsl(32_70%_32%)]"}`}>
                    {vaultNote.message}
                    {vaultNote.warning ? ` ${vaultNote.warning}` : ""}
                  </p>
                ) : null}
              </div>
              <div className="grid gap-2">
                <Label htmlFor="vault-subdir">子文件夹</Label>
                <Input
                  id="vault-subdir"
                  value={form.vault_subdir}
                  onChange={(event) => setForm({ ...form, vault_subdir: event.target.value })}
                  onBlur={() => void inspect(form.vault_path, form.vault_subdir)}
                />
              </div>
              <Toggle
                label="保存时附带口述稿"
                checked={form.include_transcript}
                onCheckedChange={(checked) => setForm({ ...form, include_transcript: checked })}
              />
              <Toggle
                label="保存时附带分段时间"
                checked={form.include_segments}
                onCheckedChange={(checked) => setForm({ ...form, include_segments: checked })}
              />
            </section>

            <section className="grid gap-3 border-t border-border pt-4">
              <h3 className="text-sm font-medium">本地转写</h3>
              <p className="text-xs leading-5 text-muted-foreground">
                {form.engine_error
                  ? form.engine_error
                  : `下次录音使用 ${form.resolved_backend || "尚未就绪"} · ${form.resolved_model || "默认模型"}。改完要重新开始一条录音才生效。`}
              </p>
              <div className="grid gap-2">
                <Label htmlFor="stt-backend">引擎</Label>
                <select
                  id="stt-backend"
                  className={selectClass}
                  value={form.stt_backend}
                  onChange={(event) =>
                    setForm({ ...form, stt_backend: event.target.value as Settings["stt_backend"] })
                  }
                >
                  <option value="auto">自动（Apple Silicon 用 MLX）</option>
                  <option value="mlx">Apple MLX</option>
                  <option value="faster-whisper">faster-whisper（CPU）</option>
                </select>
              </div>
              <div className="grid gap-2">
                <Label htmlFor="stt-language">语言</Label>
                <select
                  id="stt-language"
                  className={selectClass}
                  value={form.stt_language}
                  onChange={(event) =>
                    setForm({ ...form, stt_language: event.target.value as Settings["stt_language"] })
                  }
                >
                  <option value="zh">中文（可夹杂英文）</option>
                  <option value="auto">自动检测</option>
                  <option value="en">English</option>
                </select>
              </div>
              <div className="grid gap-2">
                <Label htmlFor="stt-model">模型</Label>
                <Input
                  id="stt-model"
                  value={form.stt_model}
                  placeholder={mlx ? "留空则用 mlx-community/whisper-large-v3-turbo-q4" : "留空则用 small"}
                  onChange={(event) => setForm({ ...form, stt_model: event.target.value })}
                />
                <p className="text-xs leading-5 text-muted-foreground">
                  MacBook Air 建议保持默认的 4-bit turbo（约 460MB）。内存 16GB 及以上可以改成
                  mlx-community/whisper-large-v3-turbo。CPU 引擎可填 small、medium 或 large-v3。
                </p>
              </div>
              <Button variant="outline" onClick={() => void warm()} disabled={Boolean(busy)}>
                {busy === "warm" ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                预先下载并加载模型
              </Button>
            </section>

            <section className="grid gap-3 border-t border-border pt-4">
              <h3 className="text-sm font-medium">成文模型（可选）</h3>
              <p className="text-xs leading-5 text-muted-foreground">
                不填密钥也能录音、整理和保存。填写之后，「生成成文」会把口述稿发到这个接口。本机 Ollama 可把地址设为
                http://127.0.0.1:11434/v1 ，模型名如 qwen2.5:7b，密钥随便填 ollama。
              </p>
              <div className="grid gap-2">
                <Label htmlFor="llm-url">接口地址</Label>
                <Input
                  id="llm-url"
                  value={form.llm_base_url}
                  onChange={(event) => setForm({ ...form, llm_base_url: event.target.value })}
                />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="llm-model">模型名</Label>
                <Input
                  id="llm-model"
                  value={form.llm_model}
                  onChange={(event) => setForm({ ...form, llm_model: event.target.value })}
                />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="llm-key">API Key</Label>
                <Input
                  id="llm-key"
                  type="password"
                  autoComplete="off"
                  value={apiKey}
                  placeholder={form.llm_api_key_set ? form.llm_api_key_hint : "留空表示不使用云端"}
                  onChange={(event) => setApiKey(event.target.value)}
                />
              </div>
              {form.llm_api_key_set ? (
                <Button variant="ghost" className="justify-start px-0" onClick={() => void clearKey()} disabled={Boolean(busy)}>
                  清除已保存的密钥
                </Button>
              ) : null}
            </section>

            {error ? (
              <p className={`text-sm leading-6 ${error.startsWith("模型已就绪") ? "text-[hsl(164_42%_24%)]" : "text-primary"}`}>
                {error}
              </p>
            ) : null}
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => onOpenChange(false)}>
                取消
              </Button>
              <Button variant="pine" onClick={() => void save()} disabled={busy === "save"}>
                {busy === "save" ? "保存中…" : "保存设置"}
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Toggle({
  label,
  checked,
  onCheckedChange,
}: {
  label: string;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-center justify-between gap-4 text-sm">
      <span>{label}</span>
      <Switch checked={checked} onCheckedChange={onCheckedChange} />
    </label>
  );
}
