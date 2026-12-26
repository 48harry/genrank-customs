/**
 * 사진에서 약 상자의 바코드(EAN-13, 일본 이름으로 JAN)를 읽는다.
 * 아이폰 사파리에는 바코드를 읽는 기능이 없어 직접 읽는다. 사진은 이 기기 밖으로 나가지 않는다.
 */

/** 숫자마다 흰 줄과 검은 줄 네 개의 굵기. 왼쪽 절반은 흰 줄부터, 오른쪽 절반은 검은 줄부터 시작한다. */
const WIDTHS = ["3211", "2221", "2122", "1411", "1132", "1231", "1114", "1312", "1213", "3112"].map(
  (text) => [...text].map(Number),
);
/** 맨 앞 숫자는 줄로 그리지 않고, 왼쪽 여섯 숫자 가운데 뒤집어 그린 자리(1)로 나타낸다. */
const FLIPS = "000000 001011 001101 001110 010011 011001 011100 010101 010110 011010".split(" ");
/** 시작 3, 왼쪽 24, 가운데 5, 오른쪽 24, 끝 3. 굵기를 모두 더하면 95칸이다. */
const RUNS = 59;
const MODULES = 95;
/** 숫자 하나의 굵기가 표와 이보다 더 다르면 읽지 않는다. 단위는 칸이다. */
const MAX_ERROR = 1.6;
const LINES = 25;

/** 검사 숫자까지 맞는 13자리 번호인지. */
export function isEan13(code) {
  if (!/^\d{13}$/.test(code)) return false;
  return [...code].reduce((sum, digit, i) => sum + digit * (i % 2 ? 3 : 1), 0) % 10 === 0;
}

/**
 * ImageData처럼 생긴 사진에서 번호를 읽는다. 못 읽으면 null이다.
 * 틀린 번호는 틀린 판정이 되므로, 서로 다른 두 줄이 같은 번호로 읽혀야 답한다.
 */
export function readBarcode({ data, width, height }) {
  for (const [length, across, step, jump] of [
    [width, height, 4, width * 4],
    [height, width, width * 4, 4],
  ]) {
    const votes = new Map();
    for (let i = 1; i <= LINES; i++) {
      // 가운데부터 바깥으로 훑는다. 바코드는 대개 가운데에 있다.
      const offset = (Math.floor(i / 2) * (i % 2 ? 1 : -1)) / (LINES + 1);
      const code = readLine(brightness(data, length, step, jump, Math.round(across * (0.5 + offset)), across));
      if (!code) continue;
      votes.set(code, (votes.get(code) ?? 0) + 1);
      if (votes.get(code) === 2) return code;
    }
  }
  return null;
}

/** 줄 하나의 밝기. 이웃한 세 줄을 더해 잡음을 줄인다. */
function brightness(data, length, step, jump, at, across) {
  const line = new Float32Array(length);
  for (const row of [at - 1, at, at + 1]) {
    const start = Math.min(Math.max(row, 0), across - 1) * jump;
    for (let i = 0, p = start; i < length; i++, p += step) {
      line[i] += data[p] * 0.3 + data[p + 1] * 0.59 + data[p + 2] * 0.11;
    }
  }
  return line;
}

function readLine(line) {
  const edges = findEdges(line);
  return decode(edges) ?? decode(edges.map(({ at, dark }) => ({ at: -at, dark: !dark })).reverse());
}

/** 밝기가 바뀌는 자리. 둘레의 밝기 가운데를 기준으로 삼아 한쪽이 어두운 사진도 나눈다. */
function findEdges(line) {
  const reach = Math.max(8, Math.round(line.length / 22));
  const [low, high] = [extremes(line, reach, Math.min), extremes(line, reach, Math.max)];
  const contrast = high.reduce((most, value, i) => Math.max(most, value - low[i]), 0);
  const level = (i) => (high[i] - low[i] < contrast / 5 ? low[i] - 1 : (high[i] + low[i]) / 2);
  const edges = [];
  for (let i = 1; i < line.length; i++) {
    const [before, after] = [line[i - 1] - level(i - 1), line[i] - level(i)];
    if (before < 0 === after < 0) continue;
    // 두 점 사이의 어디에서 바뀌었는지까지 셈한다. 한 칸이 두 점뿐인 사진도 읽으려면 있어야 한다.
    edges.push({ at: i - 1 + before / (before - after), dark: after < 0 });
  }
  return edges;
}

/** 자리마다 앞뒤 reach 안에서 가장 어둡거나 밝은 값. */
function extremes(line, reach, pick) {
  const blocks = [];
  for (let i = 0; i < line.length; i += reach) blocks.push(line.subarray(i, i + reach).reduce((a, b) => pick(a, b)));
  return line.map((_, i) => {
    const block = Math.floor(i / reach);
    return pick(blocks[block], blocks[block - 1] ?? blocks[block], blocks[block + 1] ?? blocks[block]);
  });
}

/** 줄 굵기의 이어진 59개가 바코드인지 앞에서부터 맞춰 본다. */
function decode(edges) {
  for (let i = 0; i + RUNS < edges.length; i++) {
    if (!edges[i].dark) continue;
    const module = (edges[i + RUNS].at - edges[i].at) / MODULES;
    const quiet = (a, b) => !edges[a] || !edges[b] || edges[b].at - edges[a].at > module * 3;
    if (module < 1 || !quiet(i - 1, i) || !quiet(i + RUNS, i + RUNS + 1)) continue;
    const runs = [];
    for (let k = i; k < i + RUNS; k++) runs.push((edges[k + 1].at - edges[k].at) / module);
    const code = decodeRuns(runs);
    if (code) return code;
  }
  return null;
}

function decodeRuns(runs) {
  const guards = [0, 1, 2, 27, 28, 29, 30, 31, 56, 57, 58];
  if (guards.some((k) => runs[k] < 0.3 || runs[k] > 2)) return null;
  // 잉크가 번지거나 사진이 어두우면 검은 줄이 모두 같은 만큼 굵어진다. 굵기를 아는 줄로 그만큼을 잰다.
  const average = (list) => list.reduce((sum, k) => sum + runs[k], 0) / list.length;
  const ink = (average([0, 2, 28, 30, 56, 58]) - average([1, 27, 29, 31, 57])) / 2;
  const width = (k) => runs[k] - (k % 2 === 0 ? ink : -ink);

  let digits = "";
  let flips = "";
  for (let n = 0; n < 12; n++) {
    const start = n < 6 ? 3 + n * 4 : 8 + n * 4;
    const four = [0, 1, 2, 3].map((k) => width(start + k));
    const digit = readDigit(four);
    const flipped = n < 6 ? readDigit([...four].reverse()) : null;
    const best = !flipped || (digit && digit.error <= flipped.error) ? digit : flipped;
    if (!best) return null;
    digits += best.value;
    if (n < 6) flips += best === digit ? "0" : "1";
  }
  const code = `${FLIPS.indexOf(flips)}${digits}`;
  return isEan13(code) ? code : null;
}

function readDigit(four) {
  const scale = 7 / four.reduce((sum, width) => sum + width, 0);
  if (scale < 0.75 || scale > 1.35) return null;
  const [best, next] = WIDTHS.map((widths, value) => ({
    value,
    error: widths.reduce((sum, width, i) => sum + Math.abs(width - four[i] * scale), 0),
  })).sort((a, b) => a.error - b.error);
  return best.error < MAX_ERROR && next.error - best.error > 0.25 ? best : null;
}
