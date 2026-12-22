/** 첫 화면이 아닌 모든 페이지. 주소에 담긴 가방을 잃지 않게 링크마다 이어 붙인다. */
import { changeCount, formatBag, parseBag } from "./bag.js";

const add = document.querySelector("[data-add]");

function carry() {
  const { items } = parseBag(location.hash);
  if (add) add.hash = formatBag(changeCount(items, add.dataset.add, 1));
  if (items.length === 0) return;
  for (const link of document.querySelectorAll("[data-carry]")) link.hash = formatBag(items);
}

carry();
addEventListener("hashchange", carry);
