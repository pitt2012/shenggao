export function buildDraft(segments: { kept: boolean; text: string }[]) {
  return segments
    .filter((segment) => segment.kept)
    .map((segment) => segment.text.trim())
    .filter(Boolean)
    .join("\n");
}

export function countChars(text: string) {
  return text.replace(/\s/g, "").length;
}

export function formatElapsed(totalSeconds: number) {
  const whole = Math.max(0, Math.floor(totalSeconds));
  const minutes = Math.floor(whole / 60);
  const seconds = whole % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

export function formatSpan(start: number, end: number) {
  const clock = (value: number) => {
    const whole = Math.max(0, Math.round(value));
    const minutes = Math.floor(whole / 60);
    const seconds = whole % 60;
    return `${minutes}:${seconds.toString().padStart(2, "0")}`;
  };
  return `${clock(start)}–${clock(end)}`;
}
