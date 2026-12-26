/** 첫 화면이 아닌 모든 페이지. 가방을 잃지 않게 링크마다 이어 붙인다. */
import { changeCount, formatBag, parseBag } from "./bag.js";
import { showStatus } from "./status.js";
import { readSaved, sameBag, writeSaved } from "./store.js";

const add = document.querySelector("[data-add]");
const links = [...document.querySelectorAll("[data-carry]")].map((link) => ({ link, hash: link.hash }));

/** 이 페이지에서 아는 판정은 이 약 하나뿐이다. */
const verdictOf = (code) => (code === add?.dataset.add ? add.dataset.verdict : undefined);

function carry() {
  const saved = readSaved(verdictOf)?.items ?? [];
  const { items: given } = parseBag(location.hash);
  const items = given.length ? given : saved;
  // 이 기기에 남긴 내 가방은 어느 페이지에서나 읽을 수 있다. 주소로 받은 가방만 링크에 이어 붙인다.
  const own = sameBag(items, saved);
  for (const { link, hash } of links) link.hash = own ? hash : formatBag(items);
  if (!add) return;
  const next = changeCount(items, add.dataset.add, 1);
  add.hash = formatBag(next);
  // 받은 가방을 보는 중이면 이 기기에 남긴 내 가방은 바꾸지 않는다.
  add.onclick = () => {
    if (own || saved.length === 0) writeSaved(next, verdictOf);
  };
}

carry();
addEventListener("hashchange", carry);
// 뒤로 가기로 돌아오면 그사이 담은 약이 빠져 있을 수 있다.
addEventListener("pageshow", (event) => event.persisted && carry());
showStatus();
