import React from "react";
import { Composition } from "remotion";
import { Logo, type LogoProps } from "./Logo";
import { Title, type TitleProps } from "./Title";

type Base = { W: number; H: number; fps: number; frames: number };
const base: Base = { W: 1080, H: 1920, fps: 30, frames: 90 };
const meta = ({ props }: { props: Record<string, unknown> }) => {
  const p = props as unknown as Base;
  return { width: p.W, height: p.H, fps: p.fps, durationInFrames: p.frames };
};
const logo: LogoProps & Base = { ...base, style: "sweep", src: "", aspect: 1, paths: [], width: 0.6, accent: "#ffffff", tagline: "", taglineColor: "#ffffff", hold: 1, fontFile: null, seed: 1 };
const title: TitleProps & Base = { ...base, items: [], fontFile: null, color: "#ffffff", accent: "#ff5a2c" };

export const Root: React.FC = () => (
  <>
    <Composition id="Logo" component={Logo as React.FC<Record<string, unknown>>} defaultProps={logo} calculateMetadata={meta} width={1080} height={1920} fps={30} durationInFrames={90} />
    <Composition id="Title" component={Title as React.FC<Record<string, unknown>>} defaultProps={title} calculateMetadata={meta} width={1080} height={1920} fps={30} durationInFrames={90} />
  </>
);
