/** Voice choice (PR #36). One job: the saved voice style and speed, and the best natural browser voice (never the robotic David or Zira). */
export type VoiceStyle = "neerja" | "swara" | "aria";
export type VoicePrefs = { style: VoiceStyle; speed: number };
export const STYLES: Record<VoiceStyle, { label: string; neural: string; lang: string; names: string[] }> = {
  neerja: { label: "Indian English (Neerja)", neural: "en-IN-NeerjaNeural", lang: "en-IN", names: ["neerja", "online (natural)", "google", "heera", "samantha"] },
  swara: { label: "Hindi-Hinglish (Swara)", neural: "hi-IN-SwaraNeural", lang: "hi-IN", names: ["swara", "online (natural)", "google", "hemant", "lekha"] },
  aria: { label: "US Neutral (Aria)", neural: "en-US-AriaNeural", lang: "en-US", names: ["aria", "online (natural)", "google", "samantha", "jenny"] },
};
export const SPEEDS = [0.9, 1, 1.15] as const;
const KEY = "lse_voice_v1";
const ROBOTIC = /\b(david|zira|mark|hazel|george)\b/i;

export function loadPrefs(): VoicePrefs {
  try {
    const p = JSON.parse(window.localStorage.getItem(KEY) ?? "{}");
    return { style: p.style in STYLES ? p.style : "neerja", speed: (SPEEDS as readonly number[]).includes(p.speed) ? p.speed : 1 };
  } catch { return { style: "neerja", speed: 1 }; }
}
export function savePrefs(p: VoicePrefs): void { try { window.localStorage.setItem(KEY, JSON.stringify(p)); } catch { /* ignore */ } }

/** Rank: language match first, then the preferred names in order; robotic voices only as a last resort. */
export function pickVoice(voices: { name: string; lang: string }[], style: VoiceStyle, hindiText = false): { name: string; lang: string } | null {
  const want = hindiText ? STYLES.swara : STYLES[style];
  const score = (v: { name: string; lang: string }) => {
    const n = v.name.toLowerCase(); const i = want.names.findIndex((x) => n.includes(x));
    return (v.lang.replace("_", "-") === want.lang ? 100 : v.lang.startsWith(want.lang.slice(0, 2)) ? 50 : 0) + (i >= 0 ? 40 - i * 5 : 0) - (ROBOTIC.test(n) ? 60 : 0);
  };
  return [...voices].sort((a, b) => score(b) - score(a))[0] ?? null;
}
