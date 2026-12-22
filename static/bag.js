/**
 * 가방 규칙. 가방은 { code, count } 목록이고 주소의 # 뒤에만 저장한다.
 * 주소 모양은 #bag=eve-a_2.tylenol-a.t-codeine 이다. t-로 시작하면 붙여 넣은 성분표다.
 */

const PREFIX = "bag=";
const TEXT = "t-";
const NOTHING_FOUND = "t-none";
const MAX_COUNT = 99;

/** 판정을 보여 주는 순서이자 엄한 순서. */
export const VERDICTS = ["stop", "ask", "unknown", "pass"];

/** 주소에서 가방을 읽는다. data를 주면 표에 없는 약을 빼고 그 수를 dropped로 알려 준다. */
export function parseBag(hash, data = null) {
  const text = decode(hash.replace(/^#/, ""));
  if (!text.startsWith(PREFIX)) return { items: [], dropped: 0 };
  let items = [];
  let dropped = 0;
  for (const part of text.slice(PREFIX.length).split(".").filter(Boolean)) {
    const [code, count] = part.split("_");
    if (data && !isKnown(code, data)) dropped += 1;
    else items = changeCount(items, code, readCount(count));
  }
  return { items, dropped };
}

/** 가방을 주소의 # 부분으로 바꾼다. 비었으면 빈 글자다. */
export function formatBag(items) {
  if (items.length === 0) return "";
  const parts = items.map(({ code, count }) => (count > 1 ? `${code}_${count}` : code));
  return `#${PREFIX}${parts.join(".")}`;
}

/** 수량을 바꾼 새 목록을 돌려준다. 0이 되면 뺀다. */
export function changeCount(items, code, delta) {
  const old = items.find((item) => item.code === code);
  const count = Math.min((old?.count ?? 0) + delta, MAX_COUNT);
  if (!old) return count > 0 ? [...items, { code, count }] : items;
  return items.flatMap((item) => {
    if (item !== old) return [item];
    return count > 0 ? [{ code, count }] : [];
  });
}

/** 붙여 넣은 글자에서 찾은 성분 id를 가방에 담을 이름으로 바꾼다. */
export function textCode(ids) {
  return ids.length ? TEXT + ids.join("-") : NOTHING_FOUND;
}

/** 가방에 든 것 하나를 화면에 보일 내용으로 바꾼다. */
export function describe(code, data) {
  if (!code.startsWith(TEXT)) return { code, ...data.products[code] };
  const rules = textIds(code).map((id) => data.ingredients.find((rule) => rule.id === id));
  return {
    code,
    ja: null,
    ko: "글자를 붙여 넣은 약",
    // 못 찾은 것은 성분이 없다는 뜻이 아니라서 pass가 될 수 없다.
    verdict: VERDICTS.find((v) => rules.some((rule) => rule.verdict === v)) ?? "unknown",
    basis: "",
    source: null,
    hits: rules.map(({ id }) => ({ id, ja: null, amount: null })),
    others: [],
  };
}

/** 판정별로 나눈다. 비어 있는 판정은 뺀다. */
export function groupByVerdict(items, data) {
  const entries = items.map(({ code, count }) => ({ ...describe(code, data), count }));
  return VERDICTS.map((verdict) => ({
    verdict,
    entries: entries.filter((entry) => entry.verdict === verdict),
  })).filter((group) => group.entries.length > 0);
}

function textIds(code) {
  return code === NOTHING_FOUND ? [] : code.slice(TEXT.length).split("-");
}

function isKnown(code, data) {
  if (!code.startsWith(TEXT)) return Object.hasOwn(data.products, code);
  return textIds(code).every((id) => data.ingredients.some((rule) => rule.id === id));
}

function readCount(text) {
  return /^\d+$/.test(text ?? "") ? Math.max(Number(text), 1) : 1;
}

function decode(text) {
  try {
    return decodeURIComponent(text);
  } catch {
    return text;
  }
}
