/** @type {import('next').NextConfig} */

// Backend origin. In local dev this is the FastAPI server; in prod (Vercel) it
// is the Hugging Face Space URL (set via BACKEND_ORIGIN at build/deploy — P5-3).
const BACKEND_ORIGIN = process.env.BACKEND_ORIGIN ?? "http://localhost:8000";

const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    // Proxy /api/* to the backend so the httpOnly refresh cookie is same-origin.
    return [
      {
        source: "/api/:path*",
        destination: `${BACKEND_ORIGIN}/:path*`,
      },
    ];
  },
};

export default nextConfig;
