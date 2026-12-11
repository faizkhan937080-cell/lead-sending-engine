// Free Cloudflare Worker cron dispatcher (PR #42). One job: start GitHub workflows on ref "main" on a reliable clock,
// so every run uses the latest merged code (no old-code loops) and GitHub's own skipped crons stop mattering.
// Secrets (Cloudflare dashboard -> Worker -> Settings -> Variables): GITHUB_TOKEN (fine-grained, this repo, Actions: write).
// Vars: GITHUB_REPO = "faizkhan937080-cell/lead-sending-engine". Nothing is logged except the workflow name and HTTP status.
const PLAN = {
  "*/30 * * * *": ["recovery_warmup.yml", "rollup_mirror.yml"], // PR #51: rollup every 30 min (risk sentinel alerts after 70 min)
  "*/15 * * * *": ["imap_watcher.yml"], // PR #45: dashboard heartbeat R5 goes red after 30 min without IMAP activity
  "30 15 * * *": ["health_digest.yml"], // 21:00 IST dead-man's switch
};

async function dispatch(env, file) {
  const res = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${file}/dispatches`, {
    method: "POST",
    headers: { authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: "application/vnd.github+json", "user-agent": "itcodlab-cron-dispatcher" },
    body: JSON.stringify({ ref: "main" }),
  });
  console.log(`${file} -> ${res.status}`);
  return res.status;
}

export default {
  async scheduled(event, env, ctx) {
    for (const file of PLAN[event.cron] ?? []) ctx.waitUntil(dispatch(env, file));
  },
  async fetch() {
    return new Response("cron dispatcher: scheduled only\n", { status: 200 });
  },
};
