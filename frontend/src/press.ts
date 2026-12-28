/** Makes every button answer the finger: it gives under the press and springs back. The styles are in styles.css. */

const PRESSED = ".button, .term, .choice";
const HELD = 90; // so that a quick tap is still seen

let now: { element: HTMLElement; since: number } | null = null;

function down(element: HTMLElement) {
  const { width, height } = element.getBoundingClientRect();
  // The same few pixels for a small button and a wide one.
  element.style.setProperty("--give", String(Math.min(0.985, Math.max(0.9, 1 - 8 / (width + height)))));
  element.dataset.pressed = "";
  now = { element, since: performance.now() };
}

function up() {
  if (!now) return;
  const { element, since } = now;
  now = null;
  setTimeout(() => delete element.dataset.pressed, Math.max(0, HELD - (performance.now() - since)));
}

const target = (event: Event) => {
  const found = (event.target as Element | null)?.closest?.<HTMLElement>(PRESSED);
  return found && !found.matches(":disabled") ? found : null;
};

export function listenForPresses() {
  document.addEventListener("pointerdown", (event) => {
    const found = event.button === 0 && target(event);
    if (found) down(found);
  });
  document.addEventListener("keydown", (event) => {
    if (event.repeat || (event.key !== "Enter" && event.key !== " ")) return;
    const found = target(event);
    if (found) down(found);
  });
  for (const end of ["pointerup", "pointercancel", "keyup", "dragstart"]) document.addEventListener(end, up);
  window.addEventListener("blur", up);
}
