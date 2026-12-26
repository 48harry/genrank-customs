import assert from "node:assert/strict";
import { test } from "node:test";
import { mergeBags, readSaved, sameBag, writeSaved } from "../../static/store.js";

/** 브라우저의 localStorage처럼 글자만 담는다. */
function phone() {
  const kept = new Map();
  return {
    getItem: (key) => kept.get(key) ?? null,
    setItem: (key, value) => void kept.set(key, String(value)),
    removeItem: (key) => void kept.delete(key),
    kept,
  };
}

const NOW = new Date("2026-12-26T09:00:00Z");
const table = { "eve-a": "stop", "tylenol-a": "pass", "pabron-gold-a": "ask" };
const verdictOf = (code) => table[code];
const eve = { code: "eve-a", count: 2 };
const tylenol = { code: "tylenol-a", count: 1 };

test("담은 약과 담은 때를 남기고 그대로 다시 읽는다", () => {
  const storage = phone();
  assert.equal(readSaved(verdictOf, storage), null);
  assert.equal(writeSaved([eve, tylenol], verdictOf, { now: NOW, storage }), true);
  assert.deepEqual(readSaved(verdictOf, storage), {
    items: [eve, tylenol],
    at: "2026-12-26T09:00:00.000Z",
    day: null,
    changes: [],
  });
});

test("가방을 비우면 휴대폰에서도 지운다", () => {
  const storage = phone();
  writeSaved([eve], verdictOf, { now: NOW, storage });
  writeSaved([], verdictOf, { now: NOW, storage });
  assert.equal(storage.kept.size, 0);
});

test("담은 뒤에 판정이 바뀐 약은 확인했다고 할 때까지 알려 준다", () => {
  const storage = phone();
  writeSaved([eve, tylenol], verdictOf, { now: NOW, storage });
  const later = (code) => (code === "tylenol-a" ? "ask" : table[code]);
  const change = [{ code: "tylenol-a", from: "pass", to: "ask" }];
  assert.deepEqual(readSaved(later, storage).changes, change);

  // 다른 약을 더 담는 것은 바뀐 판정을 확인한 것이 아니다.
  const more = [eve, tylenol, { code: "pabron-gold-a", count: 1 }];
  writeSaved(more, later, { now: NOW, storage });
  assert.deepEqual(readSaved(later, storage).changes, change);

  writeSaved(more, later, { now: NOW, storage, seenAll: true });
  assert.deepEqual(readSaved(later, storage).changes, []);
});

test("귀국하는 날은 약을 더 담아도 남는다", () => {
  const storage = phone();
  writeSaved([eve], verdictOf, { now: NOW, storage, day: "2026-12-30" });
  writeSaved([eve, tylenol], verdictOf, { now: NOW, storage });
  assert.equal(readSaved(verdictOf, storage).day, "2026-12-30");
});

test("저장이 막혔거나 내용이 깨졌으면 가방이 없는 것처럼 한다", () => {
  const blocked = {
    getItem() {
      throw new Error("SecurityError");
    },
    setItem() {
      throw new Error("QuotaExceededError");
    },
  };
  assert.equal(readSaved(verdictOf, blocked), null);
  assert.equal(writeSaved([eve], verdictOf, { now: NOW, storage: blocked }), false);
  assert.equal(readSaved(verdictOf, null), null);
  assert.equal(writeSaved([eve], verdictOf, { now: NOW, storage: null }), false);
  for (const text of ["", "{", "null", "[]", '{"bag":3}', '{"bag":"#bag="}']) {
    const storage = phone();
    storage.setItem("customs-bag", text);
    assert.equal(readSaved(verdictOf, storage), null, text);
  }
});

test("받은 가방과 내 가방을 합치면 같은 약은 많은 쪽 수량만 남는다", () => {
  assert.deepEqual(mergeBags([{ code: "eve-a", count: 1 }, tylenol], [eve]), [eve, tylenol]);
  assert.equal(sameBag([eve, tylenol], [tylenol, eve]), true);
  assert.equal(sameBag([eve], [{ code: "eve-a", count: 1 }]), false);
});
