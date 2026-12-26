/**
 * 붙여 넣은 글에서 약 이름을 찾는다. AI의 답, 쇼핑 목록, 블로그 글을 그대로 넣어도 된다.
 * 뒤에 붙은 글자 하나로 판정이 갈리므로, 이름이 모자라거나 표에 없는 변형이면 후보만 알려 준다.
 */
import { spellings } from "./search.js";

/** 여러 약이 함께 쓰는 이름. 긴 이름을 앞에 둔다. */
const FAMILIES = [
  ["イブクイック", "이브퀵"],
  ["イブ", "이브"],
  ["ロキソニン", "록소닌"],
  ["バファリン", "버퍼린"],
  ["タイレノール", "타이레놀"],
  ["パブロン", "파브론"],
  ["ルル", "루루"],
  ["エスタック", "에스탁"],
  ["ベンザブロック", "벤자블록"],
  ["プレコール", "프레콜"],
  ["ストナリニ", "스토나리니"],
  ["ストナ", "스토나"],
  ["ペラック", "페라크"],
  ["パイロン", "파이론"],
  ["アレグラ", "알레그라"],
  ["アレジオン", "알레지온"],
  ["クラリチン", "클라리틴"],
  ["アルガード", "알가드"],
  ["コンタック", "콘택"],
  ["太田胃散", "오타이산"],
  ["キャベジン", "카베진"],
  ["ビオフェルミン", "비오페르민"],
  ["正露丸", "정로환"],
  ["パンシロン", "판시론"],
  ["ガスター", "가스터"],
  ["サロンパス", "샤론파스"],
  ["フェイタス", "페이타스"],
  ["ロイヒ", "로이히"],
  ["バンテリン", "반테린"],
  ["クロマイ", "크로마이"],
  ["マキロン", "마키론"],
];

/** 이름 뒤에 붙어 다른 약이 되는 말. */
const VARIANTS =
  "dx ex fx nx cx neo kids 프리미엄 플러스 퀵 파인 골드 네오 알파 과립 가루 세립 젤 겔 로션 크림 스프레이 키즈 주니어 쿨 핫 온감 디엑스 이엑스 プレミアム プラス クイック ファイン ゴールド ネオ 顆粒 微粒 細粒 ジェル ゲル ローション クリーム スプレー キッズ ジュニア クール ホット 温感 大判 シリーズ 시리즈"
    .split(" ")
    .join("|");
const UNITS = "錠|枚|包|個|カプセル|g|ml|정|매|포|개|알|캡슐|통|박스";
/** 한국어 이름에 바로 붙여 적는 말. 이 밖의 한글이 붙으면 다른 낱말로 본다. */
const ENDINGS =
  "은|는|이랑|이나|이에요|입니다|이|가|을|를|과|와|랑|하고|도|만|의|에|로|으로|나|보다|처럼|부터|까지|예요|라고|같은|추천|및|등|두통약|상자";
const OTHER_WORD = `(?!${ENDINGS}|${UNITS}|${VARIANTS})[가-힣]`;
/** 이름 뒤에 이런 글자가 이어지면 표에 있는 약이 아니다. */
const MORE = new RegExp(
  `^(?:[a-zα-ωァ-ヺー]|\\.?\\d+(?![\\d.]*\\s*(?:${UNITS}))|[^\\S\\n]*(?:${VARIANTS})(?![a-z])|${OTHER_WORD})`,
  "iu",
);
/** 함께 쓰는 이름 뒤에 이런 글자가 이어지면 약이 아니라 다른 낱말이다. イブプロフェン은 성분 이름이다. */
const NOT_NAME = new RegExp(`^(?:プロフェン|ニング|${OTHER_WORD})`, "u");
/** 이름 사이의 띄어쓰기와 괄호. 줄이 바뀌면 다른 이름이다. */
const JOIN = "(?:[^\\S\\n]|[・·\\-‐–「」〈〉<>()])*";

/**
 * sure는 이름이 정확히 맞은 약의 id를 나온 순서대로, unsure는 이름이 모자란 말과 후보다.
 * products는 { id: { ja, ko, also } }이고 also는 같은 약의 다른 표기다.
 */
export function findMedicines(text, products) {
  let rest = text.normalize("NFKC");
  const hits = [];
  const take = (at, length, hit) => {
    hits.push({ at, ...hit });
    rest = rest.slice(0, at) + "\n".repeat(length) + rest.slice(at + length);
  };
  for (const { pattern, id } of fullNames(products)) {
    for (const { index, 0: said } of rest.matchAll(pattern)) {
      if (!MORE.test(rest.slice(index + said.length))) take(index, said.length, { id });
    }
  }
  const sure = [...new Set(hits.sort((a, b) => a.at - b.at).map(({ id }) => id))];

  const loose = [];
  for (const [ja, ko] of FAMILIES) {
    const ids = Object.keys(products).filter((id) => flat(products[id].ja).includes(ja));
    for (const word of [ja, ...spellings(ko)]) {
      for (const { index, 0: said, 1: more } of rest.matchAll(toPattern(word, TAIL))) {
        if (NOT_NAME.test(more + rest.slice(index + said.length))) continue;
        const name = said.trim();
        // 정확히 찾은 약을 줄여 부른 말이면 넘어간다. 뒤에 다른 글자가 붙었으면 다른 약이다.
        const known = flat(name).length === flat(word).length && ids.some((id) => sure.includes(id));
        if (!known) loose.push({ at: index, said: name, ids });
        rest = rest.slice(0, index) + "\n".repeat(said.length) + rest.slice(index + said.length);
      }
    }
  }
  const unsure = [...new Map(loose.sort((a, b) => a.at - b.at).map(({ said, ids }) => [said, { said, ids }])).values()];
  return { sure, unsure };
}

/** 이름에 이어진 변형 이름까지. 화면에 사람이 적은 그대로 보여 준다. */
const TAIL = `((?:[^\\S\\n]?(?:[a-zα-ω][a-z0-9.α-ω]*|\\d+(?![\\d.]*\\s*(?:${UNITS}))[\\d.]*|[ァ-ヺー]+|${VARIANTS}))*)`;

let cache = null;

/** 약마다 부를 수 있는 이름을 모두 만들어 긴 것부터 늘어놓는다. */
function fullNames(products) {
  if (cache?.products === products) return cache.names;
  const names = Object.entries(products).flatMap(([id, { ja, ko, also = [] }]) => {
    const written = [ja, ...also].flatMap((name) => [name, name.replace(/錠剤?/gu, ""), name.replace("頭痛薬D", "D")]);
    const korean = ko.split(/[()]/u).filter(Boolean).flatMap((name) => [name, name.replace("두통약 D", "D")]).flatMap(spellings);
    return [...new Set([...written, ...korean])].map((name) => ({ id, name: flat(name) }));
  });
  names.sort((a, b) => b.name.length - a.name.length);
  cache = { products, names: names.map(({ id, name }) => ({ id, pattern: toPattern(name) })) };
  return cache.names;
}

const flat = (name) => name.normalize("NFKC").replace(/[\s・·\-‐–「」〈〉<>()]/gu, "");

/** 이름을 찾는 식. 글자 사이의 띄어쓰기와 괄호는 넘기고, 앞에 같은 종류의 글자가 붙어 있으면 다른 낱말로 본다. */
function toPattern(name, after = "") {
  const letters = [...flat(name)].map((letter) => letter.replace(/[.*+?^${}()|[\]\\]/gu, "\\$&"));
  const before = /^[가-힣]/u.test(name) ? "가-힣" : /^[ァ-ヺ]/u.test(name) ? "ァ-ヺー" : "a-z0-9";
  return new RegExp(`(?<![${before}])${letters.join(JOIN)}${after}`, "giu");
}
