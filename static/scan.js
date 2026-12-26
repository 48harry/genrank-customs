/**
 * 상자 바코드로 약을 찾는 창. 카메라는 단추를 누를 때만 켜고, 창을 닫으면 끈다.
 * 찍힌 화면과 고른 사진은 이 기기에서만 읽고 어디로도 보내지 않는다.
 */
import { isEan13, readBarcode } from "./barcode.js";
import { $, el } from "./dom.js";

/** 바코드가 표에 있는 약인지 찾는다. */
export function lookUp(text, codes) {
  const code = text.normalize("NFKC").replace(/\D/g, "");
  if (!isEan13(code)) return { kind: "wrong", code };
  if (codes[code]) return { kind: "known", id: codes[code][0], pack: codes[code][1] };
  // 45와 49로 시작하는 번호가 일본에서 등록한 상품이다.
  return { kind: /^4[59]/.test(code) ? "unknown" : "foreign", code };
}

const OTHER_WAY = "아래에서 사진이나 숫자로도 찾을 수 있어요.";
const TROUBLES = {
  NotAllowedError: "카메라를 허락하지 않아 켜지 못했어요. 브라우저 설정에서 이 사이트의 카메라를 켤 수 있어요.",
  NotFoundError: "이 기기에는 카메라가 없어요.",
  NotReadableError: "다른 앱이 카메라를 쓰고 있어요. 그 앱을 닫고 다시 눌러 주세요.",
  NotSupportedError: "이 앱에서는 카메라를 켤 수 없어요. 크롬이나 사파리에서 열어 주세요.",
};

/** 카메라를 못 켠 까닭과 할 일. name은 getUserMedia가 준 오류 이름이다. */
export function cameraTrouble(name) {
  return `${TROUBLES[name] ?? "카메라를 켜지 못했어요."} ${OTHER_WAY}`;
}

/** 이만큼 지나도 못 읽으면 어떻게 비추면 되는지 알린다. */
const SLOW = 8000;
const PAUSE = 100;
const MAX_WIDTH = 1600;

/**
 * 창을 준비한다. show(product)는 찾은 약을 보여 줄 요소를 돌려주고,
 * byName과 byText는 이름 찾기와 붙여 넣기로 보낸다.
 */
export function setupScan({ codes, show, byName, byText }) {
  const dialog = $("scan");
  const video = $("scan-video");
  const canvas = document.createElement("canvas");
  const say = (text) => ($("scan-say").textContent = text);
  let stream = null;
  let turn = 0;

  function stop() {
    turn += 1;
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    $("scan-view").hidden = true;
  }

  async function start() {
    stop();
    const mine = turn;
    $("scan-result").replaceChildren();
    say("카메라를 켜고 있어요. 허락을 물으면 허용을 눌러 주세요.");
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new DOMException("", "NotSupportedError");
      const opened = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 } },
      });
      // 허락을 기다리는 사이에 창을 닫았으면 켜지 않는다.
      if (mine !== turn) return opened.getTracks().forEach((track) => track.stop());
      stream = opened;
      video.srcObject = stream;
      $("scan-view").hidden = false;
      await zoomIn(stream.getVideoTracks()[0]);
      await video.play();
    } catch (error) {
      if (mine === turn) {
        stop();
        say(cameraTrouble(error.name));
      }
      return;
    }
    say("상자의 바코드를 흰 칸 안에 맞춰 주세요.");
    const read = await reader();
    const began = Date.now();
    let told = false;
    while (mine === turn) {
      const code = await read(frame());
      if (mine !== turn) return;
      if (code) return found(code);
      if (!told && Date.now() - began > SLOW) {
        told = true;
        say("아직 못 읽었어요. 밝은 곳에서 상자를 조금 멀리 들고, 줄이 또렷해질 때까지 기다려 주세요. 바코드 아래 숫자를 넣어도 돼요.");
      }
      await new Promise((done) => setTimeout(done, PAUSE));
    }
  }

  /** 화면에 보이는 만큼만 잘라 낸다. 보이지 않는 곳의 바코드를 읽으면 엉뚱한 약이 나온다. */
  function frame() {
    const [width, height] = [video.videoWidth, video.videoHeight];
    const scale = Math.max(video.clientWidth / width, video.clientHeight / height);
    const [w, h] = [video.clientWidth / scale, video.clientHeight / scale];
    return draw(video, w, h, [(width - w) / 2, (height - h) / 2, w, h]);
  }

  function draw(source, width, height, crop = [0, 0, width, height]) {
    const scale = Math.min(1, MAX_WIDTH / Math.max(width, height));
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    const pen = canvas.getContext("2d", { willReadFrequently: true });
    pen.fillStyle = "#fff";
    pen.fillRect(0, 0, canvas.width, canvas.height);
    pen.drawImage(source, ...crop, 0, 0, canvas.width, canvas.height);
    return canvas;
  }

  /** 읽은 번호의 결과를 보여 준다. 연습용이면 읽은 그림도 함께 보여 준다. */
  function found(text, picture = null) {
    stop();
    const result = lookUp(text, codes);
    const again = (label) => el("button", { type: "button", className: "button second", onclick: start }, label);
    if (result.kind === "known") {
      navigator.vibrate?.(60);
      say(picture ? "연습용 바코드를 읽었어요. 카메라로 찍어도 이렇게 나와요." : "상자를 찾았어요.");
      $("scan-result").replaceChildren(...[picture, show(result), again("다음 상자 찍기")].filter(Boolean));
      return;
    }
    const { code } = result;
    say(
      {
        wrong: "번호가 맞지 않아요. 바코드 아래 숫자 13자리를 다시 봐 주세요.",
        foreign: `${code}번은 일본에서 등록한 상품 번호가 아니에요. 표에는 일본 약만 있어요.`,
        unknown: `${code}번은 표에 없어요. 걸리지 않는다는 뜻은 아니에요. 약 이름이나 성분표 글자로 찾아보세요.`,
      }[result.kind],
    );
    const go = (label, action) =>
      el("button", { type: "button", className: "button second", onclick: () => (dialog.close(), action()) }, label);
    $("scan-result").replaceChildren(
      ...(result.kind === "wrong" ? [] : [go("약 이름으로 찾기", byName), go("성분표 글자로 찾기", byText)]),
      again("다시 찍기"),
    );
  }

  $("scan-open").addEventListener("click", () => {
    dialog.showModal();
    start();
  });
  $("scan-close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", stop);

  $("scan-file").addEventListener("change", async (event) => {
    const [file] = event.target.files;
    event.target.value = "";
    if (!file) return;
    stop();
    $("scan-result").replaceChildren();
    say("사진을 읽고 있어요.");
    const picture = await createImageBitmap(file).catch(() => null);
    const code = picture && (await (await reader())(draw(picture, picture.width, picture.height)));
    if (code) found(code);
    else say("이 사진에서는 바코드를 못 읽었어요. 바코드가 크고 또렷하게 나오게 다시 찍거나, 아래 숫자를 넣어 주세요.");
  });

  $("scan-form").addEventListener("submit", (event) => {
    event.preventDefault();
    found($("scan-number").value);
  });

  /* 약 상자가 없는 사람도 카메라로 찍은 것과 같은 길로 읽어 본다. */
  $("scan-practice").addEventListener("click", async () => {
    stop();
    const picture = el("img", { src: $("scan-practice").dataset.src, alt: "연습용 바코드" });
    await picture.decode().catch(() => null);
    const code = picture.naturalWidth && readBarcode(pixels(draw(picture, picture.naturalWidth, picture.naturalHeight)));
    if (code) found(code, picture);
    else say("연습용 바코드를 불러오지 못했어요. 인터넷을 확인하고 다시 눌러 주세요.");
  });
}

/** 바짝 대면 초점이 안 맞는 휴대폰이 많다. 되는 기기에서는 두 배로 당겨 조금 떨어져서 찍게 한다. */
async function zoomIn(track) {
  const most = track.getCapabilities?.().zoom?.max ?? 1;
  const zoom = (track.getSettings().zoom ?? 1) * 2;
  if (zoom <= most) await track.applyConstraints({ advanced: [{ zoom }] }).catch(() => {});
}

const pixels = (canvas) => canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height);

/** 읽는 함수를 고른다. 브라우저에 든 기능이 있으면 먼저 쓰고, 못 읽으면 직접 읽는다. */
async function reader() {
  const formats = (await globalThis.BarcodeDetector?.getSupportedFormats().catch(() => [])) ?? [];
  const native = formats.includes("ean_13") ? new BarcodeDetector({ formats: ["ean_13"] }) : null;
  return async (canvas) => {
    const [seen] = (await native?.detect(canvas).catch(() => [])) ?? [];
    return seen?.rawValue ?? readBarcode(pixels(canvas));
  };
}
