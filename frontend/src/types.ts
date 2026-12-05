export type Phase = "record" | "review" | "write" | "done";

export type Settings = {
  vault_path: string;
  vault_subdir: string;
  include_transcript: boolean;
  include_segments: boolean;
  stt_backend: "auto" | "mlx" | "faster-whisper";
  stt_model: string;
  stt_language: "zh" | "en" | "auto";
  llm_base_url: string;
  llm_model: string;
  llm_api_key_set: boolean;
  llm_api_key_hint: string;
  resolved_backend: string;
  resolved_model: string;
  mlx_available: boolean;
  faster_available: boolean;
  engine_error: string;
};

export type Health = {
  ok: boolean;
  mlx_available: boolean;
  faster_available: boolean;
  backend: string;
  model: string;
  engine_error: string;
};

export type Segment = {
  id: string;
  start: number;
  end: number;
  text: string;
  suggestDrop: boolean;
  reason: string;
  kept: boolean;
};

export type ServerSegment = {
  id: string;
  start: number;
  end: number;
  text: string;
  suggest_drop: boolean;
  reason: string;
};

export type ComposeResult = {
  title: string;
  article: string;
  mode: "local" | "llm";
  notice: string;
};

export type VaultCheck = {
  ok: boolean;
  message: string;
  warning: string;
  path: string;
};
