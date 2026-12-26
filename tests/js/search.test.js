/** 약 이름 찾기 테스트. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { search, searchText, settler } from "../../static/search.js";

const { products } = JSON.parse(
  readFileSync(new URL("../../data/products.json", import.meta.url), "utf8"),
);
const items = products.map((p) => ({
  id: p.id,
  text: searchText(p.id, p.name_ja, p.name_ko, p.category),
}));
const find = (query) => search(query, items).map(({ id }) => id);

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

test("흔히 쓰는 다른 표기로도 찾는다", () => {
  for (const [query, id] of [
    ["로키소닌", "loxonin-s"],
    ["로키소닌 프리미엄", "loxonin-s-premium"],
    ["바파린", "bufferin-premium"],
    ["살론파스", "salonpas"],
    ["캬베진", "cabagin-alpha-plus"],
    ["카베진 알파", "cabagin-alpha-plus"],
    ["비오훼르민", "biofermin-s"],
    ["세이로간", "seirogan"],
  ]) {
    assert.ok(find(query).includes(id), query);
  }
});

test("다른 표기를 치는 도중에도 찾는다", () => {
  assert.deepEqual(find("로키소"), find("록소닌"));
});

test("영문자를 읽은 소리대로 적어도 찾는다", () => {
  for (const [query, ids] of [
    ["이브에이", ["eve-a", "eve-a-ex"]],
    ["이브 에이 이엑스", ["eve-a-ex"]],
    ["파브론골드에이", ["pabron-gold-a"]],
    ["록소닌 에스 프리미엄", ["loxonin-s-premium"]],
    ["로키소닌에스 프리미엄", ["loxonin-s-premium"]],
    ["버퍼린 에이", []],
  ]) {
    assert.deepEqual(find(query), ids, query);
  }
});

test("영문자가 든 이름은 모두 한글만으로 찾을 수 있다", () => {
  for (const { id, text } of items) {
    const [, , ...names] = text.split("\n");
    assert.ok(names.some((name) => !/[a-zα]/u.test(name)), id);
  }
});

test("약 종류를 치면 그 종류의 약이 모두 나온다", () => {
  for (const [kind, words] of Object.entries({
    pain: ["진통제", "두통약", "해열제"],
    cold: ["감기약", "종합감기약"],
    stomach: ["위장약", "소화제"],
    allergy: ["알레르기약", "알러지약"],
    patch: ["파스"],
    ointment: ["연고"],
  })) {
    const ids = products.filter((p) => p.category === kind).map((p) => p.id);
    for (const word of words) assert.deepEqual(find(word), ids, word);
  }
  assert.ok(find("파브론 감기약").includes("pabron-gold-a"));
});

test("가운데 글자를 빼고 쳐도 찾지만 다른 약을 내놓지는 않는다", () => {
  assert.deepEqual(find("록소닌 프리미엄"), ["loxonin-s-premium"]);
  assert.deepEqual(find("loxonin premium"), ["loxonin-s-premium"]);
  assert.deepEqual(find("버퍼린 A"), []);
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
