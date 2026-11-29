/** L1 DNS check (SD4, DS3). One job: SPF, DKIM, DMARC and Spamhaus DBL for a sender domain. Mirrors safety/preflight.py. */
import { Resolver } from "node:dns/promises";

export type Status = "OK" | "FAIL" | "UNKNOWN";
export type Check = { name: string; status: Status; detail?: string };
export type Dns = Pick<Resolver, "resolveTxt" | "resolve4">;

export const DKIM_SELECTORS = ["google", "default", "selector1", "selector2", "k1", "s1", "mail"];
const missing = (err: unknown) => ["ENOTFOUND", "ENODATA"].includes((err as { code?: string })?.code ?? "");

async function txt(dns: Dns, name: string): Promise<string[] | null> {
  try {
    return (await dns.resolveTxt(name)).map((parts) => parts.join(""));
  } catch (err) {
    if (missing(err)) return [];
    return null;
  }
}

async function record(dns: Dns, label: string, name: string, prefix: string): Promise<Check> {
  const found = await txt(dns, name);
  if (found === null) return { name: label, status: "UNKNOWN", detail: "lookup failed" };
  return found.some((v) => v.toLowerCase().startsWith(prefix))
    ? { name: label, status: "OK" }
    : { name: label, status: "FAIL", detail: "record missing" };
}

async function dkim(dns: Dns, domain: string): Promise<Check> {
  let unknown = false;
  for (const sel of DKIM_SELECTORS) {
    const found = await txt(dns, `${sel}._domainkey.${domain}`);
    if (found === null) unknown = true;
    else if (found.some((v) => v.toLowerCase().includes("v=dkim1") || v.includes("p="))) return { name: "dkim", status: "OK" };
  }
  return unknown ? { name: "dkim", status: "UNKNOWN", detail: "lookup failed" } : { name: "dkim", status: "FAIL", detail: "no selector found" };
}

async function spamhaus(dns: Dns, domain: string): Promise<Check> {
  try {
    const hits = await dns.resolve4(`${domain}.dbl.spamhaus.org`);
    if (hits.some((ip) => ip.startsWith("127.255.255."))) return { name: "spamhaus_dbl", status: "UNKNOWN", detail: "resolver refused" };
    return { name: "spamhaus_dbl", status: "FAIL", detail: "domain is listed" };
  } catch (err) {
    return missing(err) ? { name: "spamhaus_dbl", status: "OK" } : { name: "spamhaus_dbl", status: "UNKNOWN", detail: "lookup failed" };
  }
}

export async function checkDomain(domain: string, dns: Dns = new Resolver({ timeout: 3000, tries: 1 })): Promise<Check[]> {
  return Promise.all([record(dns, "spf", domain, "v=spf1"), dkim(dns, domain), record(dns, "dmarc", `_dmarc.${domain}`, "v=dmarc1"), spamhaus(dns, domain)]);
}

/** A check we cannot verify counts as not passed, except Spamhaus (public resolvers are often refused). */
export const dnsPassed = (checks: Check[]): boolean =>
  checks.every((c) => c.status === "OK" || (c.name === "spamhaus_dbl" && c.status === "UNKNOWN"));
