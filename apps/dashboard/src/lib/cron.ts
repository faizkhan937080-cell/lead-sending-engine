/** Next scheduled run (PR #26). One job: read a 5-field GitHub cron line (UTC) and say when it fires next. */
function field(spec: string, min: number, max: number): Set<number> {
  const out = new Set<number>();
  for (const part of spec.split(",")) {
    const [range, step] = part.split("/");
    const [a, b] = range === "*" ? [min, max] : range.includes("-") ? range.split("-").map(Number) : [Number(range), step ? max : Number(range)];
    for (let v = a; v <= b; v += step ? Number(step) : 1) out.add(v);
  }
  return out;
}

export function nextRun(cron: string, from: Date): Date | null {
  const f = cron.trim().split(/\s+/);
  if (f.length !== 5) return null;
  const [mi, ho, dom, mo, dow] = [field(f[0], 0, 59), field(f[1], 0, 23), field(f[2], 1, 31), field(f[3], 1, 12), field(f[4], 0, 6)];
  const t = new Date(from.getTime());
  t.setUTCSeconds(0, 0);
  t.setUTCMinutes(t.getUTCMinutes() + 1);
  for (let i = 0; i < 60 * 24 * 62; i++, t.setUTCMinutes(t.getUTCMinutes() + 1)) {
    const dayOk = f[2] !== "*" && f[4] !== "*" ? dom.has(t.getUTCDate()) || dow.has(t.getUTCDay()) : dom.has(t.getUTCDate()) && dow.has(t.getUTCDay());
    if (mi.has(t.getUTCMinutes()) && ho.has(t.getUTCHours()) && mo.has(t.getUTCMonth() + 1) && dayOk) return new Date(t.getTime());
  }
  return null;
}

/** Soonest next run over several cron lines (a workflow can have more than one). */
export function nextOf(crons: string[], from: Date): Date | null {
  const all = crons.map((c) => nextRun(c, from)).filter((d): d is Date => d !== null);
  return all.length ? new Date(Math.min(...all.map((d) => d.getTime()))) : null;
}
