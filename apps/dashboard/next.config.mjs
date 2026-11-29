import path from "node:path";

const headers = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "same-origin" },
  { key: "Cache-Control", value: "no-store" },
];

/** @type {import('next').NextConfig} */
export default {
  poweredByHeader: false,
  reactStrictMode: true,
  serverExternalPackages: ["pg", "imapflow", "nodemailer"],
  webpack(config) {
    // Explicit "@/" alias so the build never depends on tsconfig paths being picked up.
    config.resolve.alias["@"] = path.join(process.cwd(), "src");
    return config;
  },
  async headers() {
    return [{ source: "/:path*", headers }];
  },
};
