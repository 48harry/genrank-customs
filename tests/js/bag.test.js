/** 가방 규칙 테스트. */
import assert from "node:assert/strict";
import test from "node:test";

import { changeCount, describe, formatBag, groupByVerdict, parseBag, textCode } from "../../static/bag.js";

const hit = { id: "dihydrocodeine", ja: "ジヒドロコデインリン酸塩", amount: "24mg" };
const data = {
  products: {
    "eve-a": { ja: "イブA錠", ko: "이브 A", verdict: "stop", hits: [], others: ["tylenol-a"] },
    "tylenol-a": { ja: "タイレノールA", ko: "타이레놀 A", verdict: "pass", hits: [], others: [] },
    "benza-l": { ja: "ベンザブロックL", ko: "벤자블록 L", verdict: "ask", hits: [hit], others: [] },
  },
  ingredients: [
    { id: "allylisopropylacetylurea", ko: "알릴이소프로필아세틸우레아", verdict: "stop" },
    { id: "dihydrocodeine", ko: "디히드로코데인", verdict: "ask" },
    { id: "codeine", ko: "코데인", verdict: "ask" },
  ],
};

test("주소로 바꿨다가 되돌리면 같은 가방이다", () => {
  const items = [
    { code: "eve-a", count: 2 },
    { code: "tylenol-a", count: 1 },
    { code: "t-dihydrocodeine-codeine", count: 1 },
    { code: "t-none", count: 3 },
  ];
  const hash = formatBag(items);
  assert.equal(hash, "#bag=eve-a_2.tylenol-a.t-dihydrocodeine-codeine.t-none_3");
  assert.deepEqual(parseBag(hash, data), { items, dropped: 0 });
});

test("빈 가방은 주소에 아무것도 남기지 않는다", () => {
  assert.equal(formatBag([]), "");
  for (const hash of ["", "#", "#bag=", "#medicines"]) {
    assert.deepEqual(parseBag(hash, data), { items: [], dropped: 0 });
  }
});

test("표에 없는 약과 모르는 성분은 빼고 몇 개인지 알려 준다", () => {
  const { items, dropped } = parseBag("#bag=gone.eve-a.t-morphine.toString.t-", data);
  assert.deepEqual(items, [{ code: "eve-a", count: 1 }]);
  assert.equal(dropped, 4);
});

test("잘못된 수량은 1에서 99 사이로 맞춘다", () => {
  const count = (part) => parseBag(`#bag=eve-a_${part}`, data).items[0].count;
  assert.deepEqual(["0", "-3", "abc", "", "1.5", "500", "07"].map(count), [1, 1, 1, 1, 1, 99, 7]);
});

test("같은 약이 두 번 나오면 수량을 더한다", () => {
  assert.deepEqual(parseBag("#bag=eve-a_2.eve-a", data).items, [{ code: "eve-a", count: 3 }]);
});

test("메신저가 바꿔 놓은 주소도 읽는다", () => {
  assert.deepEqual(parseBag("#bag%3Deve-a_2", data).items, [{ code: "eve-a", count: 2 }]);
  assert.deepEqual(parseBag("#bag=%E0%A4%A", data), { items: [], dropped: 1 });
});

test("수량을 바꾸고 0이 되면 뺀다", () => {
  const one = changeCount([], "eve-a", 1);
  assert.deepEqual(one, [{ code: "eve-a", count: 1 }]);
  assert.deepEqual(changeCount(one, "eve-a", 1), [{ code: "eve-a", count: 2 }]);
  assert.deepEqual(changeCount(one, "eve-a", -1), []);
  assert.deepEqual(changeCount([], "eve-a", -1), []);
  assert.deepEqual(changeCount([{ code: "eve-a", count: 99 }], "eve-a", 1), [{ code: "eve-a", count: 99 }]);
  assert.deepEqual(one, [{ code: "eve-a", count: 1 }]);
});

test("붙여 넣은 성분표는 가장 엄한 판정을 따른다", () => {
  const both = describe(textCode(["dihydrocodeine", "allylisopropylacetylurea"]), data);
  assert.equal(both.verdict, "stop");
  assert.deepEqual(both.hits.map((h) => h.id), ["dihydrocodeine", "allylisopropylacetylurea"]);
  assert.equal(describe(textCode(["codeine"]), data).verdict, "ask");
});

test("붙여 넣은 글자에서 못 찾으면 걸리는 성분이 없다고 하지 않는다", () => {
  assert.equal(textCode([]), "t-none");
  assert.equal(describe("t-none", data).verdict, "unknown");
});

test("판정별로 나누고 두고 올 약이 먼저 나온다", () => {
  const { items } = parseBag("#bag=tylenol-a.t-none.benza-l.eve-a_2", data);
  const groups = groupByVerdict(items, data);
  assert.deepEqual(groups.map((g) => g.verdict), ["stop", "ask", "unknown", "pass"]);
  assert.deepEqual(groups[0].entries.map((e) => [e.code, e.count]), [["eve-a", 2]]);
});
