"use client"

import { useRef } from "react"
import dynamic from "next/dynamic"

// GSAP registers plugins (and schedules timers) at import time, which is a
// disallowed operation in the Workers global scope during SSR, so the motion
// lives behind a client-only dynamic import and is never evaluated on the
// server. It only receives the scope: the content itself stays outside the
// `ssr: false` boundary so crawlers get the full landing in the HTML.
const LandingMotion = dynamic(
  () =>
    import("@/components/marketing/landing-motion").then(
      (mod) => mod.LandingMotion,
    ),
  { ssr: false },
)

export function LandingMotionLazy({ children }: { children: React.ReactNode }) {
  const scope = useRef<HTMLDivElement>(null)
  return (
    <div ref={scope}>
      {children}
      <LandingMotion scope={scope} />
    </div>
  )
}
