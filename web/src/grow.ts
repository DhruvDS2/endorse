import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { useNavigate } from "react-router-dom";
import { useShell } from "./shell";

type Box = { top: number; left: number; width: number; height: number };

const root = document.documentElement;

export const returning = { id: "" };
let restoration: ScrollRestoration | null = null;

// While a case is open from the inbox, the app puts the inbox scroll back itself, so the browser must not.
export function holdScroll() {
  restoration ??= history.scrollRestoration;
  history.scrollRestoration = "manual";
}

export function releaseScroll() {
  if (restoration) history.scrollRestoration = restoration;
  restoration = null;
}

export const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
export const rowButton = (id: string) => document.querySelector<HTMLElement>(`tr[data-case="${CSS.escape(id)}"] button`);

// The row's on-screen box, cut to its scrolling table; null when it is off screen.
function rowBox(id: string): Box | null {
  const row = document.querySelector(`tr[data-case="${CSS.escape(id)}"]`);
  if (!row) return null;
  const r = row.getBoundingClientRect();
  const wrap = row.closest(".table-wrap")?.getBoundingClientRect() ?? r;
  const left = Math.max(r.left, wrap.left);
  const right = Math.min(r.right, wrap.right);
  return r.bottom > 0 && r.top < innerHeight ? { top: r.top, left, width: right - left, height: r.height } : null;
}

// Lift the sheet out of the page and show the held inbox under it.
function pin(sheet: HTMLElement, body: HTMLElement) {
  const width = body.offsetWidth;
  root.dataset.grow = "";
  Object.assign(sheet.style, { position: "fixed", zIndex: "4", margin: "0", minHeight: "0", overflow: "hidden" });
  Object.assign(body.style, { position: "relative", width: `${width}px` });
}

function unpin(sheet: HTMLElement, body: HTMLElement) {
  delete root.dataset.grow;
  sheet.removeAttribute("style");
  body.removeAttribute("style");
}

// Move the sheet from one box to another. The body is held still at `anchor` while the sheet's edges move.
// The sheet is a white card only while it moves: it tints in over the first 100ms and out over the last 100ms.
function morph(sheet: HTMLElement, body: HTMLElement, from: Box, to: Box, anchor: Box, open: boolean) {
  const css = getComputedStyle(root);
  const easing = css.getPropertyValue("--ease-out").trim();
  const solid = { backgroundColor: css.getPropertyValue("--card").trim(), boxShadow: `inset 0 0 0 1px ${css.getPropertyValue("--border").trim()}` };
  const clear = { backgroundColor: "transparent", boxShadow: "inset 0 0 0 1px transparent" };
  const tint = (duration: number) => sheet.animate([clear, { ...solid, offset: 100 / duration }, { ...solid, offset: 1 - 100 / duration }, clear], { duration, fill: "backwards" });
  const box = (b: Box, radius: number) => ({ top: `${b.top}px`, left: `${b.left}px`, width: `${b.width}px`, height: `${b.height}px`, borderRadius: `${radius}px` });
  const shift = (b: Box) => ({ top: `${anchor.top - b.top}px`, left: `${anchor.left - b.left}px` });
  const time = (duration: number, delay = 0, fill: FillMode = "both") => ({ duration, delay, easing, fill });
  return open
    ? [
        sheet.animate([box(from, 12), box(to, 16)], time(260)),
        body.animate([shift(from), shift(to)], time(260)),
        tint(300),
        // These end on the body's own styles, so they hold only their start. One still holding "none" after it ends
        // would keep a transform on the body and trap fixed children (the timeline popup) inside it.
        body.animate({ opacity: [0, 1] }, time(160, 110, "backwards")),
        body.animate({ transform: ["translateY(6px)", "none"] }, time(240, 110, "backwards")),
      ]
    : [
        sheet.animate([box(from, 16), box(to, 12)], time(260)),
        body.animate([shift(from), shift(to)], time(260)),
        tint(260),
        body.animate({ opacity: [1, 0] }, time(110)),
        body.animate({ transform: ["none", "translateY(6px)"] }, time(160)),
      ];
}

// Inbox row -> case sheet. The sheet starts on the clicked row and grows to fill the content area; Back or Esc runs it in reverse.
export function useGrow(id: string) {
  const { held, origin, setOrigin, suffix } = useShell();
  const navigate = useNavigate();
  const sheet = useRef<HTMLElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const back = useRef<HTMLButtonElement>(null);
  const anims = useRef<Animation[]>([]);
  const closing = useRef(false);
  const [grown, setGrown] = useState(held);

  useLayoutEffect(() => {
    back.current!.focus({ preventScroll: true });
    if (!grown || !origin) return;
    const s = sheet.current!;
    const b = body.current!;
    const area = s.getBoundingClientRect();
    const pageTop = area.top + scrollY;
    pin(s, b);
    scrollTo(0, origin.scroll);
    const row = rowBox(id);
    if (!row) {
      unpin(s, b);
      setGrown(false);
      setOrigin(null);
      return;
    }
    const top = Math.max(pageTop - scrollY, 0);
    const to = { top, left: area.left, width: area.width, height: innerHeight - top };
    anims.current = morph(s, b, row, to, to, true);
    anims.current[0].onfinish = () => {
      anims.current.slice(0, 2).forEach((a) => a.cancel());
      anims.current = [];
      unpin(s, b);
      s.style.minHeight = `${to.height}px`;
      scrollTo(0, pageTop - top);
    };
    return () => {
      anims.current.splice(0).forEach((a) => a.cancel());
      unpin(s, b);
    };
  }, []);

  const close = useCallback(() => {
    if (closing.current) return;
    closing.current = true;
    returning.id = id;
    const running = anims.current;
    if (running.length) {
      running.forEach((a) => a.reverse());
      running[0].onfinish = () => navigate(-1);
      return;
    }
    if (!held || !origin || reduced()) return navigate(`/inbox${suffix}`);
    const s = sheet.current!;
    const b = body.current!;
    const r = s.getBoundingClientRect();
    const top = Math.max(r.top, 0);
    const from = { top, left: r.left, width: r.width, height: Math.min(r.bottom, innerHeight) - top };
    [s, b].forEach((el) => el.getAnimations().forEach((a) => a.cancel()));
    pin(s, b);
    scrollTo(0, origin.scroll);
    const row = rowBox(id);
    if (!row) {
      unpin(s, b);
      flushSync(() => setOrigin(null));
      return navigate(`/inbox${suffix}`);
    }
    anims.current = morph(s, b, from, row, r, false);
    anims.current[0].onfinish = () => navigate(-1);
  }, [held, origin, suffix, id, navigate, setOrigin]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !e.defaultPrevented && !(e.target as Element).closest?.("input, select, textarea")) close();
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, [close]);

  return { sheet, body, back, close, grown };
}
