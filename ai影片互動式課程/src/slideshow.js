import { formatProgress } from "./navigation.js";

export function setActiveIndex(root, index) {
  const sections = root.querySelectorAll("[data-chapter]");
  sections.forEach((s, i) => s.classList.toggle("is-active", i === index));
  const counter = root.querySelector("[data-progress]");
  if (counter) counter.textContent = formatProgress(index, sections.length);
  return { index, count: sections.length };
}

export function openLightbox(lightboxEl, svgHtml) {
  const canvas = lightboxEl.querySelector("[data-lightbox-qr]");
  if (canvas) canvas.innerHTML = svgHtml;
  lightboxEl.classList.add("is-open");
  lightboxEl.setAttribute("aria-hidden", "false");
  if (typeof lightboxEl.focus === "function") lightboxEl.focus();
}

export function closeLightbox(lightboxEl) {
  lightboxEl.classList.remove("is-open");
  lightboxEl.setAttribute("aria-hidden", "true");
}
