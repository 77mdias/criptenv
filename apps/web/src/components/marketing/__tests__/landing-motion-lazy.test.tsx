import { renderToString } from "react-dom/server"

import { LandingMotionLazy } from "../landing-motion-lazy"

describe("LandingMotionLazy", () => {
  // Regression: the landing used to sit inside the `ssr: false` boundary, so
  // the server HTML had no <h1> and Google indexed an empty page.
  it("server-renders the landing content it wraps", () => {
    const html = renderToString(
      <LandingMotionLazy>
        <h1>CriptEnv</h1>
      </LandingMotionLazy>,
    )

    expect(html).toContain("<h1>CriptEnv</h1>")
  })
})
