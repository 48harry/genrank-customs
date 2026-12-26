/** 지금 보는 기록이 가장 새것인지 확인한다. 늦거나 실패하면 화면에 알린다. */

const TWO_DAYS = 2 * 24 * 60 * 60 * 1000;

/**
 * 확인한 결과를 화면에 적을 말과 누를 것으로 바꾼다.
 * 결과는 status.json의 내용이거나 asking, slow, offline, failed 가운데 하나다.
 */
export function notice(result, shownWeek, now) {
  const kept = `지금 보이는 것은 ${shownWeek} 측정 기록이다.`;
  if (result === "asking") return say("새 측정이 나왔는지 확인하고 있다.");
  if (result === "slow") {
    return say("새 측정이 나왔는지 확인하는 일이 늦어지고 있다. 약 찾기는 바로 쓸 수 있다.");
  }
  if (result === "offline") {
    return say(`인터넷이 끊겨 새 측정이 나왔는지 확인하지 못했다. ${kept}`, "retry");
  }
  if (result === "failed") return say(`새 측정이 나왔는지 확인하지 못했다. ${kept}`, "retry");

  if (result.week_start > shownWeek) {
    return say(`새 측정 ${result.week_start} 기록이 나왔다.`, "reload");
  }
  if (!result.checked_at) return say(`저장된 ${shownWeek} 기록을 보여 준다.`);
  const when = koreanTime(result.checked_at);
  if (!result.ok) {
    return say(`${when}에 GenRank.com이 답하지 않아 새 측정을 확인하지 못했다. ${kept}`);
  }
  if (now - Date.parse(result.checked_at) > TWO_DAYS) {
    return say(`${when} 뒤로 새 측정을 확인하지 못하고 있다. ${kept}`);
  }
  return say(`${when}에 확인한 가장 새 측정이다.`);
}

/** 상태를 받아 온다. 늦으면 onSlow를 부르고, 끝내 못 받으면 failed를 돌려준다. */
export async function fetchStatus(
  url,
  { fetcher = fetch, slowAfter = 3000, limit = 12000, onSlow = () => {} } = {},
) {
  const stop = new AbortController();
  const timers = [setTimeout(onSlow, slowAfter), setTimeout(() => stop.abort(), limit)];
  try {
    const response = await fetcher(url, { cache: "no-store", signal: stop.signal });
    const status = response.ok ? await response.json() : null;
    return status?.week_start ? status : "failed";
  } catch {
    return "failed";
  } finally {
    timers.forEach(clearTimeout);
  }
}

/** data-check가 붙은 줄마다 지금 상태를 적는다. 처음에는 만들 때 적은 말이 들어 있다. */
export async function showStatus(places = document.querySelectorAll("[data-check]")) {
  const { check: url, week } = places[0].dataset;
  const show = (result) => {
    const { text, action } = notice(result, week, Date.now());
    for (const place of places) {
      if (place.textContent !== text) place.replaceChildren(text, ...(action ? [button(action)] : []));
    }
  };
  const ask = async () => {
    const result = await fetchStatus(url, { onSlow: () => show("slow") });
    show(result === "failed" && !navigator.onLine ? "offline" : result);
  };
  const button = (action) => {
    const made = document.createElement("button");
    Object.assign(made, { type: "button", className: "link" });
    made.textContent = action === "reload" ? "새 기록으로 열기" : "다시 확인";
    made.onclick = () => (action === "reload" ? location.reload() : (show("asking"), ask()));
    return made;
  };
  await ask();
}

const say = (text, action = null) => ({ text, action });

function koreanTime(text) {
  const time = new Date(Date.parse(text) + 9 * 60 * 60 * 1000);
  const two = (number) => String(number).padStart(2, "0");
  const clock = `${two(time.getUTCHours())}:${two(time.getUTCMinutes())}`;
  return `${time.getUTCMonth() + 1}월 ${time.getUTCDate()}일 ${clock}`;
}
