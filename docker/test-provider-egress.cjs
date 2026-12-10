const {test} = require("node:test");
const assert = require("node:assert/strict");
const {check, probe, classify} = require("./provider-egress.cjs");

test("HTTP errors are transport success, not credential verification", async () => {
  for (const status of [200, 401, 403, 404, 429, 503]) {
    const result = await probe("groq", async url => {
      assert.equal(url, "https://api.groq.com/openai/v1/models");
      return status;
    });
    assert.equal(result.status, "HTTP_REACHED");
    assert.equal(result.http, status);
  }
});
test("distinguish DNS, timeout, network and TLS failures without leaking messages", async () => {
  for (const [code, expected] of [["ENOTFOUND","DNS_FAILURE"],["ETIMEDOUT","TIMEOUT"],
    ["ECONNREFUSED","NETWORK_FAILURE"],["CERT_HAS_EXPIRED","TLS_FAILURE"]]) {
    assert.equal(classify({cause:{code}}), expected);
    const result = await probe("groq", async () => { throw Object.assign(new Error("secret"), {code}); });
    assert.equal(result.status, expected);
    assert.ok(!JSON.stringify(result).includes("secret"));
  }
});
test("all blocked fails, mixed endpoints remain partial", async () => {
  const blocked = await check(["groq","openrouter"], async () => { throw {code:"ENETUNREACH"}; });
  assert.equal(blocked.status, "BLOCKED");
  assert.equal(blocked.reachable, 0);
  const partial = await check(["groq","openrouter"], async url => {
    if (url.includes("groq")) return 401;
    throw {code:"ETIMEDOUT"};
  });
  assert.equal(partial.status, "PARTIAL");
  assert.equal(partial.reachable, 1);
});
test("recognize Node's abort error with a DOMException timeout cause", () => {
  const cause = new DOMException("request deadline", "TimeoutError");
  const error = Object.assign(new Error("request aborted", {cause}), {code: "ABORT_ERR"});
  assert.equal(classify(error), "TIMEOUT");
});
test("reject arbitrary provider URL before transport", async () => {
  await assert.rejects(probe("https://example.com", async () => assert.fail("unexpected request")));
});

test("stdin invocation used by docker exec actually runs the check", () => {
  const {spawnSync} = require("node:child_process");
  const {readFileSync} = require("node:fs");
  const result = spawnSync(process.execPath, ["-", "invalid-provider"], {
    input: readFileSync(require.resolve("./provider-egress.cjs")), encoding: "utf8", timeout: 5000,
  });
  assert.equal(result.status, 2);
  assert.match(result.stderr, /Use an official provider ID/);
});
