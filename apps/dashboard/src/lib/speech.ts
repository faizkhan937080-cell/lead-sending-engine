/** Copilot speech (PR #35). One job: strip markdown for clean audio, pick a voice language, play / stop with the free browser engine. */
export const speechSupported = () => typeof window !== "undefined" && "speechSynthesis" in window;

export function speakable(text: string): string {
  return text.replace(/```[\s\S]*?```/g, " ").replace(/https?:\/\/\S+/g, " ").replace(/`([^`]*)`/g, "$1").replace(/[*_#>~]+/g, "").replace(/^\s*[-•]\s+/gm, "").replace(/\s+/g, " ").trim();
}
export const voiceLang = (text: string): string => (/[ऀ-ॿ]/.test(text) ? "hi-IN" : "en-IN");

/** Plays one message; any earlier audio stops first. onEnd fires when it finishes, errors or is cancelled. */
export function play(text: string, onEnd: () => void): boolean {
  if (!speechSupported()) return false;
  const clean = speakable(text);
  window.speechSynthesis.cancel();
  if (!clean) return false;
  const u = new SpeechSynthesisUtterance(clean);
  u.lang = voiceLang(clean);
  const voices = window.speechSynthesis.getVoices();
  u.voice = voices.find((v) => v.lang === u.lang) ?? voices.find((v) => v.lang.startsWith(u.lang.slice(0, 2))) ?? null;
  u.onend = onEnd; u.onerror = onEnd;
  window.speechSynthesis.speak(u);
  return true;
}
export const stop = () => { if (speechSupported()) window.speechSynthesis.cancel(); };
