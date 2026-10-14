import { describe, it, expect } from "vitest";
import { setActiveIndex, openLightbox, closeLightbox } from "../src/slideshow.js";

describe("slideshow", () => {
  it("setActiveIndex 切換 is-active 並更新進度", () => {
    document.body.innerHTML = `
      <div id="root">
        <span data-progress></span>
        <section data-chapter></section>
        <section data-chapter></section>
        <section data-chapter></section>
      </div>`;
    const root = document.getElementById("root");
    const res = setActiveIndex(root, 1);
    const sections = root.querySelectorAll("[data-chapter]");
    expect(res).toEqual({ index: 1, count: 3 });
    expect(sections[1].classList.contains("is-active")).toBe(true);
    expect(sections[0].classList.contains("is-active")).toBe(false);
    expect(root.querySelector("[data-progress]").textContent).toBe("第 2 / 3 章");
  });

  it("openLightbox 寫入 QR 並開啟", () => {
    document.body.innerHTML = `<div id="lb"><div data-lightbox-qr></div></div>`;
    const lb = document.getElementById("lb");
    openLightbox(lb, "<svg>qr</svg>");
    expect(lb.classList.contains("is-open")).toBe(true);
    expect(lb.getAttribute("aria-hidden")).toBe("false");
    expect(lb.querySelector("[data-lightbox-qr]").innerHTML).toContain("qr");
  });

  it("closeLightbox 關閉", () => {
    document.body.innerHTML = `<div id="lb" class="is-open" aria-hidden="false"></div>`;
    const lb = document.getElementById("lb");
    closeLightbox(lb);
    expect(lb.classList.contains("is-open")).toBe(false);
    expect(lb.getAttribute("aria-hidden")).toBe("true");
  });
});
