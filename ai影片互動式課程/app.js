import { CHAPTER_COUNT } from "./src/course-data.js";
import { buildPromptUrl } from "./src/qr-url.js";
import { nextIndex, prevIndex } from "./src/navigation.js";
import { renderQrSvg } from "./src/qr.js";
import { setActiveIndex, openLightbox, closeLightbox } from "./src/slideshow.js";

const root = document.getElementById("slideshow");
const lightbox = document.getElementById("lightbox");
const caption = lightbox.querySelector("[data-lightbox-caption]");
const btnPrev = root.querySelector('[data-nav="prev"]');
const btnNext = root.querySelector('[data-nav="next"]');

let current = 0;

function render() {
  const { index } = setActiveIndex(root, current);
  btnPrev.disabled = index === 0;
  btnNext.disabled = index === CHAPTER_COUNT - 1;
}

function go(delta) {
  current = delta > 0 ? nextIndex(current, CHAPTER_COUNT) : prevIndex(current, CHAPTER_COUNT);
  render();
}

btnPrev.addEventListener("click", () => go(-1));
btnNext.addEventListener("click", () => go(1));
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { closeLightbox(lightbox); return; }
  if (lightbox.classList.contains("is-open")) return;
  if (e.key === "ArrowRight") go(1);
  if (e.key === "ArrowLeft") go(-1);
});

render();

root.querySelectorAll("[data-qr]").forEach((el) => {
  let svg = "";
  try {
    svg = renderQrSvg(window.qrcode, buildPromptUrl(window.location.origin, el.dataset.qr));
    el.innerHTML = svg;
  } catch (err) {
    el.textContent = "QR 產生失敗";
    console.error("QR 產生失敗", err);
    return;
  }
  const open = () => {
    if (caption) caption.textContent = `${el.dataset.promptLabel || ""}｜掃描後可取得提示詞｜點畫面任一處關閉`;
    openLightbox(lightbox, svg);
  };
  el.addEventListener("click", open);
  el.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      open();
    }
  });
});

lightbox.addEventListener("click", () => closeLightbox(lightbox));

const video = document.getElementById("introVideo");
const hint = document.querySelector("[data-video-hint]");
if (video && hint) {
  const showHint = () => { hint.hidden = false; };
  const hideHint = () => { hint.hidden = true; };
  video.addEventListener("loadeddata", hideHint);
  video.addEventListener("canplay", hideHint);
  video.addEventListener("error", showHint);
  video.querySelectorAll("source").forEach((s) => s.addEventListener("error", showHint));
  if (video.readyState >= 2) hideHint();
}
