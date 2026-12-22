/** 글에서 걸리는 성분을 찾는다. src/customs/verdict.py의 find_controlled와 같은 규칙이다. */

/** 글자 폭과 대소문자를 맞추고 공백과 줄바꿈을 뺀다. */
export function normalize(text) {
  return text.normalize("NFKC").replace(/\s+/gu, "").toLowerCase();
}

/**
 * 걸리는 성분의 id를 규칙 순서대로 돌려준다.
 * コデイン은 ジヒドロコデイン 안에도 들어 있어서, 긴 이름부터 찾고 찾은 자리는 지운다.
 */
export function findControlled(text, ingredients) {
  let rest = normalize(text);
  const found = new Set();
  const names = ingredients
    .flatMap(({ id, names }) => names.map((name) => ({ id, name: normalize(name) })))
    .sort((a, b) => b.name.length - a.name.length);
  for (const { id, name } of names) {
    if (rest.includes(name)) {
      found.add(id);
      // 앞뒤 글자가 붙어 다른 이름이 되지 않게 구분 글자를 남긴다.
      rest = rest.replaceAll(name, "\n");
    }
  }
  return ingredients.map(({ id }) => id).filter((id) => found.has(id));
}
