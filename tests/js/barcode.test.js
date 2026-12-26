import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { isEan13, readBarcode } from "../../static/barcode.js";

const products = JSON.parse(readFileSync("data/products.json", "utf-8")).products;
const CODES = products.flatMap(({ jan = [] }) => jan.map(({ code }) => code));
const EVE = "4987300058817";

/** 표준(GS1)의 표에서 칸 95개를 만든다. 읽는 쪽과 다른 방식으로 적어 같은 실수를 하지 않게 한다. */
function modules(code) {
  const L = "0001101 0011001 0010011 0111101 0100011 0110001 0101111 0111011 0110111 0001011".split(" ");
  const R = L.map((bits) => bits.replace(/./g, (bit) => (bit === "0" ? "1" : "0")));
  const G = R.map((bits) => [...bits].reverse().join(""));
  const PARITY = "LLLLLL LLGLGG LLGGLG LLGGGL LGLLGG LGGLLG LGGGLL LGLGLG LGLGGL LGGLGL".split(" ");
  const [first, ...rest] = [...code].map(Number);
  const left = rest.slice(0, 6).map((n, i) => (PARITY[first][i] === "L" ? L : G)[n]);
  const right = rest.slice(6).map((n) => R[n]);
  return `101${left.join("")}01010${right.join("")}101`;
}

/** 같은 난수를 쓰는 잡음. 시험이 돌 때마다 결과가 달라지지 않게 한다. */
function dice(seed) {
  return () => {
    seed = (seed * 1664525 + 1013904223) % 4294967296;
    return seed / 4294967296;
  };
}

/** 바코드 사진을 흉내 낸다. angle은 도, blur는 흐린 정도(점), light는 밝은 쪽과 어두운 쪽의 차이다. */
function picture(code, { module = 3, angle = 0, blur = 0, noise = 0, light = 0, ink = 0, dark = 20, paper = 235, width = 560, height = 130, seed = 1, cut = 0 } = {}) {
  const bits = modules(code);
  const data = new Uint8ClampedArray(width * height * 4);
  const random = dice(seed);
  const [sin, cos] = [Math.sin((angle * Math.PI) / 180), Math.cos((angle * Math.PI) / 180)];
  const tall = 62 * module;
  const black = (x, y) => {
    const u = ((x - width / 2) * cos + (y - height / 2) * sin) / module + 47.5;
    const v = -(x - width / 2) * sin + (y - height / 2) * cos;
    if (Math.abs(v) > tall / 2 || u < cut || u >= 95) return 0;
    // ink만큼 검은 줄이 번져 굵어진다.
    return bits[Math.floor(u)] === "1" || bits[Math.floor(u - ink)] === "1" || bits[Math.floor(u + ink)] === "1" ? 1 : 0;
  };
  const steps = blur ? [-1, -0.6, -0.2, 0.2, 0.6, 1] : [-0.25, 0.25];
  const spread = blur || 1;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      let sum = 0;
      for (const dx of steps) sum += black(x + 0.5 + dx * spread, y + 0.5);
      const ratio = sum / steps.length;
      const shade = 1 - (light * x) / width;
      const value = (paper + (dark - paper) * ratio) * shade + (random() - 0.5) * noise;
      data.set([value, value, value, 255], (y * width + x) * 4);
    }
  }
  return { data, width, height };
}

test("표에 있는 번호를 모두 읽는다", () => {
  assert.ok(CODES.length >= 21);
  for (const code of CODES) assert.equal(readBarcode(picture(code, { module: 2, width: 230, height: 24 })), code);
});

for (const [name, options] of Object.entries({
  "작게 찍혀도": { module: 1.7 },
  "크게 찍혀도": { module: 5.6 },
  "비스듬해도": { angle: 14 },
  "거꾸로 들어도": { angle: 180 },
  "세로로 들어도": { angle: 90, module: 2.6, width: 200, height: 300 },
  "초점이 흐려도": { module: 4, blur: 2.4 },
  "잡음이 많아도": { module: 3, noise: 90 },
  "한쪽이 어두워도": { module: 3, light: 0.65 },
  "전체가 어둡고 흐릿해도": { module: 3, dark: 40, paper: 95, noise: 12, blur: 1.2 },
  "잉크가 번져 줄이 굵어도": { module: 4, ink: 0.3 },
})) {
  test(`${name} 읽는다`, () => assert.equal(readBarcode(picture(EVE, options)), EVE));
}

test("바코드가 없거나 잘렸거나 검사 숫자가 틀리면 읽지 않는다", () => {
  assert.equal(readBarcode(picture(EVE, { module: 0.01 })), null);
  assert.equal(readBarcode(picture(EVE, { module: 0.01, noise: 255 })), null);
  assert.equal(readBarcode(picture(EVE, { cut: 12 })), null);
  assert.equal(readBarcode(picture("4987300058818")), null);
});

test("망가진 사진에서 다른 번호를 지어내지 않는다", () => {
  let read = 0;
  for (let seed = 1; seed <= 60; seed++) {
    const code = CODES[seed % CODES.length];
    const options = { module: 1.5 + (seed % 5) * 0.4, noise: 60 + seed * 3, blur: (seed % 4) * 0.8, angle: (seed % 7) * 6, width: 400, height: 90, seed };
    const found = readBarcode(picture(code, options));
    if (found) read += 1;
    assert.ok(found === null || found === code, `${code} → ${found}`);
  }
  assert.ok(read > 10, `읽은 수 ${read}`);
});

test("번호의 검사 숫자를 확인한다", () => {
  assert.equal(isEan13(EVE), true);
  for (const wrong of ["4987300058818", "498730005881", "49873000588170", "이브", ""]) assert.equal(isEan13(wrong), false);
});
