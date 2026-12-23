import React, { useLayoutEffect, useMemo, useRef, useState } from "react";
import { AbsoluteFill, Easing, continueRender, delayRender, interpolate, random, useCurrentFrame, useVideoConfig } from "remotion";
import { useFont } from "./font";

export type LogoProps = {
  style: "sweep" | "draw" | "assemble";
  src: string;
  aspect: number;
  paths: string[]; // outlines in a viewBox of aspect x 1
  width: number; // share of frame width
  accent: string;
  tagline: string;
  taglineColor: string;
  hold: number; // seconds after the reveal
  fontFile: string | null;
  seed: number;
};
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const out = Easing.bezier(0.16, 1, 0.3, 1);

const Assemble: React.FC<{ src: string; w: number; h: number; p: number; seed: number }> = ({ src, w, h, p, seed }) => {
  const ref = useRef<HTMLCanvasElement>(null);
  const [img, setImg] = useState<HTMLImageElement | null>(null);
  const [handle] = useState(() => delayRender("logo"));
  const pad = w * 0.8;
  const cells = useMemo(() => {
    const s = Math.max(w, h) / 26, nx = Math.ceil(w / s), ny = Math.ceil(h / s);
    return Array.from({ length: nx * ny }, (_, i) => {
      const x = i % nx, y = Math.floor(i / nx), r = (k: string) => random(`${seed}-${i}-${k}`);
      return { x: x * s, y: y * s, s, delay: 0.42 * (x / nx) + 0.18 * r("d"), a: r("a") * Math.PI * 2, d: (0.25 + r("r")) * pad, rot: (r("q") - 0.5) * 7 };
    });
  }, [w, h, seed, pad]);
  useLayoutEffect(() => {
    const im = new Image();
    im.onload = () => { setImg(im); };
    im.src = src;
  }, [src]);
  useLayoutEffect(() => {
    const c = ref.current?.getContext("2d");
    if (!c || !img) return;
    c.clearRect(0, 0, w + pad * 2, h + pad * 2);
    if (p >= 1) c.drawImage(img, pad, pad, w, h);
    else for (const q of cells) {
      const t = Math.min(1, Math.max(0, (p - q.delay) / 0.4));
      if (t <= 0) continue;
      const e = 1 - out(t), k = img.width / w;
      c.save();
      c.globalAlpha = Math.min(1, t * 3);
      c.translate(pad + q.x + q.s / 2 + Math.cos(q.a) * q.d * e, pad + q.y + q.s / 2 + Math.sin(q.a) * q.d * e);
      c.rotate(q.rot * e);
      const sw = Math.min(q.s, w - q.x), sh = Math.min(q.s, h - q.y), o = e < 0.001 ? 0.6 : 0;
      c.drawImage(img, q.x * k, q.y * k, sw * k, sh * k, -q.s / 2, -q.s / 2, sw + o, sh + o);
      c.restore();
    }
    continueRender(handle);
  }, [p, img, cells, w, h, pad, handle]);
  return <canvas ref={ref} width={w + pad * 2} height={h + pad * 2} style={{ position: "absolute", left: -pad, top: -pad }} />;
};

export const Logo: React.FC<LogoProps> = (P) => {
  const f = useCurrentFrame(), { fps, width, height, durationInFrames } = useVideoConfig();
  const font = useFont(P.fontFile);
  const w = Math.round(Math.min(width * P.width, height * 0.5 * P.aspect)), h = Math.round(w / P.aspect), t = f / fps;
  const total = durationInFrames / fps, reveal = Math.max(0.6, total - P.hold), p = Math.min(1, t / reveal);
  const mask = { WebkitMaskImage: `url(${P.src})`, maskImage: `url(${P.src})`, WebkitMaskSize: "100% 100%", maskSize: "100% 100%" } as const;
  const img = { position: "absolute", inset: 0, width: w, height: h } as const;
  const settle = interpolate(t, [0, total], [1, 1.035]);
  const shine = interpolate(p, [0.55, 1], [-60, 160], clamp);
  let body: React.ReactNode;
  if (P.style === "assemble") body = <Assemble src={P.src} w={w} h={h} p={p} seed={P.seed} />;
  else if (P.style === "draw") {
    const fill = interpolate(p, [0.62, 0.95], [0, 1], { ...clamp, easing: Easing.inOut(Easing.cubic) });
    body = (
      <>
        <svg viewBox={`0 0 ${P.aspect} 1`} style={{ ...img, overflow: "visible", opacity: 1 - fill }}>
          {P.paths.map((d, i) => {
            const s = (i / Math.max(1, P.paths.length)) * 0.25;
            const q = interpolate(p, [s, s + 0.45], [1, 0], { ...clamp, easing: Easing.inOut(Easing.cubic) });
            return <path key={i} d={d} fill="none" stroke={P.accent} strokeWidth={0.013} strokeLinejoin="round" pathLength={1} strokeDasharray="1 1.02" strokeDashoffset={q} opacity={q >= 0.999 ? 0 : 1} />;
          })}
        </svg>
        <img src={P.src} style={{ ...img, opacity: fill }} />
      </>
    );
  } else {
    const wipe = interpolate(p, [0, 0.6], [-20, 120], { ...clamp, easing: out });
    const g = `linear-gradient(105deg, #000 ${wipe - 18}%, transparent ${wipe}%)`;
    body = <img src={P.src} style={{ ...img, WebkitMaskImage: g, maskImage: g, transform: `translateY(${(1 - out(Math.min(1, p / 0.7))) * h * 0.08}px)` }} />;
  }
  const tag = interpolate(p, [0.75, 1], [0, 1], { ...clamp, easing: out });
  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", fontFamily: font }}>
      <div style={{ transform: `scale(${settle})`, width: w }}>
        <div style={{ position: "relative", width: w, height: h }}>
          {body}
          <div style={{ ...img, ...mask, background: `linear-gradient(105deg, transparent ${shine - 16}%, ${P.accent} ${shine}%, transparent ${shine + 16}%)`, opacity: p > 0.55 && p < 1 ? 0.75 : 0 }} />
        </div>
        {P.tagline ? <div dir="auto" style={{ marginTop: height * 0.025, textAlign: "center", color: P.taglineColor, fontSize: width * 0.05, letterSpacing: "0.06em", fontWeight: 500, opacity: tag, transform: `translateY(${(1 - tag) * 18}px)` }}>{P.tagline}</div> : null}
      </div>
    </AbsoluteFill>
  );
};
