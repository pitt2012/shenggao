import type { ComposeResult, Health, Segment, ServerSegment, Settings, VaultCheck } from "@/types";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  const text = await response.text();
  const data = text ? (JSON.parse(text) as { detail?: string }) : {};
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : "请求没有完成。";
    throw new ApiError(response.status, detail);
  }
  return data as T;
}

export function getHealth() {
  return request<Health>("/api/health");
}

export function getSettings() {
  return request<Settings>("/api/settings");
}

export function updateSettings(body: Record<string, unknown>) {
  return request<Settings>("/api/settings", { method: "PUT", body: JSON.stringify(body) });
}

export function checkVault(path: string, subdir: string) {
  return request<VaultCheck>("/api/vault/check", {
    method: "POST",
    body: JSON.stringify({ path, subdir }),
  });
}

export function pickVault() {
  return request<{ path: string; cancelled: boolean }>("/api/vault/pick", { method: "POST" });
}

export function warmupModel() {
  return request<{ ok: boolean; backend: string; model: string; cached: boolean }>("/api/models/warmup", {
    method: "POST",
  });
}

export function composeDraft(draft: string, mode: "auto" | "local") {
  return request<ComposeResult>("/api/compose", {
    method: "POST",
    body: JSON.stringify({ draft, mode }),
  });
}

export function saveNote(body: {
  title: string;
  article: string;
  draft: string;
  sessionId: string;
  segments: Segment[];
}) {
  return request<{ path: string; filename: string; audio_filename: string }>("/api/notes", {
    method: "POST",
    body: JSON.stringify({
      title: body.title,
      article: body.article,
      draft: body.draft,
      session_id: body.sessionId,
      segments: body.segments.map((segment) => ({
        start: segment.start,
        end: segment.end,
        text: segment.text,
        kept: segment.kept,
      })),
    }),
  });
}

export function revealNote(path: string) {
  return request<{ ok: boolean }>("/api/notes/reveal", {
    method: "POST",
    body: JSON.stringify({ path }),
  });
}

export function adoptSegment(raw: ServerSegment): Segment {
  return {
    id: raw.id,
    start: raw.start,
    end: raw.end,
    text: raw.text,
    suggestDrop: raw.suggest_drop,
    reason: raw.reason,
    kept: true,
  };
}
