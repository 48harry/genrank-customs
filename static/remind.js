/** 귀국 전날 저녁에 울리는 캘린더 파일(iCalendar, RFC 5545)을 만든다. 서버를 거치지 않는다. */

const HOUR = 20;
const LINE = 75;

/** 알림이 울릴 때. day는 귀국하는 날(2026-12-30)이다. 이미 지났거나 날짜가 아니면 null이다. */
export function reminderTime(day, now = new Date()) {
  const [year, month, date] = day.split("-").map(Number);
  const time = new Date(year, month - 1, date - 1, HOUR);
  return time > now ? time : null;
}

/** 캘린더 파일의 내용. stop과 ask는 약 이름 목록이고 url은 가방 주소다. */
export function reminder({ day, stop, ask, url, now = new Date() }) {
  const parts = [
    stop.length ? `두고 올 약 ${stop.length}개` : "",
    ask.length ? `세관에 물어볼 약 ${ask.length}개` : "",
  ].filter(Boolean);
  const title = ["내일 한국 입국", ...(parts.length ? parts : ["산 약 다시 보기"])].join(", ");
  const body = [
    stop.length ? `두고 올 약: ${stop.join(", ")}` : "",
    ask.length ? `세관에 먼저 물어볼 약: ${ask.join(", ")}` : "",
    `가방 보기: ${url}`,
    "최종 판단은 세관이 한다.",
  ];
  const stamp = now.toISOString().replace(/[-:]|\.\d+/g, "");
  return [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//genrank-customs//KO",
    "BEGIN:VEVENT",
    `UID:${stamp}@genrank-customs`,
    `DTSTAMP:${stamp}`,
    // 시간대를 적지 않으면 휴대폰이 있는 곳의 시각으로 울린다.
    `DTSTART:${localTime(reminderTime(day, now))}`,
    "DURATION:PT15M",
    `SUMMARY:${escaped(title)}`,
    `DESCRIPTION:${escaped(body.filter(Boolean).join("\n"))}`,
    `URL:${url}`,
    "BEGIN:VALARM",
    "ACTION:DISPLAY",
    "TRIGGER:PT0S",
    `DESCRIPTION:${escaped(title)}`,
    "END:VALARM",
    "END:VEVENT",
    "END:VCALENDAR",
  ]
    .map((line) => `${fold(line)}\r\n`)
    .join("");
}

const escaped = (text) => text.replace(/[\\;,]/g, "\\$&").replaceAll("\n", "\\n");

function localTime(time) {
  const two = (number) => String(number).padStart(2, "0");
  return `${time.getFullYear()}${two(time.getMonth() + 1)}${two(time.getDate())}T${two(time.getHours())}0000`;
}

/** 한 줄은 75바이트까지다. 넘치면 줄을 바꾸고 빈칸 하나로 잇는다. 한글 한 글자는 3바이트다. */
function fold(line) {
  const encoder = new TextEncoder();
  let size = 0;
  let folded = "";
  for (const letter of line) {
    const bytes = encoder.encode(letter).length;
    if (size + bytes > LINE) {
      folded += "\r\n ";
      size = 1;
    }
    folded += letter;
    size += bytes;
  }
  return folded;
}
