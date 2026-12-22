/** 성분 찾기 테스트. Python의 find_controlled와 같은 사례를 쓴다. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { findControlled } from "../../static/ingredients.js";

const read = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const rules = read("../../data/rules.json").controlled_ingredients.map((c) => ({
  id: c.id,
  names: [...c.name_ja, ...c.name_en, c.name_ko],
}));

for (const { text, expected } of read("../cases/find_controlled.json")) {
  test(`성분 찾기: ${JSON.stringify(text.slice(0, 16))}`, () => {
    assert.deepEqual(findControlled(text, rules), expected);
  });
}
