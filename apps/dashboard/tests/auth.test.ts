import { generateKeyPair, SignJWT, exportJWK, createLocalJWKSet } from "jose";
import { describe, expect, it, afterEach } from "vitest";
import { decideAccess } from "../src/lib/auth/admin-lock";
import { AuthError, verifyAccessJwt } from "../src/lib/auth/cf-jwt";
import { assertSameOrigin } from "../src/lib/auth/csrf";
import { devBypassEmail } from "../src/lib/env";

const cfg = { team: "lab.cloudflareaccess.com", aud: "aud-123" };
const mint = async (over: { aud?: string; iss?: string; exp?: string; email?: string | null; alg?: string } = {}) => {
  const { publicKey, privateKey } = await generateKeyPair("RS256");
  const jwk = { ...(await exportJWK(publicKey)), kid: "k1", alg: "RS256", use: "sig" };
  const jwt = new SignJWT(over.email === null ? {} : { email: over.email ?? "Owner@Example.com" })
    .setProtectedHeader({ alg: "RS256", kid: "k1" }).setIssuer(over.iss ?? `https://${cfg.team}`)
    .setAudience(over.aud ?? cfg.aud).setIssuedAt().setExpirationTime(over.exp ?? "5m");
  return { token: await jwt.sign(privateKey), keys: createLocalJWKSet({ keys: [jwk] }) };
};

describe("DS2 Cloudflare Access JWT", () => {
  it("accepts a genuine token and lower-cases the email", async () => {
    const { token, keys } = await mint();
    expect(await verifyAccessJwt(token, cfg, keys)).toBe("owner@example.com");
  });
  it.each([
    ["wrong audience", { aud: "other" }], ["wrong issuer", { iss: "https://evil.example" }],
    ["expired", { exp: "-1m" }], ["no email", { email: null }],
  ])("rejects %s", async (_n, over) => {
    const { token, keys } = await mint(over);
    await expect(verifyAccessJwt(token, cfg, keys)).rejects.toBeInstanceOf(AuthError);
  });
  it("rejects a token signed by another key, a missing header and an unconfigured app", async () => {
    const a = await mint(), b = await mint();
    await expect(verifyAccessJwt(a.token, cfg, b.keys)).rejects.toMatchObject({ status: 401 });
    await expect(verifyAccessJwt(null, cfg, a.keys)).rejects.toMatchObject({ status: 401 });
    await expect(verifyAccessJwt(a.token, { team: "", aud: "" }, a.keys)).rejects.toMatchObject({ status: 401 });
    await expect(verifyAccessJwt(a.token.slice(0, -4) + "AAAA", cfg, a.keys)).rejects.toBeInstanceOf(AuthError);
  });
});

describe("DS2 dev bypass is strictly off in production", () => {
  const keep = { ...process.env };
  afterEach(() => { process.env = { ...keep }; });
  it("works only outside production and only when the flag is true", () => {
    const set = (env: string, flag?: string) => { (process.env as Record<string, string | undefined>).NODE_ENV = env; process.env.DASHBOARD_DEV_BYPASS = flag; };
    set("development", "true"); expect(devBypassEmail()).toBe("dev@example.com");
    set("development", "false"); expect(devBypassEmail()).toBeNull();
    set("production", "true"); expect(devBypassEmail()).toBeNull();
  });
});

describe("OS4 First-Login Admin Lock", () => {
  it("lets the first login claim, refuses strangers afterwards", () => {
    expect(decideAccess({ known: false, adminCount: 0, email: "a@x.com" })).toBe("CLAIM");
    expect(decideAccess({ known: false, adminCount: 1, email: "b@x.com" })).toBe("DENY");
    expect(decideAccess({ known: true, adminCount: 1, email: "a@x.com" })).toBe("EXISTING");
  });
  it("honours DASHBOARD_ADMIN_EMAIL for the first claim", () => {
    expect(decideAccess({ known: false, adminCount: 0, email: "b@x.com", allowed: "a@x.com" })).toBe("DENY");
    expect(decideAccess({ known: false, adminCount: 0, email: "a@x.com", allowed: "A@X.com" })).toBe("CLAIM");
  });
});

describe("CSRF", () => {
  const h = (o: Record<string, string>) => ({ get: (k: string) => o[k] ?? null });
  it("allows same-origin and refuses cross-site writes", () => {
    expect(() => assertSameOrigin(h({ "sec-fetch-site": "same-origin", origin: "https://send.itcodlab.com", host: "send.itcodlab.com" }))).not.toThrow();
    expect(() => assertSameOrigin(h({ "sec-fetch-site": "cross-site" }))).toThrow(AuthError);
    expect(() => assertSameOrigin(h({ origin: "https://evil.example", host: "send.itcodlab.com" }))).toThrow(AuthError);
    expect(() => assertSameOrigin(h({ origin: "not a url", host: "x" }))).toThrow(AuthError);
  });
});

import { scryptSync } from "node:crypto";
import { checkPassword, issueSession, sessionEmail, SESSION_COOKIE } from "../src/lib/auth/password-login";

describe("DS2b password login", () => {
  const salt = "aa".repeat(16);
  const stored = `scrypt$${salt}$${scryptSync("correct horse", Buffer.from(salt, "hex"), 32).toString("hex")}`;
  afterEach(() => { delete process.env.DASHBOARD_SESSION_SECRET; delete process.env.DASHBOARD_PASSWORD_HASH; });
  it("accepts only the right password", () => {
    expect(checkPassword("correct horse", stored)).toBe(true);
    expect(checkPassword("wrong", stored)).toBe(false);
    expect(checkPassword("", stored)).toBe(false);
    expect(checkPassword("x", "")).toBe(false);
  });
  it("round-trips a session, and rejects forged or disabled ones", async () => {
    process.env.DASHBOARD_PASSWORD_HASH = stored;
    process.env.DASHBOARD_SESSION_SECRET = "s".repeat(40);
    const token = await issueSession("Owner@Example.com");
    expect(await sessionEmail(`a=b; ${SESSION_COOKIE}=${token}`)).toBe("owner@example.com");
    expect(await sessionEmail(`${SESSION_COOKIE}=${token}x`)).toBeNull();
    expect(await sessionEmail(null)).toBeNull();
    process.env.DASHBOARD_SESSION_SECRET = "t".repeat(40);
    expect(await sessionEmail(`${SESSION_COOKIE}=${token}`)).toBeNull();
    delete process.env.DASHBOARD_PASSWORD_HASH;
    expect(await sessionEmail(`${SESSION_COOKIE}=${token}`)).toBeNull();
  });
});
