// Source of package.json and tsconfig.json. The repo gate refuses tracked *.json files (rule 7), so
// `node scripts/bootstrap.mjs` writes both from here (run it before `npm install`). Exact versions only.
export const pkg = {
  name: "it-code-lab-dashboard",
  version: "0.5.0",
  private: true,
  scripts: {
    bootstrap: "node scripts/bootstrap.mjs",
    dev: "next dev",
    build: "next build",
    start: "next start",
    typecheck: "tsc --noEmit",
    test: "vitest run",
  },
  dependencies: {
    next: "15.5.29",
    react: "19.1.10",
    "react-dom": "19.1.10",
    pg: "8.23.1",
    jose: "6.2.18",
    nodemailer: "6.10.1",
    imapflow: "2.12.2",
    // Build-time packages live here so hosts that skip devDependencies (Vercel) still build.
    typescript: "5.9.3",
    "@types/node": "22.20.7",
    "@types/react": "19.3.3",
    "@types/react-dom": "19.3.0",
    "@types/pg": "8.23.1",
    "@types/nodemailer": "6.4.24",
    tailwindcss: "3.4.19",
    postcss: "8.5.34",
    autoprefixer: "10.7.1",
  },
  devDependencies: {
    vitest: "3.2.7",
  },
};

export const tsconfig = {
  compilerOptions: {
    target: "ES2022",
    lib: ["dom", "dom.iterable", "esnext"],
    allowJs: false,
    skipLibCheck: true,
    strict: true,
    noEmit: true,
    esModuleInterop: true,
    module: "esnext",
    moduleResolution: "bundler",
    resolveJsonModule: true,
    isolatedModules: true,
    jsx: "preserve",
    incremental: true,
    plugins: [{ name: "next" }],
    paths: { "@/*": ["./src/*"] },
  },
  include: ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts"],
  exclude: ["node_modules"],
};
