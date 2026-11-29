/** Fernet encrypt (G5, X10, SD4). One job: make tokens that db/vault.py can read. Write-only: no decrypt here. */
import { createCipheriv, createHmac, randomBytes } from "node:crypto";

const b64u = (b: Buffer) => b.toString("base64").replace(/\+/g, "-").replace(/\//g, "_");

export function fernetEncrypt(plaintext: string, masterKey: string, now = Date.now(), iv = randomBytes(16)): string {
  const key = Buffer.from(masterKey.replace(/-/g, "+").replace(/_/g, "/"), "base64");
  if (key.length !== 32) throw new Error("FERNET_MASTER_KEY is not a valid Fernet key");
  if (!plaintext) throw new Error("plaintext must be a non-empty string");
  const cipher = createCipheriv("aes-128-cbc", key.subarray(16), iv);
  const body = Buffer.concat([cipher.update(plaintext, "utf8"), cipher.final()]);
  const stamp = Buffer.alloc(8);
  stamp.writeBigUInt64BE(BigInt(Math.floor(now / 1000)));
  const head = Buffer.concat([Buffer.from([0x80]), stamp, iv, body]);
  const mac = createHmac("sha256", key.subarray(0, 16)).update(head).digest();
  return b64u(Buffer.concat([head, mac]));
}
