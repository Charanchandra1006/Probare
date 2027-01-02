"use client";

import { useEffect, useRef, useState } from "react";
import { createRenderer } from "./renderer";

export function Example() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    if (typeof navigator === "undefined" || !("gpu" in navigator) || !navigator.gpu) {
      setUnavailable(true);
      return;
    }

    let cancelled = false;
    const renderer = createRenderer({ canvas });
    renderer.ready.catch((err) => {
      if (cancelled) return;
      console.warn("WebGPU ocean background unavailable, falling back to ambient background:", err);
      setUnavailable(true);
    });

    return () => {
      cancelled = true;
      renderer.dispose();
    };
  }, []);

  if (unavailable) {
    return null;
  }

  return (
    <div className="relative h-full w-full overflow-hidden bg-transparent">
      <canvas ref={canvasRef} className="block h-full w-full touch-none" />
    </div>
  );
}

export default Example;
