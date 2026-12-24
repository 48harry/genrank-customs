/** 약 이름 찾기 테스트. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { matches, searchText, settler } from "../../static/search.js";

const { products } = JSON.parse(
  readFileSync(new URL("../../data/products.json", import.meta.url), "utf8"),
);
const find = (query) =>
  products
    .filter((p) => matches(query, searchText(p.id, p.name_ja, p.name_ko)))
    .map((p) => p.id);

test("한국어, 일본어, 로마자 이름으로 같은 약을 찾는다", () => {
  for (const query of ["록소닌 S 프리미엄", "ロキソニンSプレミアム", "loxonin s premium"]) {
    assert.deepEqual(find(query), ["loxonin-s-premium"], query);
  }
});

test("히라가나와 반각 글자로도 찾는다", () => {
  assert.ok(find("ろきそにん").includes("loxonin-s"));
  assert.ok(find("ﾛｷｿﾆﾝ").includes("loxonin-s"));
});

test("상자처럼 두 줄로 나뉜 이름과 띄어쓴 이름을 찾는다", () => {
  assert.deepEqual(find("パブロン\nゴールドA"), ["pabron-gold-a"]);
  assert.deepEqual(find("이브 A"), ["eve-a", "eve-a-ex"]);
});

test("없는 이름은 찾지 않고, 빈칸이면 모두 나온다", () => {
  assert.deepEqual(find("게보린"), []);
  assert.equal(find(" ").length, products.length);
});

test("이름을 치는 동안 덜 친 한글을 없는 약으로 보지 않는다", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const settle = settler();
  const drawn = [];
  for (const query of ["ㅇ", "이", "입", "이브"]) {
    settle(find(query).length, () => drawn.push(query));
    t.mock.timers.tick(400);
  }
  t.mock.timers.tick(5000);
  assert.deepEqual(drawn, ["이", "이브"]);
});

test("없는 이름은 입력이 멈춘 뒤에 한 번만 알린다", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const settle = settler();
  const drawn = [];
  for (const query of ["게보", "게보린"]) settle(find(query).length, () => drawn.push(query));
  assert.deepEqual(drawn, []);
  t.mock.timers.tick(1000);
  assert.deepEqual(drawn, ["게보린"]);
});
