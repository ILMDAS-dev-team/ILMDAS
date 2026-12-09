import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Required by docker/frontend/Dockerfile standalone runner.
  output: "standalone",
  async redirects() {
    // /login is the single sign-in route; keep old /sign-in links working.
    // Query strings such as ?next= are carried over.
    return [
      { source: "/sign-in", destination: "/login", permanent: false },
      // The public membership page now lives at /plans; keep old links working.
      { source: "/membership", destination: "/plans", permanent: false },
      // E-books are the Books tab of the catalogue. The query (q, category) is kept.
      { source: "/opac", destination: "/catalogue?format=books", permanent: false },
    ]
  },
  async headers() {
    return [
      {
        // The reset link carries a one-time token in its query string.
        source: "/reset-password",
        headers: [{ key: "Referrer-Policy", value: "no-referrer" }],
      },
    ]
  },
}

export default nextConfig
