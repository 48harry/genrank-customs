/**
 * 담은 약을 이 휴대폰에 남긴다. 서버로는 아무것도 보내지 않는다.
 * 브라우저가 저장을 막았으면 남기지 못하고, 그때는 가방이 주소에만 있다.
 */
import { formatBag, parseBag } from "./bag.js";

const KEY = "customs-bag";

/**
 * 남긴 가방을 읽는다. 없거나 읽을 수 없으면 null이다.
 * changes는 담을 때와 판정이 달라진 약이다. verdictOf(code)는 지금 판정이고, 표에 없는 약이면 undefined다.
 */
export function readSaved(verdictOf, storage = phone()) {
  try {
    const { bag, at, day = null, seen = {} } = JSON.parse(storage.getItem(KEY));
    const { items } = parseBag(bag);
    if (items.length === 0) return null;
    const changes = items
      .map(({ code }) => ({ code, from: seen[code], to: verdictOf(code) }))
      .filter(({ from, to }) => from && to && from !== to);
    return { items, at, day, changes };
  } catch {
    return null;
  }
}

/**
 * 가방을 남기고, 남겼는지를 돌려준다. 빈 가방이면 남긴 것을 지운다.
 * 바뀐 판정을 확인했다고 할 때만 seenAll을 준다. day는 귀국하는 날이다.
 */
export function writeSaved(items, verdictOf, { now = new Date(), storage = phone(), seenAll = false, day } = {}) {
  try {
    if (items.length === 0) {
      storage.removeItem(KEY);
      return true;
    }
    const old = JSON.parse(storage.getItem(KEY)) ?? {};
    const seen = Object.fromEntries(
      items.map(({ code }) => [code, (seenAll ? null : old.seen?.[code]) ?? verdictOf(code)]),
    );
    const kept = { bag: formatBag(items), at: now.toISOString(), day: day ?? old.day ?? null, seen };
    storage.setItem(KEY, JSON.stringify(kept));
    return true;
  } catch {
    return false;
  }
}

/** 담은 순서가 달라도 약과 수량이 같으면 같은 가방이다. */
export function sameBag(one, other) {
  const flat = (items) => items.map(({ code, count }) => `${code}_${count}`).sort().join();
  return flat(one) === flat(other);
}

/** 두 가방을 합친다. 받은 가방이 내 가방에서 나온 것일 수 있어, 같은 약은 더하지 않고 많은 쪽을 남긴다. */
export function mergeBags(one, other) {
  const counts = new Map(one.map(({ code, count }) => [code, count]));
  for (const { code, count } of other) counts.set(code, Math.max(count, counts.get(code) ?? 0));
  return [...counts].map(([code, count]) => ({ code, count }));
}

function phone() {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}
