import assert from "node:assert/strict";
import { test } from "node:test";
import { reminder, reminderTime } from "../../static/remind.js";

const NOW = new Date(2026, 11, 26, 18, 0);
const bag = {
  day: "2027-01-01",
  stop: ["이브퀵 두통약 DX"],
  ask: ["파브론 골드 A", "신루루 A 골드 DXα"],
  url: "https://example.com/#bag=eve-quick-dx.pabron-gold-a.lulu-a-gold-dx-alpha",
  now: NOW,
};
const unfold = (text) => text.replaceAll("\r\n ", "");

test("귀국 전날 저녁 8시에 울린다. 해가 바뀌어도 맞다", () => {
  const text = unfold(reminder(bag));
  assert.match(text, /\r\nDTSTART:20261231T200000\r\n/);
  assert.match(text, /BEGIN:VALARM\r\nACTION:DISPLAY\r\nTRIGGER:PT0S\r\n/);
  assert.match(text, /^BEGIN:VCALENDAR\r\nVERSION:2\.0\r\n/);
  assert.match(text, /END:VEVENT\r\nEND:VCALENDAR\r\n$/);
});

test("두고 올 약과 물어볼 약의 이름, 가방 주소가 들어 있다", () => {
  const text = unfold(reminder(bag));
  assert.match(text, /SUMMARY:내일 한국 입국\\, 두고 올 약 1개\\, 세관에 물어볼 약 2개\r\n/);
  assert.ok(text.includes("두고 올 약: 이브퀵 두통약 DX\\n세관에 먼저 물어볼 약: 파브론 골드 A\\, 신루루 A 골드 DXα\\n"));
  assert.ok(text.includes(bag.url));
  assert.match(unfold(reminder({ ...bag, stop: [], ask: [] })), /SUMMARY:내일 한국 입국\\, 산 약 다시 보기\r\n/);
});

test("한 줄은 75바이트를 넘지 않고 글자를 가운데서 자르지 않는다", () => {
  const lines = reminder(bag).split("\r\n");
  for (const line of lines) assert.ok(new TextEncoder().encode(line).length <= 75, line);
  assert.ok(!reminder(bag).includes("\uFFFD"));
  assert.ok(lines.some((line) => line.startsWith(" ")));
});

test("전날 저녁 8시가 지났으면 알림을 만들지 않는다", () => {
  assert.equal(reminderTime("2026-12-27", new Date(2026, 11, 26, 20, 0)), null);
  assert.deepEqual(reminderTime("2026-12-27", new Date(2026, 11, 26, 19, 59)), new Date(2026, 11, 26, 20, 0));
  assert.equal(reminderTime("", NOW), null);
});
