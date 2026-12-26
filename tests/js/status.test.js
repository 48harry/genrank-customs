import assert from "node:assert/strict";
import { test } from "node:test";
import { fetchStatus, notice } from "../../static/status.js";

const NOW = Date.parse("2026-12-27T03:00:00Z");
const fresh = { week_start: "2026-11-29", checked_at: "2026-12-27T01:17:32Z", ok: true };
const tell = (result) => notice(result, "2026-11-29", NOW);

test("확인이 끝났고 새 측정이 없으면 확인한 때를 적고 누를 것은 없다", () => {
  assert.deepEqual(tell(fresh), {
    text: "12월 27일 10:17에 확인한 가장 새 측정이다.",
    action: null,
  });
});

test("늦어지면 기다리지 않아도 된다고 알린다", () => {
  const { text, action } = tell("slow");
  assert.match(text, /늦어지고 있다/);
  assert.match(text, /바로 쓸 수 있다/);
  assert.equal(action, null);
});

test("확인하지 못하면 지금 보이는 기록의 날짜와 다시 확인하는 단추를 준다", () => {
  const { text, action } = tell("failed");
  assert.match(text, /확인하지 못했다/);
  assert.match(text, /2026-11-29/);
  assert.equal(action, "retry");
});

test("인터넷이 끊겼으면 끊겼다고 알린다", () => {
  const { text, action } = tell("offline");
  assert.match(text, /인터넷이 끊겨/);
  assert.equal(action, "retry");
});

test("GenRank가 답하지 않은 날에는 언제 실패했고 무엇을 보여 주는지 적는다", () => {
  const { text } = tell({ ...fresh, ok: false });
  assert.match(text, /12월 27일 10:17에 GenRank\.com이 답하지 않아/);
  assert.match(text, /2026-11-29/);
});

test("하루에 한 번 하는 확인이 이틀 넘게 멈췄으면 알린다", () => {
  const { text } = tell({ ...fresh, checked_at: "2026-12-24T01:17:32Z" });
  assert.match(text, /12월 24일 10:17 뒤로/);
  assert.match(text, /2026-11-29/);
});

test("열어 둔 화면보다 새 기록이 나왔으면 새로 열게 한다", () => {
  const { text, action } = tell({ ...fresh, week_start: "2027-01-01" });
  assert.match(text, /2027-01-01/);
  assert.equal(action, "reload");
});

test("확인한 적이 없는 사이트는 저장된 기록이라고만 적는다", () => {
  const { text, action } = tell({ ...fresh, checked_at: null });
  assert.match(text, /저장된 2026-11-29 기록/);
  assert.equal(action, null);
});

const reply = (body, ok = true) => ({ ok, json: async () => body });
const later = (ms, value) => new Promise((done) => setTimeout(done, ms, value));

test("받은 상태를 그대로 돌려준다", async () => {
  const asked = [];
  const fetcher = async (url, options) => {
    asked.push([url, options.cache]);
    return reply(fresh);
  };
  assert.deepEqual(await fetchStatus("status.json", { fetcher }), fresh);
  // 브라우저에 남은 옛 상태를 읽으면 늘 새것으로 보인다.
  assert.deepEqual(asked, [["status.json", "no-store"]]);
});

test("늦으면 먼저 알리고, 오면 결과를 돌려준다", async () => {
  let slow = 0;
  const fetcher = () => later(40, reply(fresh));
  const result = await fetchStatus("s", { fetcher, slowAfter: 10, limit: 500, onSlow: () => (slow += 1) });
  assert.deepEqual(result, fresh);
  assert.equal(slow, 1);
});

test("빨리 오면 늦다고 알리지 않는다", async () => {
  let slow = 0;
  await fetchStatus("s", { fetcher: async () => reply(fresh), slowAfter: 10, onSlow: () => (slow += 1) });
  await later(30);
  assert.equal(slow, 0);
});

test("너무 늦거나, 서버 오류거나, 내용이 이상하면 실패다", async () => {
  const never = (url, { signal }) =>
    new Promise((_, fail) => signal.addEventListener("abort", () => fail(signal.reason)));
  assert.equal(await fetchStatus("s", { fetcher: never, slowAfter: 5, limit: 20 }), "failed");
  assert.equal(await fetchStatus("s", { fetcher: async () => reply(fresh, false) }), "failed");
  assert.equal(await fetchStatus("s", { fetcher: async () => reply({}) }), "failed");
  assert.equal(
    await fetchStatus("s", {
      fetcher: async () => {
        throw new TypeError("network");
      },
    }),
    "failed",
  );
});
