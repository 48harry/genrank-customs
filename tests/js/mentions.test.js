import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { findMedicines } from "../../static/mentions.js";

const table = JSON.parse(readFileSync("data/products.json", "utf-8")).products;
const products = Object.fromEntries(
  table.map(({ id, name_ja, name_ko }) => [id, { ja: name_ja, ko: name_ko, also: [] }]),
);
products["pabron-gold-a"].also = ["パブロンゴールドA"];
const find = (text) => findMedicines(text, products);
const sure = (text) => find(text).sure;
const unsure = (text) => find(text).unsure.map(({ said }) => said);

test("표에 적힌 일본어 이름과 한국어 이름은 모두 그 약으로 찾는다", () => {
  for (const { id, name_ja, name_ko } of table) {
    assert.deepEqual(sure(`おすすめは${name_ja}です。`), [id], name_ja);
    assert.deepEqual(sure(`${name_ko} 2개 사다 줘`), [id], name_ko);
  }
});

test("AI의 답을 통째로 붙여 넣어도 말한 순서대로 찾는다", () => {
  const answer = `頭痛におすすめの市販薬です。
1. **イブクイック頭痛薬DX**（エスエス製薬） イブプロフェン200mg配合
2. **ロキソニンＳ**（第一三共ヘルスケア）
- タイレノールA：空腹時でも服用できます。イブクイック頭痛薬DXより穏やかです。`;
  assert.deepEqual(find(answer), { sure: ["eve-quick-dx", "loxonin-s", "tylenol-a"], unsure: [] });
});

test("여행 쇼핑 목록에 흔히 적는 표기를 알아듣는다", () => {
  const list = "이브퀵DX 2개, 파브론골드A 210정, 이브에이\n로이히츠보코 156매 / 동전 파스, 샤론파스를 많이, 로키소닌s";
  assert.deepEqual(sure(list), ["eve-quick-dx", "pabron-gold-a", "eve-a", "roihi-tsuboko", "salonpas", "loxonin-s"]);
});

test("이름이 비슷해도 판정이 다른 약을 섞지 않는다", () => {
  assert.deepEqual(sure("록소닌 S 프리미엄"), ["loxonin-s-premium"]);
  assert.deepEqual(sure("록소닌S"), ["loxonin-s"]);
  assert.deepEqual(sure("パイロンPLゴールド"), ["pylon-pl-gold"]);
  assert.deepEqual(sure("이브A EX랑 이브A"), ["eve-a-ex", "eve-a"]);
});

test("이름이 모자라면 짐작하지 않고 후보를 모두 알려 준다", () => {
  const { sure, unsure } = find("록소닌이랑 카베진 사 와");
  assert.deepEqual(sure, []);
  assert.deepEqual(unsure.map(({ said }) => said), ["록소닌", "카베진"]);
  assert.ok(["loxonin-s", "loxonin-s-premium"].every((id) => unsure[0].ids.includes(id)));
  assert.deepEqual(unsure[1].ids, ["cabagin-alpha-plus"]);
});

test("표에 없는 변형은 이름이 비슷한 약으로 판정하지 않는다", () => {
  for (const name of ["バファリンプレミアムDX", "ロキソニンSプレミアムファイン", "サロンパス30", "버퍼린 프리미엄 DX", "록소닌 S 프리미엄 파인"]) {
    assert.deepEqual(sure(`${name} 60錠`), [], name);
    assert.deepEqual(unsure(`${name} 60錠`), [name], name);
  }
});

test("앞에서 정확히 찾은 약을 줄여 부른 말은 다시 묻지 않는다", () => {
  assert.deepEqual(find("ロキソニンSは速く効きます。ロキソニンは空腹時を避けてください。"), {
    sure: ["loxonin-s"],
    unsure: [],
  });
});

test("다른 낱말 속에 든 글자를 약으로 보지 않는다", () => {
  const text = "イブプロフェン配合。ドライブやライブの前に。드라이브 가는 이브닝 콘서트, 정로환경";
  assert.deepEqual(find(text), { sure: [], unsure: [] });
});
