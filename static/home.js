/** 첫 화면의 가방. 규칙은 bag.js에 있고 여기서는 화면만 다룬다. */
import { changeCount, formatBag, groupByVerdict, parseBag, textCode } from "./bag.js";
import { findControlled } from "./ingredients.js";
import { matches, searchText, settler } from "./search.js";

const data = JSON.parse(document.getElementById("data").textContent);
const rules = new Map(data.ingredients.map((rule) => [rule.id, rule]));
const $ = (id) => document.getElementById(id);
const carried = [...document.querySelectorAll("a[data-carry]")];
const addButtons = [...document.querySelectorAll("button[data-add]")];

let items = [];

/** 요소를 만든다. 글자는 늘 textContent로 넣는다. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null));
  return node;
}

function say(text) {
  $("bag-status").textContent = text;
}

function setItems(next) {
  items = next;
  history.replaceState(null, "", location.pathname + location.search + formatBag(items));
  render();
}

function change(code, delta) {
  setItems(changeCount(items, code, delta));
}

function amount(hit, entry) {
  if (!hit.amount) return "함량은 상자에서 확인";
  return entry.basis ? `${entry.basis}에 ${hit.amount}` : hit.amount;
}

function productLink(id, ...children) {
  return el("a", { href: `p/${id}/${formatBag(items)}` }, ...children);
}

function renderHit(hit, entry) {
  const rule = rules.get(hit.id);
  return el(
    "p",
    { className: "hit" },
    el("strong", {}, rule.ko),
    ` ${amount(hit, entry)}, `,
    el("a", { href: rule.source }, rule.law),
  );
}

function renderEntry(entry) {
  const name = el("span", { className: "ko" }, entry.ko);
  const title = entry.ja
    ? productLink(entry.code, el("span", { lang: "ja", className: "ja" }, entry.ja), name)
    : el("span", { className: "ja" }, entry.ko);
  const step = (delta, sign, label) =>
    el(
      "button",
      {
        type: "button",
        className: "step",
        "aria-label": `${entry.ko} ${label}`,
        onclick: () => {
          change(entry.code, delta);
          const again = document.querySelector(`[data-step="${entry.code}${delta}"]`);
          (again ?? $("bag")).focus({ preventScroll: true });
        },
        "data-step": `${entry.code}${delta}`,
      },
      sign,
    );
  const others = entry.others.flatMap((id, i) => [
    i ? ", " : "",
    productLink(id, data.products[id].ko),
  ]);
  return el(
    "li",
    {},
    el(
      "div",
      { className: "item" },
      title,
      el(
        "div",
        { className: "count" },
        step(-1, "−", entry.count > 1 ? "하나 빼기" : "가방에서 빼기"),
        el("span", {}, String(entry.count)),
        step(1, "+", "하나 더 담기"),
      ),
    ),
    ...entry.hits.map((hit) => renderHit(hit, entry)),
    entry.source ? el("p", {}, el("a", { href: entry.source.url }, entry.source.label)) : null,
    others.length
      ? el(
          "p",
          {},
          "같은 답에 나온 약 중 걸리는 성분이 없는 약: ",
          ...others,
          ". 먹어도 되는지는 약사에게 물어보세요.",
        )
      : null,
  );
}

const NEXT = {
  stop: "계산대에 돌려놓으세요. 이미 샀다면 두고 오세요.",
  ask: "성분 이름과 함량을 한 장으로 보여 주면서 세관에 물어보세요.",
  unknown: "공식 성분표로 확인하지 못했어요. 상자의 성분표 글자를 붙여 넣어 찾아보세요.",
  pass: data.allowance,
};

function renderGroup({ verdict, entries }) {
  return el(
    "section",
    { className: `group v-${verdict}` },
    el(
      "h3",
      {},
      el("span", { className: "head" }, data.labels[verdict]),
      el("span", { className: "sum" }, `${countOf(entries)}개`),
    ),
    el("p", {}, NEXT[verdict]),
    verdict === "ask"
      ? el(
          "button",
          { type: "button", className: "button second", onclick: openSheet },
          "세관에 보여 줄 한 장 열기",
        )
      : null,
    el("ul", { className: "items" }, ...entries.map(renderEntry)),
  );
}

const countOf = (entries) => entries.reduce((sum, { count }) => sum + count, 0);

function render() {
  const groups = groupByVerdict(items, data);
  const total = countOf(items);
  const hash = formatBag(items);

  $("bag-full").hidden = total === 0;
  $("bag-result").replaceChildren(...groups.map(renderGroup));

  const count = (verdict) => countOf(groups.find((g) => g.verdict === verdict)?.entries ?? []);
  const parts = [`가방에 ${total}개`];
  if (count("stop")) parts.push(`두고 올 약 ${count("stop")}개`);
  if (count("ask")) parts.push(`물어볼 약 ${count("ask")}개`);
  $("bar-text").textContent = parts.join(", ");
  updateBar();

  for (const button of addButtons) {
    const inBag = items.find((item) => item.code === button.dataset.add)?.count;
    const { ko } = data.products[button.dataset.add];
    button.textContent = inBag ? "빼기" : "담기";
    button.setAttribute("aria-label", inBag ? `${ko} 가방에서 빼기` : `${ko} 가방에 담기`);
    button.classList.toggle("on", Boolean(inBag));
  }
  for (const link of carried) link.hash = hash;
}

/* 아래에 붙은 막대는 가방이 화면에 안 보일 때만 나온다. */
let bagVisible = true;
function updateBar() {
  $("bar").hidden = items.length === 0 || bagVisible;
}
new IntersectionObserver(([entry]) => {
  bagVisible = entry.isIntersecting;
  updateBar();
}).observe($("bag"));

/* 이름 고르기. 담은 약을 다시 누르면 뺀다. 수량은 가방에서 바꾼다. */
for (const button of addButtons) {
  button.addEventListener("click", () => {
    const code = button.dataset.add;
    const product = data.products[code];
    const count = items.find((item) => item.code === code)?.count;
    change(code, count ? -count : 1);
    say(count ? `뺌: ${product.ko}` : `담음: ${product.ko}. ${data.labels[product.verdict]}`);
  });
}

/* 찾기. 아무것도 고르지 않았으면 두고 올 약만 먼저 보인다. */
const rows = [...document.querySelectorAll("#names li")].map((node) => {
  const code = node.querySelector("[data-add]").dataset.add;
  const { ja, ko } = data.products[code];
  return { node, text: searchText(code, ja, ko) };
});
const settle = settler();
let showAll = false;
let openedByMiss = false;

/* 사진 안내는 이름을 칠 때만 바꾼다. 종류를 누를 때 다시 나오면 누른 단추가 아래로 밀린다. */
function filter(typed = false) {
  const query = $("search").value.trim();
  const kind = document.querySelector('[name="kind"]:checked').value;
  const start = !query && !kind && !showAll;
  const found = rows.filter(({ node, text }) => {
    const wanted = start ? node.dataset.verdict === "stop" : !kind || node.dataset.kind === kind;
    return wanted && matches(query, text);
  });
  settle(found.length, () => {
    for (const row of rows) row.node.hidden = !found.includes(row);
    if (typed) $("example").hidden = query !== "";
    $("more").hidden = !start;
    $("found").textContent = start
      ? `이 ${found.length}개는 ${data.labels.stop}`
      : found.length
        ? `약 ${found.length}개`
        : "이 이름은 표에 없어요. 걸리지 않는다는 뜻은 아니에요. 아래에서 성분표 글자로 찾아보세요.";
    openPasteBox(found.length === 0);
  });
}

/* 없는 이름이면 성분표 칸을 열고, 다시 찾으면 닫는다. 직접 연 칸은 닫지 않는다. */
function openPasteBox(missed) {
  const box = $("paste-box");
  if (missed && !box.open) openedByMiss = box.open = true;
  else if (!missed && openedByMiss) openedByMiss = box.open = false;
}

$("search").addEventListener("input", () => {
  // 종류를 고른 채 이름을 치면 다른 종류의 약이 없는 것처럼 보인다.
  document.querySelector('[name="kind"][value=""]').checked = true;
  filter(true);
});
$("search").addEventListener("keydown", (event) => {
  // 휴대폰 자판을 내려 결과가 보이게 한다.
  if (event.key === "Enter") event.target.blur();
});
for (const kind of document.querySelectorAll('[name="kind"]')) {
  kind.addEventListener("change", () => {
    $("search").value = "";
    showAll = kind.value === "" && showAll;
    filter();
  });
}
$("more").addEventListener("click", () => {
  showAll = true;
  filter();
  rows.find(({ node }) => node.dataset.verdict !== "stop").node.querySelector("a").focus();
});
$("try").addEventListener("click", () => {
  $("search").value = $("try").dataset.name;
  filter(true);
  $("search").focus({ preventScroll: true });
});
filter();

/* 성분표 붙여 넣기 */
$("paste-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const text = $("paste").value;
  if (!text.trim()) {
    $("paste-result").replaceChildren(el("p", {}, "성분표 글자를 먼저 붙여 넣어 주세요."));
    return;
  }
  const ids = findControlled(text, data.ingredients);
  const found = ids.map((id) => rules.get(id));
  $("paste-result").replaceChildren(
    ...(found.length
      ? found.map((rule) =>
          el(
            "p",
            {},
            el("strong", { className: `say v-${rule.verdict}` }, data.labels[rule.verdict]),
            ` ${rule.ko}, `,
            el("a", { href: rule.source }, rule.law),
          ),
        )
      : [el("p", {}, "이 글자에서는 못 찾았어요. 성분표가 다 들어갔는지 봐 주세요.")]),
    el(
      "button",
      {
        type: "button",
        className: "button second",
        onclick: () => {
          change(textCode(ids), 1);
          $("paste").value = "";
          $("paste-result").replaceChildren(el("p", {}, "가방에 담았어요."));
        },
      },
      found.length ? "가방에 담기" : "확인이 필요한 약으로 담기",
    ),
  );
});

/* 세관에 보여 줄 한 장 */
function openSheet() {
  const asks = groupByVerdict(items, data).find((group) => group.verdict === "ask").entries;
  const row = (name, ...content) => el("div", {}, el("dt", {}, name), el("dd", {}, ...content));
  $("sheet-list").replaceChildren(
    ...asks.map((entry) =>
      el(
        "dl",
        { className: "facts" },
        row("제품", entry.ko, entry.ja ? el("span", { lang: "ja" }, entry.ja) : null),
        row("수량", `${entry.count}개`),
        ...entry.hits.flatMap((hit) => {
          const rule = rules.get(hit.id);
          return [
            row("성분", rule.ko, hit.ja ? el("span", { lang: "ja" }, hit.ja) : null),
            row("함량", amount(hit, entry)),
            row("법령", rule.law),
          ];
        }),
      ),
    ),
  );
  $("sheet").showModal();
}
$("sheet-close").addEventListener("click", () => $("sheet").close());

/* 일행에게 보내기 */
$("share").addEventListener("click", async () => {
  const url = location.href;
  $("share-url").hidden = true;
  if (navigator.share) {
    try {
      await navigator.share({ title: "내 약 가방 | 세관 검색대", url });
      return;
    } catch (error) {
      if (error.name === "AbortError") return;
    }
  }
  try {
    await navigator.clipboard.writeText(url);
    $("share-done").textContent = "주소를 복사했어요. 일행에게 붙여 넣어 보내세요.";
  } catch {
    $("share-done").textContent = "아래 주소를 길게 눌러 복사해 주세요.";
    $("share-url").value = url;
    $("share-url").hidden = false;
    $("share-url").select();
  }
});

/* 페이지 안 이동은 주소를 바꾸지 않는다. # 뒤에 가방이 들어 있기 때문이다. */
document.addEventListener("click", (event) => {
  const link = event.target.closest('a[href^="#"]');
  if (!link) return;
  event.preventDefault();
  const target = $(link.getAttribute("href").slice(1));
  target.scrollIntoView();
  target.focus({ preventScroll: true });
});

function load() {
  const { items: loaded, dropped } = parseBag(location.hash, data);
  $("bag-dropped").hidden = dropped === 0;
  $("bag-dropped").textContent = `주소에 있던 약 ${dropped}개는 지금 표에 없어서 뺐어요.`;
  setItems(loaded);
  if (loaded.length || dropped) $("bag").scrollIntoView();
}

document.documentElement.classList.add("js");
load();
addEventListener("hashchange", load);
