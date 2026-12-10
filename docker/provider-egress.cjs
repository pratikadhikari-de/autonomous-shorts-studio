// Credential-free, read-only transport check. No completions or model requests.
const https = require("node:https");
const endpoints = Object.freeze({
  groq: "https://api.groq.com/openai/v1/models",
  openrouter: "https://openrouter.ai/api/v1/models",
  nvidia: "https://integrate.api.nvidia.com/v1/models",
  zai: "https://api.z.ai/api/paas/v4/models",
  gemini: "https://generativelanguage.googleapis.com/v1beta/models",
  vercel: "https://ai-gateway.vercel.sh/v1/models",
  cloudflare: "https://api.cloudflare.com/client/v4/user/tokens/verify",
});

function classify(error) {
  const causeCode = error?.cause?.code;
  const code = (typeof causeCode === "string" && causeCode) || error?.code || error?.name || "UNKNOWN";
  if (["EAI_AGAIN", "ENOTFOUND"].includes(code)) return "DNS_FAILURE";
  if (["ETIMEDOUT", "ABORT_ERR", "AbortError", "TimeoutError", "UND_ERR_CONNECT_TIMEOUT"].includes(code))
    return "TIMEOUT";
  if (["ENETUNREACH", "EHOSTUNREACH", "ECONNREFUSED", "ECONNRESET"].includes(code))
    return "NETWORK_FAILURE";
  if (/CERT|TLS|SSL|SELF_SIGNED|VERIFY_LEAF/.test(code)) return "TLS_FAILURE";
  return "TRANSPORT_FAILURE";
}

// Do not send Authorization, follow redirects, inspect response bodies or log headers.
function requestStatus(url) {
  return new Promise((resolve, reject) => {
    const req = https.get(url, {
      headers: {Accept: "application/json"},
      signal: AbortSignal.timeout(12000),
      rejectUnauthorized: true,
    }, res => {
      resolve(res.statusCode);
      res.destroy();
    });
    req.on("error", reject);
  });
}

async function probe(provider, transport = requestStatus) {
  if (!Object.hasOwn(endpoints, provider)) throw new Error("Unknown provider");
  const started = Date.now();
  try {
    const http = await transport(endpoints[provider]);
    if (!Number.isInteger(http) || http < 100 || http > 599) throw new Error("Invalid HTTP status");
    return {provider, status: "HTTP_REACHED", http, elapsed_ms: Date.now() - started};
  } catch (error) {
    return {provider, status: classify(error), elapsed_ms: Date.now() - started};
  }
}

async function check(providers = Object.keys(endpoints), transport = requestStatus) {
  const results = await Promise.all(providers.map(p => probe(p, transport)));
  const reachable = results.filter(r => r.status === "HTTP_REACHED").length;
  return {status: reachable === results.length ? "REACHABLE" : reachable ? "PARTIAL" : "BLOCKED",
    reachable, checked: results.length, results,
    note: "HTTP responses, including 401/403/429, prove transport only. Keys, quota and model access remain untested."};
}

module.exports = {endpoints, classify, probe, check};
if (require.main === module || (process.argv[1] === "-" && module.id === "[stdin]")) {
  const providers = process.argv.slice(2);
  check(providers.length ? providers : undefined).then(result => {
    console.log(JSON.stringify(result, null, 2));
    process.exitCode = result.reachable ? 0 : 1;
  }).catch(() => {
    console.error("Use an official provider ID: " + Object.keys(endpoints).join(", "));
    process.exitCode = 2;
  });
}
