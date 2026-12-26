/** 화면을 다루는 작은 도구. */

export const $ = (id) => document.getElementById(id);

/** 요소를 만든다. 글자는 늘 textContent로 넣는다. */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null));
  return node;
}
