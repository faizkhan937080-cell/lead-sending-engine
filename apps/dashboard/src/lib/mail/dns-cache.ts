/** DNS summary per sender domain (SD14). One job: cache checkDomain for 10 minutes so a page load costs no repeat lookups. */
import { checkDomain, type Check } from "./dns-check";

const TTL_MS = 10 * 60_000;
const cache = new Map<string, { at: number; checks: Check[] }>();

export async function dnsFor(domains: string[], now = Date.now()): Promise<Record<string, Check[]>> {
  const out: Record<string, Check[]> = {};
  await Promise.all([...new Set(domains)].filter((d) => d && d !== "gmail.com").slice(0, 10).map(async (d) => {
    const hit = cache.get(d);
    if (hit && now - hit.at < TTL_MS) return void (out[d] = hit.checks);
    const checks = await checkDomain(d);
    cache.set(d, { at: now, checks });
    out[d] = checks;
  }));
  return out;
}
