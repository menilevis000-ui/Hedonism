import React from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { useFont } from "./font";

export type TitleItem = { text: string; start: number; end: number; position?: "center" | "top" | "bottom"; size?: number; style?: "rise" | "lower-third" };
export type TitleProps = { items: TitleItem[]; fontFile: string | null; color: string; accent: string };
const out = Easing.bezier(0.16, 1, 0.3, 1), clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

// Text stays inside the area Instagram leaves free: 14% at the top, 20% at the bottom, 7% at the sides.
export const Title: React.FC<TitleProps> = ({ items, fontFile, color, accent }) => {
  const f = useCurrentFrame(), { fps, width, height } = useVideoConfig(), font = useFont(fontFile), t = f / fps;
  return (
    <AbsoluteFill style={{ fontFamily: font, color }}>
      {items.filter((i) => t >= i.start && t < i.end).map((i, n) => {
        const lt = i.style === "lower-third", pos = i.position ?? (lt ? "bottom" : "center"), words = i.text.split(/(\s+)/);
        const leave = interpolate(t, [i.end - 0.3, i.end], [1, 0], clamp);
        return (
          <AbsoluteFill key={n} dir="auto" style={{ padding: `${height * 0.14}px ${width * 0.07}px ${height * 0.2}px`, justifyContent: pos === "top" ? "flex-start" : pos === "bottom" ? "flex-end" : "center", opacity: leave }}>
            <div dir="auto" style={{ textAlign: lt ? "start" : "center", fontWeight: lt ? 600 : 800, fontSize: width * (i.size ?? (lt ? 0.05 : 0.115)), lineHeight: 1.12, textShadow: `0 ${height * 0.002}px ${height * 0.012}px rgba(0,0,0,.55)`, borderInlineStart: lt ? `${width * 0.008}px solid ${accent}` : undefined, paddingInlineStart: lt ? width * 0.025 : 0 }}>
              {words.map((w, k) => /^\s+$/.test(w) ? (w.includes("\n") ? <br key={k} /> : " ") : (
                <span key={k} style={{ display: "inline-block", overflow: "hidden", verticalAlign: "top", padding: "0.08em 0.04em", margin: "-0.08em -0.04em" }}>
                  <span style={{ display: "inline-block", transform: `translateY(${(1 - out(interpolate(t - i.start - k * 0.035, [0, 0.55], [0, 1], clamp))) * 115}%)` }}>{w}</span>
                </span>
              ))}
            </div>
          </AbsoluteFill>
        );
      })}
    </AbsoluteFill>
  );
};
