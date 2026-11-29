import { spawnSync } from "node:child_process";
import { describe, expect, it } from "vitest";
import { fernetEncrypt } from "../src/lib/crypto/fernet";
import { toUsd } from "../src/lib/services/crm";

const KEY = Buffer.alloc(32, 9).toString("base64url") + "=";
const PY = process.env.PYTHON_BIN || "python3";

describe("SD4 Fernet interop with db/vault.py", () => {
  it("makes a token the Python vault decrypts", () => {
    const token = fernetEncrypt("app pass word 123", KEY);
    expect(token.startsWith("gAAAAA")).toBe(true);
    const run = spawnSync(PY, ["-c", "import sys; from cryptography.fernet import Fernet; print(Fernet(sys.argv[1]).decrypt(sys.argv[2].encode()).decode())", KEY, token], { encoding: "utf8" });
    if (run.status !== 0 && /No module named/.test(run.stderr)) return; // python without `cryptography`: interop checked in CI
    expect(run.stdout.trim()).toBe("app pass word 123");
  });
  it("rejects a bad key and empty text", () => {
    expect(() => fernetEncrypt("x", "short")).toThrow();
    expect(() => fernetEncrypt("", KEY)).toThrow();
  });
});

describe("C2 deal value", () => { it("converts rupees once and leaves dollars alone", () => { expect(toUsd(8500, "INR", 85)).toBe(100); expect(toUsd(100, "USD")).toBe(100); }); });
