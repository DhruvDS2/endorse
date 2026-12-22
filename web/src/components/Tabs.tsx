import { KeyboardEvent, ReactNode, useLayoutEffect, useRef, useState } from "react";
import { reduced } from "../grow";

type Tab = { id: string; label: string; panel: ReactNode };

const MOVES: Record<string, (i: number, n: number) => number> = {
  ArrowRight: (i, n) => (i + 1) % n,
  ArrowLeft: (i, n) => (i - 1 + n) % n,
  Home: () => 0,
  End: (_, n) => n - 1,
};

// Tabs over one shared box: a lime pill slides to the active tab, the box eases to the new panel's height,
// and the new panel rises in. The old panel just goes; there is no exit animation.
export default function Tabs({ name, label, tabs }: { name: string; label: string; tabs: Tab[] }) {
  const [active, setActive] = useState(tabs[0].id);
  const [moved, setMoved] = useState(false);
  const [pill, setPill] = useState<{ x: number; w: number } | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const from = useRef(0);

  useLayoutEffect(() => {
    const el = list.current!;
    const place = () => {
      const tab = el.querySelector<HTMLElement>('[aria-selected="true"]')!;
      setPill({ x: tab.offsetLeft, w: tab.offsetWidth });
    };
    place();
    const watch = new ResizeObserver(place);
    watch.observe(el);
    return () => watch.disconnect();
  }, [active]);

  useLayoutEffect(() => {
    const to = box.current!.offsetHeight;
    if (from.current && from.current !== to && !reduced()) {
      const easing = getComputedStyle(document.documentElement).getPropertyValue("--ease-out").trim();
      box.current!.animate({ height: [`${from.current}px`, `${to}px`], overflow: ["hidden", "hidden"] }, { duration: 240, easing });
    }
    from.current = 0;
  }, [active]);

  const select = (id: string) => {
    if (id === active) return;
    from.current = box.current!.offsetHeight;
    setMoved(true);
    setActive(id);
  };

  const onKeyDown = (e: KeyboardEvent) => {
    const move = MOVES[e.key];
    if (!move) return;
    e.preventDefault();
    const i = move(tabs.findIndex((t) => t.id === active), tabs.length);
    select(tabs[i].id);
    buttons.current[i]?.focus();
  };

  return (
    <>
      <div className="tabs" role="tablist" aria-label={label} ref={list} onKeyDown={onKeyDown}>
        {pill && <span className="tab-pill" aria-hidden="true" style={{ transform: `translateX(${pill.x}px)`, width: pill.w }} />}
        {tabs.map((t, i) => (
          <button
            key={t.id}
            ref={(el) => {
              buttons.current[i] = el;
            }}
            id={`${name}-tab-${t.id}`}
            className="tab"
            role="tab"
            aria-selected={t.id === active}
            aria-controls={`${name}-panel-${t.id}`}
            tabIndex={t.id === active ? 0 : -1}
            onClick={() => select(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div className="tab-box" ref={box}>
        {tabs.map((t) => (
          <div
            key={t.id}
            id={`${name}-panel-${t.id}`}
            role="tabpanel"
            aria-labelledby={`${name}-tab-${t.id}`}
            tabIndex={0}
            hidden={t.id !== active}
            className={moved ? "tab-in" : undefined}
          >
            {t.panel}
          </div>
        ))}
      </div>
    </>
  );
}
