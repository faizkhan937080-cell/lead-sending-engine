/** Password login (DS2b). One job: a single owner password -> signed 12h session cookie. Off unless both env values are set. */
import { scryptSync, timingSafeEqual } from "node:crypto";
import { jwtVerify, SignJWT } from "jose";

export const SESSION_COOKIE = "lse_session";
const TTL = "12h";

const secret = () => new TextEncoder().encode(process.env.DASHBOARD_SESSION_SECRET || "");
export const passwordLoginEnabled = (): boolean =>
  Boolean(process.env.DASHBOARD_PASSWORD_HASH) && (process.env.DASHBOARD_SESSION_SECRET || "").length >= 32;

/** Stored format: scrypt$<salt hex>$<hash hex>. */
export function checkPassword(password: string, stored = process.env.DASHBOARD_PASSWORD_HASH || ""): boolean {
  const [kind, salt, hash] = stored.split("$");
  if (kind !== "scrypt" || !salt || !hash || !password) return false;
  const want = Buffer.from(hash, "hex");
  const got = scryptSync(password, Buffer.from(salt, "hex"), want.length);
  return got.length === want.length && timingSafeEqual(got, want);
}

export async function issueSession(email: string): Promise<string> {
  return new SignJWT({ email }).setProtectedHeader({ alg: "HS256" }).setIssuedAt().setExpirationTime(TTL).sign(secret());
}

/** Returns the session email, or null when the cookie is missing, forged or expired. */
export async function sessionEmail(cookieHeader: string | null): Promise<string | null> {
  if (!passwordLoginEnabled() || !cookieHeader) return null;
  const raw = cookieHeader.split(";").map((p) => p.trim()).find((p) => p.startsWith(`${SESSION_COOKIE}=`));
  if (!raw) return null;
  try {
    const { payload } = await jwtVerify(raw.slice(SESSION_COOKIE.length + 1), secret(), { algorithms: ["HS256"] });
    return typeof payload.email === "string" && payload.email.includes("@") ? payload.email.toLowerCase() : null;
  } catch {
    return null;
  }
}
