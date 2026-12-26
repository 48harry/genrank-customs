/** 약 이름 찾기. */
import { normalize } from "./ingredients.js";

/** 표에 적은 이름과, 사람들이 흔히 적는 다른 표기. */
const SPELLINGS = {
  록소닌: ["로키소닌"],
  버퍼린: ["바파린", "버파린"],
  파브론: ["파부론"],
  벤자블록: ["벤자블럭"],
  에스탁: ["에스타크"],
  페라크: ["페라쿠"],
  카베진: ["캬베진"],
  오타이산: ["오오타이산", "태전위산"],
  비오페르민: ["비오훼르민"],
  정로환: ["세이로간"],
  가스터: ["가스타"],
  샤론파스: ["살론파스", "사론파스"],
  페이타스: ["훼이타스"],
  α: ["알파"],
};

/** A부터 Z까지 읽는 소리. "이브 A"를 "이브에이"로 적는 사람이 있다. */
const LETTERS =
  "에이 비 시 디 이 에프 지 에이치 아이 제이 케이 엘 엠 엔 오 피 큐 알 에스 티 유 브이 더블유 엑스 와이 제트".split(" ");

/** 약 종류마다 치는 말. 키는 data/products.json의 category다. */
const KIND_WORDS = {
  pain: "해열진통제 해열제 두통약",
  cold: "종합감기약",
  stomach: "위장약 소화제",
  allergy: "알레르기약 알러지약",
  patch: "파스",
  ointment: "연고",
};

/** 히라가나를 가타카나로 바꾸고 이음표를 뺀다. 상자 이름은 거의 가타카나다. */
function fold(text) {
  return normalize(text)
    .replace(/[ぁ-ゖ]/gu, (letter) => String.fromCodePoint(letter.codePointAt(0) + 0x60))
    .replaceAll("-", "");
}

/** 한국어 이름을 흔히 적는 표기마다 하나씩 만든다. */
export function spellings(ko) {
  let names = [ko];
  for (const [word, others] of Object.entries(SPELLINGS)) {
    names = names.flatMap((name) =>
      name.includes(word) ? [name, ...others.map((other) => name.replace(word, other))] : [name],
    );
  }
  const spoken = names.map((name) =>
    name.replace(/[a-z]/giu, (letter) => LETTERS[letter.toLowerCase().charCodeAt(0) - 97]),
  );
  return [...new Set([...names, ...spoken])];
}

/** 약 하나에서 찾을 글자. 한 줄이 이름 하나이고, 줄마다 약 종류를 덧붙인다. 코드는 로마자 이름이다. */
export function searchText(code, ja, ko, kind) {
  return [code, ja, ...spellings(ko)]
    .map((name) => `${fold(name)} ${KIND_WORDS[kind]}`)
    .join("\n");
}

/**
 * 찾는 말에 맞는 약을 고른다. 빈칸이면 모두 맞는다.
 * 이어진 글자로 못 찾으면 단어가 한 이름에 다 든 약을 고른다. "록소닌 프리미엄"은 "록소닌 S 프리미엄"이다.
 */
export function search(query, items) {
  const found = items.filter(({ text }) => text.includes(fold(query)));
  if (found.length > 0) return found;
  const words = query.split(/\s+/u).map(fold);
  return items.filter(({ text }) =>
    text.split("\n").some((name) => words.every((word) => name.includes(word))),
  );
}

/**
 * 찾은 결과를 언제 그릴지 정한다. 있으면 바로, 하나도 없으면 입력이 멈춘 뒤에 그린다.
 * "이브"를 치는 동안에도 "ㅇ"과 "입"을 지나가서, 바로 그리면 표에 없는 약으로 보인다.
 */
export function settler(pause = 1000) {
  let timer;
  return (count, draw) => {
    clearTimeout(timer);
    if (count > 0) draw();
    else timer = setTimeout(draw, pause);
  };
}
