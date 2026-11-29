/** Cloudflare Access JWT check (DS2). One job: prove the Cf-Access-Jwt-Assertion header is genuine. */
import { createRemoteJWKSet, jwtVerify, type JWTVerifyGetKey } from "jose";
import { accessConfig } from "../env";

export class AuthError extends Error {
  constructor(readonly status: 401 | 403, message: string) {
    super(message);
  }
}

let remote: JWTVerifyGetKey | undefined;
const keysFor = (team: string): JWTVerifyGetKey =>
  (remote ??= createRemoteJWKSet(new URL(`https://${team}/cdn-cgi/access/certs`)));

/** Returns the lower-cased email inside a token signed by our Access team for our application. */
export async function verifyAccessJwt(
  token: string | null,
  cfg = accessConfig(),
  getKey?: JWTVerifyGetKey,
): Promise<string> {
  if (!token) throw new AuthError(401, "missing access token");
  if (!cfg.team || !cfg.aud) throw new AuthError(401, "access is not configured");
  try {
    const { payload } = await jwtVerify(token, getKey ?? keysFor(cfg.team), {
      issuer: `https://${cfg.team}`,
      audience: cfg.aud,
      algorithms: ["RS256"],
    });
    const email = typeof payload.email === "string" ? payload.email.trim().toLowerCase() : "";
    if (!email.includes("@")) throw new Error("no email");
    return email;
  } catch {
    throw new AuthError(401, "invalid access token");
  }
}
