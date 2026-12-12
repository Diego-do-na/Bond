/**
 * Fondo de ondas tenues (canvas 2D). Color y opacidad salen de --bond-wave / --bond-wave-alpha,
 * así cambia solo con el tema. 30 fps, se congela con reduced-motion o pestaña oculta.
 */
import { useEffect, useRef } from "react";
import styles from "./WaveField.module.css";

const LINES = 18;

export function WaveField() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext?.("2d");
    if (!canvas || !ctx) return;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    let rgb = "170, 182, 177";
    let alpha = 0.14;
    const readTheme = () => {
      const cs = getComputedStyle(document.documentElement);
      rgb = cs.getPropertyValue("--bond-wave").trim() || rgb;
      alpha = Number.parseFloat(cs.getPropertyValue("--bond-wave-alpha")) || alpha;
    };
    let w = 0;
    let h = 0;
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    const draw = (t: number) => {
      ctx.clearRect(0, 0, w, h);
      ctx.lineWidth = 1;
      for (let i = 0; i < LINES; i++) {
        const k = i / (LINES - 1);
        const base = h * (0.3 + k * 0.6);
        const amp = 18 + 42 * Math.sin(k * Math.PI);
        const a = alpha * (0.35 + 0.65 * Math.sin(k * Math.PI));
        ctx.strokeStyle = `rgba(${rgb}, ${a.toFixed(3)})`;
        ctx.beginPath();
        for (let x = 0; x <= w; x += 8) {
          const y =
            base +
            Math.sin(x * 0.0024 + t * 0.00022 + i * 0.35) * amp +
            Math.sin(x * 0.0061 - t * 0.00015 + i * 0.6) * amp * 0.35;
          if (x === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.stroke();
      }
    };
    readTheme();
    resize();
    let raf = 0;
    let last = 0;
    const loop = (t: number) => {
      raf = requestAnimationFrame(loop);
      if (document.hidden || t - last < 33) return;
      last = t;
      draw(t);
    };
    if (reduced) draw(0);
    else raf = requestAnimationFrame(loop);
    const obs = new MutationObserver(() => {
      readTheme();
      if (reduced) draw(0);
    });
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const onResize = () => {
      resize();
      if (reduced) draw(0);
    };
    window.addEventListener("resize", onResize);
    return () => {
      cancelAnimationFrame(raf);
      obs.disconnect();
      window.removeEventListener("resize", onResize);
    };
  }, []);

  return <canvas ref={ref} className={styles.root} aria-hidden="true" />;
}
