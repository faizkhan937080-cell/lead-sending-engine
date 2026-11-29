/** Live mailbox login (G1-G4, SD4). One job: prove an app password works over SMTP 587 and IMAP 993 before saving. */
import { ImapFlow } from "imapflow";
import nodemailer from "nodemailer";

export const PROFILES: Record<string, [string, string]> = {
  gmail: ["smtp.gmail.com", "imap.gmail.com"],
  google_workspace: ["smtp.gmail.com", "imap.gmail.com"],
  zoho: ["smtp.zoho.com", "imap.zoho.com"],
  yahoo: ["smtp.mail.yahoo.com", "imap.mail.yahoo.com"],
};
export const MICROSOFT = ["outlook.com", "hotmail.com", "live.com", "msn.com", "office365.com"];
const TIMEOUT_MS = 10_000;

export type Login = { ok: boolean; code?: "SMTP_FAILED" | "IMAP_FAILED" | "UNSUPPORTED" };

async function smtp(host: string, user: string, pass: string): Promise<boolean> {
  const t = nodemailer.createTransport({ host, port: 587, secure: false, requireTLS: true, auth: { user, pass },
    connectionTimeout: TIMEOUT_MS, greetingTimeout: TIMEOUT_MS, socketTimeout: TIMEOUT_MS });
  try {
    await t.verify();
    return true;
  } catch {
    return false;
  } finally {
    t.close();
  }
}

async function imap(host: string, user: string, pass: string): Promise<boolean> {
  const client = new ImapFlow({ host, port: 993, secure: true, auth: { user, pass }, logger: false,
    socketTimeout: TIMEOUT_MS, greetingTimeout: TIMEOUT_MS, connectionTimeout: TIMEOUT_MS });
  try {
    await client.connect();
    return true;
  } catch {
    return false;
  } finally {
    await client.logout().catch(() => undefined);
  }
}

/** Both logins run at the same time; the password only lives in this call. */
export async function liveLogin(provider: string, email: string, password: string, probes = { smtp, imap }): Promise<Login> {
  const profile = PROFILES[provider];
  const domain = email.split("@")[1]?.toLowerCase() ?? "";
  if (!profile || MICROSOFT.includes(domain)) return { ok: false, code: "UNSUPPORTED" };
  const [okSmtp, okImap] = await Promise.all([probes.smtp(profile[0], email, password), probes.imap(profile[1], email, password)]);
  if (!okSmtp) return { ok: false, code: "SMTP_FAILED" };
  return okImap ? { ok: true } : { ok: false, code: "IMAP_FAILED" };
}
