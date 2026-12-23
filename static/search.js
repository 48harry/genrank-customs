/** 약 이름 찾기. */
import { normalize } from "./ingredients.js";

/** 히라가나를 가타카나로 바꾸고 이음표를 뺀다. 상자 이름은 거의 가타카나다. */
function fold(text) {
  return normalize(text)
    .replace(/[ぁ-ゖ]/gu, (letter) => String.fromCodePoint(letter.codePointAt(0) + 0x60))
    .replaceAll("-", "");
}

/** 약 하나에서 찾을 글자. 코드는 로마자 이름이라 함께 넣는다. */
export function searchText(code, ja, ko) {
  return [code, ja, ko].map(fold).join("\n");
}

/** 찾는 말이 이름에 들어 있는지 본다. 빈칸이면 모두 맞는다. */
export function matches(query, text) {
  return text.includes(fold(query));
}
