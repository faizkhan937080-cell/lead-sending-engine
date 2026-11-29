/** /api/login (DS2b). POST a password form -> session cookie. Same-origin only, slow on purpose, never logs the password. */
import { NextResponse } from "next/server";
import { assertSameOrigin, COOKIE_OPTIONS } from "@/lib/auth/csrf";
import { checkPassword, issueSession, passwordLoginEnabled, SESSION_COOKIE } from "@/lib/auth/password-login";
import { isProduction } from "@/lib/env";

export const dynamic = "force-dynamic";
const back = (req: Request, q = "") => NextResponse.redirect(new URL(`/${q}`, req.url), 303);

export async function POST(req: Request) {
  try {
    assertSameOrigin(req.headers);
  } catch {
    return new NextResponse(null, { status: 403 });
  }
  const email = (process.env.DASHBOARD_ADMIN_EMAIL || "").trim().toLowerCase();
  const password = String((await req.formData()).get("password") || "");
  await new Promise((r) => setTimeout(r, 700));
  if (!passwordLoginEnabled() || !email || !checkPassword(password)) return back(req, "?login=failed");
  const res = back(req);
  res.cookies.set(SESSION_COOKIE, await issueSession(email), { ...COOKIE_OPTIONS(isProduction()), maxAge: 43200 });
  return res;
}
