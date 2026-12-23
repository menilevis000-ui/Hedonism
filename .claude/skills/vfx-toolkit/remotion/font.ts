import { useEffect, useState } from "react";
import { cancelRender, continueRender, delayRender } from "remotion";

export const STACK = '"Heebo","Assistant","Helvetica Neue",Arial,"DejaVu Sans",sans-serif';

export const useFont = (file: string | null) => {
  const [handle] = useState(() => (file ? delayRender("font") : null));
  useEffect(() => {
    if (!file || handle === null) return;
    const f = new FontFace("VfxFont", `url(${file})`, { weight: "100 900" });
    f.load().then(() => { document.fonts.add(f); continueRender(handle); }).catch((e) => cancelRender(e));
  }, [file, handle]);
  return file ? `"VfxFont",${STACK}` : STACK;
};
