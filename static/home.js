/** 첫 화면의 가방. 규칙은 bag.js에 있고 여기서는 화면만 다룬다. */
import { changeCount, describe, formatBag, groupByVerdict, parseBag, textCode } from "./bag.js";
import { $, el } from "./dom.js";
import { findControlled } from "./ingredients.js";
import { findMedicines } from "./mentions.js";
import { reminder, reminderTime } from "./remind.js";
import { setupScan } from "./scan.js";
import { search, searchText, settler } from "./search.js";
import { showStatus } from "./status.js";
import { mergeBags, readSaved, sameBag, writeSaved } from "./store.js";

const data = JSON.parse(document.getElementById("data").textContent);
const rules = new Map(data.ingredients.map((rule) => [rule.id, rule]));
const carried = [...document.querySelectorAll("a[data-carry]")].map((link) => ({ link, hash: link.hash }));
const addButtons = [...document.querySelectorAll("button[data-add]")];

let items = [];
/** 이 기기에 남기는 내 가방인지. 주소로 받은 가방을 보는 동안은 false다. */
let own = true;
/** 이 기기에 남긴 가방. 없으면 null이다. */
let saved = null;

function say(text) {
  $("bag-status").textContent = text;
}

/** 표에 없는 약이면 undefined다. */
function verdictOf(code) {
  const { items: known } = parseBag(formatBag([{ code, count: 1 }]), data);
  return known.length ? describe(code, data).verdict : undefined;
}

/** 가방을 화면과 주소에 보인다. 뒤로 가기로 돌아왔을 때 내 가방이었는지 알 수 있게 own을 함께 적는다. */
function show(next) {
  items = next;
  history.replaceState({ own }, "", location.pathname + location.search + formatBag(items));
  render();
}

/** 사람이 가방을 바꿨을 때. 받은 가방이 이 기기에 남긴 가방을 덮어쓰지 않게 한다. */
function setItems(next, options) {
  own ||= !saved;
  if (own) {
    writeSaved(next, verdictOf, options);
    saved = readSaved(verdictOf);
  }
  show(next);
}

/** 다른 페이지로 이어 갈 가방 주소. 이 기기에 남긴 가방은 그 페이지에서도 읽을 수 있어 붙이지 않는다. */
const carriedHash = () => (own && saved ? "" : formatBag(items));

function change(code, delta) {
  setItems(changeCount(items, code, delta));
}

function amount(hit, entry) {
  if (!hit.amount) return "함량은 상자에서 확인";
  return entry.basis ? `${entry.basis}에 ${hit.amount}` : hit.amount;
}

function productLink(id, ...children) {
  return el("a", { href: `p/${id}/${carriedHash()}` }, ...children);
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

  $("bag-full").hidden = total === 0;
  $("bag-empty").hidden = total > 0;
  $("bag-result").replaceChildren(...groups.map(renderGroup));

  renderNote();
  renderKept();

  const count = (verdict) => countOf(groups.find((g) => g.verdict === verdict)?.entries ?? []);
  const parts = [`가방에 ${total}개`];
  if (own && saved?.changes.length) parts.push(`판정이 바뀐 약 ${saved.changes.length}개`);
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
  for (const { link, hash } of carried) link.hash = carriedHash() || hash;
}

/** 이 기기에 남았는지. 브라우저가 저장을 막았으면 그렇다고 알린다. */
function renderKept() {
  const time = saved && new Date(saved.at);
  $("bag-kept").textContent = saved
    ? `이 기기에 남겨 두었어요. ${time.getMonth() + 1}월 ${time.getDate()}일에 마지막으로 바꿨어요.`
    : "이 브라우저에는 남길 수 없어 창을 닫으면 사라져요. 아래에서 가방 주소를 보내 두세요.";
  $("bag-kept").hidden = $("bag-clear").hidden = !own;
}

/** 받은 가방이거나 그사이 판정이 바뀐 약이 있으면 가방 위에 알린다. */
function renderNote() {
  const button = (label, onclick) =>
    el("button", { type: "button", className: "button second", onclick }, label);
  const lines = [];
  if (!own && saved) {
    lines.push(
      el(
        "p",
        {},
        `지금 보는 것은 주소로 받은 가방이에요. 이 기기에 남겨 둔 내 가방에는 ${countOf(saved.items)}개가 따로 있어요.`,
      ),
      button("내 가방 보기", () => showOwn(saved.items)),
      button("두 가방 합치기", () => showOwn(mergeBags(saved.items, items))),
    );
  } else if (!own) {
    lines.push(
      el("p", {}, "주소로 받은 가방이에요. 이 기기에 남기면 다음에 열어도 그대로 있어요."),
      button("이 기기에 남기기", () => showOwn(items)),
    );
  } else if (saved?.changes.length) {
    lines.push(
      el("p", {}, el("strong", {}, "담은 뒤에 판정이 바뀐 약이 있어요.")),
      ...saved.changes.map(({ code, from, to }) =>
        el(
          "p",
          {},
          `${describe(code, data).ko}: “${data.labels[from]}”에서 “${data.labels[to]}”로 바뀌었어요.`,
        ),
      ),
      button("확인했어요", () => setItems(items, { seenAll: true })),
    );
  }
  $("bag-note").replaceChildren(...lines);
  $("bag-note").hidden = lines.length === 0;
}

function showOwn(next) {
  own = true;
  setItems(next);
  $("bag").focus({ preventScroll: true });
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
  return { node, text: searchText(code, ja, ko, node.dataset.kind) };
});
const settle = settler();
let showAll = false;
let openedByMiss = false;

/* 사진 안내는 이름을 칠 때만 바꾼다. 종류를 누를 때 다시 나오면 누른 단추가 아래로 밀린다. */
function filter(typed = false) {
  const query = $("search").value.trim();
  const kind = document.querySelector('[name="kind"]:checked').value;
  const start = !query && !kind && !showAll;
  const wanted = rows.filter(({ node }) =>
    start ? node.dataset.verdict === "stop" : !kind || node.dataset.kind === kind,
  );
  const found = search(query, wanted);
  settle(found.length, () => {
    for (const row of rows) row.node.hidden = !found.includes(row);
    if (typed) $("example").hidden = query !== "";
    $("more").hidden = !start;
    $("found").textContent = start
      ? `이 ${found.length}개는 ${data.labels.stop}`
      : found.length
        ? `약 ${found.length}개`
        : "이 이름으로 찾은 약이 없어요";
    openByMiss(found.length === 0);
  });
}

function openPaste(open) {
  $("paste-box").hidden = !open;
  $("paste-open").setAttribute("aria-expanded", String(open));
}

/* 없는 이름이면 붙여 넣는 칸을 열고, 다시 찾으면 닫는다. 직접 연 칸은 닫지 않는다. */
function openByMiss(missed) {
  $("paste-why").hidden = !missed;
  if (missed && $("paste-box").hidden) {
    openedByMiss = true;
    openPaste(true);
  } else if (!missed && openedByMiss) {
    openedByMiss = false;
    openPaste(false);
  }
}
$("paste-open").addEventListener("click", () => {
  openPaste($("paste-box").hidden);
  if (!$("paste-box").hidden) $("paste").focus();
});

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

/** 약 하나를 이름과 판정으로 적은 줄. */
function medicineRow(code) {
  const { ja, ko, verdict } = data.products[code];
  return el(
    "li",
    {},
    productLink(
      code,
      el("span", {}, el("span", { lang: "ja", className: "ja" }, ja), el("span", { className: "ko" }, ko)),
      el("span", { className: `badge v-${verdict}` }, data.labels[verdict]),
    ),
  );
}

/** 누르면 담고, 담은 뒤에는 누를 수 없게 바뀌는 단추. */
function addOnce(label, codes) {
  const button = el("button", { type: "button", className: "button" }, label);
  button.onclick = () => {
    setItems(codes.reduce((next, code) => changeCount(next, code, 1), items));
    button.textContent = `가방에 담았어요. 지금 ${countOf(items)}개`;
    button.disabled = true;
  };
  return button;
}

/* 붙여 넣기. 약 이름을 먼저 찾고, 성분표라면 걸리는 성분을 찾는다. */
function readPaste(text) {
  const { sure, unsure } = findMedicines(text, data.products);
  const caught = findControlled(text, data.ingredients);
  const medicines = groupByVerdict(sure.map((code) => ({ code, count: 1 })), data).flatMap((group) => group.entries);
  const hits = medicines.filter((entry) => entry.hits.length).length;
  const list = (codes) => el("ul", { className: "list" }, ...codes.map(medicineRow));
  return [
    ...(sure.length
      ? [
          el("h3", {}, `글에서 찾은 약 ${sure.length}개`),
          el("p", {}, hits ? `${hits}개에 걸리는 성분이 들어 있어요.` : "걸리는 성분이 든 약은 없어요."),
          list(medicines.map(({ code }) => code)),
          addOnce(sure.length > 1 ? "모두 가방에 담기" : "가방에 담기", sure),
        ]
      : []),
    ...(unsure.length
      ? [
          el("h3", {}, `이름만으로 정할 수 없는 약 ${unsure.length}개`),
          el(
            "p",
            {},
            "이름이 덜 적혔거나 표에 없는 약이에요. 아래는 이름이 비슷한 약의 판정이에요. 상자에서 이름을 끝 글자까지 봐 주세요.",
          ),
          ...unsure.flatMap(({ said, ids }) => [el("h4", {}, `“${said}”`), list(ids)]),
        ]
      : []),
    ...caught.map((id) => {
      const rule = rules.get(id);
      return el(
        "p",
        {},
        el("strong", { className: `say v-${rule.verdict}` }, data.labels[rule.verdict]),
        ` 글에 ${rule.ko} 성분이 있어요. `,
        el("a", { href: rule.source }, rule.law),
      );
    }),
    ...(sure.length || unsure.length
      ? [el("p", { className: "small" }, "여기 나오지 않은 이름은 표에 없는 약이에요. 걸리지 않는다는 뜻은 아니에요.")]
      : [
          caught.length
            ? null
            : el("p", {}, "이 글에서는 표에 있는 약 이름도, 걸리는 성분도 못 찾았어요. 걸리지 않는다는 뜻은 아니에요. 성분표가 다 들어갔는지 봐 주세요."),
          addOnce(caught.length ? "가방에 담기" : "확인이 필요한 약으로 담기", [textCode(caught)]),
        ].filter(Boolean)),
  ];
}

$("paste-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const text = $("paste").value;
  $("paste-result").replaceChildren(
    ...(text.trim() ? readPaste(text) : [el("p", {}, "찾을 글을 먼저 붙여 넣어 주세요.")]),
  );
});
$("paste-sample").addEventListener("click", () => {
  $("paste").value = $("paste-sample").dataset.text;
  openPaste(true);
  $("paste-form").requestSubmit();
  $("paste-result").scrollIntoView();
});

/* 바코드로 찾기 */
setupScan({
  codes: data.codes,
  show({ id, pack }) {
    const entry = groupByVerdict([{ code: id, count: 1 }], data)[0].entries[0];
    return el(
      "div",
      {},
      el(
        "div",
        { className: `result v-${entry.verdict}` },
        el("p", { className: "verdict" }, data.labels[entry.verdict]),
        el("p", {}, el("strong", {}, entry.ko), `, ${pack}`, el("span", { lang: "ja", className: "ja" }, entry.ja)),
        ...entry.hits.map((hit) => renderHit(hit, entry)),
      ),
      addOnce("가방에 담기", [id]),
      el("p", { className: "links" }, productLink(id, "성분표와 근거 보기")),
    );
  },
  byName() {
    $("search").focus();
  },
  byText() {
    openPaste(true);
    $("paste").focus();
  },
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

/* 귀국 전날 알림 */
$("remind-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const day = $("remind-day").value;
  const time = reminderTime(day);
  if (!time) {
    $("remind-done").textContent = "전날 저녁 8시가 이미 지났어요. 지금 위의 두고 올 약과 물어볼 약을 확인해 주세요.";
    return;
  }
  const groups = groupByVerdict(items, data);
  const names = (verdict) => groups.find((g) => g.verdict === verdict)?.entries.map(({ ko }) => ko) ?? [];
  const file = reminder({ day, stop: names("stop"), ask: names("ask"), url: location.href });
  el("a", {
    href: `data:text/calendar;charset=utf-8,${encodeURIComponent(file)}`,
    download: "customs-bag.ics",
  }).click();
  if (own) setItems(items, { day });
  $("remind-done").textContent =
    `캘린더 파일을 만들었어요. 열어서 저장하면 ${time.getMonth() + 1}월 ${time.getDate()}일 저녁 8시에 울려요. ` +
    "파일이 열리지 않으면 이 페이지를 크롬이나 사파리에서 열어 다시 눌러 주세요.";
});

$("bag-clear").addEventListener("click", () => {
  if (!confirm(`가방에 담은 ${countOf(items)}개를 모두 뺄까요? 이 기기에서도 지워져요.`)) return;
  setItems([]);
  say("가방을 비웠어요.");
  $("bag").focus({ preventScroll: true });
});

/* 주소에 가방이 있으면 그것을, 없으면 이 기기에 남긴 가방을 보인다. */
function load() {
  saved = readSaved(verdictOf);
  const mine = parseBag(formatBag(saved?.items ?? []), data);
  const address = parseBag(location.hash, data);
  // 뒤로 가기로 온 주소에는 이 기기에서 전에 담은 가방이 들어 있다. 그때는 남긴 가방이 더 새것이다.
  const old = history.state?.own && saved;
  const given = !old && address.items.length + address.dropped > 0;
  const { items: loaded, dropped } = given ? address : mine;
  const place = given ? $("bag") : $(location.hash.slice(1));
  own = !given || sameBag(loaded, mine.items);

  $("bag-dropped").hidden = dropped === 0;
  $("bag-dropped").textContent = `담겨 있던 약 ${dropped}개는 지금 표에 없어서 뺐어요.`;
  $("remind-day").value = saved?.day ?? "";
  show(loaded);
  place?.scrollIntoView();
}

document.documentElement.classList.add("js");
load();
addEventListener("hashchange", load);
addEventListener("pageshow", (event) => event.persisted && load());
showStatus();
