import assert from "node:assert/strict";
import { test } from "node:test";
import { cameraTrouble, lookUp } from "../../static/scan.js";

const codes = { 4987300058817: ["eve-quick-dx", "20정"] };

test("표에 있는 번호는 약과 포장을 알려 준다", () => {
  assert.deepEqual(lookUp("4987300058817", codes), { kind: "known", id: "eve-quick-dx", pack: "20정" });
});

test("사람이 띄어 적거나 전각으로 적은 번호도 읽는다", () => {
  assert.equal(lookUp(" 4 987300 058817 ", codes).id, "eve-quick-dx");
  assert.equal(lookUp("４９８７３０００５８８１７", codes).id, "eve-quick-dx");
});

test("표에 없는 번호와 잘못 적은 번호를 가른다", () => {
  assert.equal(lookUp("4987107600042", codes).kind, "unknown");
  assert.equal(lookUp("8801056038861", codes).kind, "foreign");
  for (const wrong of ["4987300058818", "123", "", "이브"]) assert.equal(lookUp(wrong, codes).kind, "wrong");
});

test("카메라를 못 쓰는 까닭마다 할 일을 알려 준다", () => {
  assert.match(cameraTrouble("NotAllowedError"), /허락/);
  assert.match(cameraTrouble("NotFoundError"), /카메라가 없/);
  assert.match(cameraTrouble("NotReadableError"), /다른 앱/);
  assert.match(cameraTrouble("NotSupportedError"), /이 앱에서는/);
  for (const name of ["NotAllowedError", "NotFoundError", "NotReadableError", "NotSupportedError", "AbortError"]) {
    assert.match(cameraTrouble(name), /사진이나 숫자/);
  }
});
