import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Static export for Tauri — no Node.js server needed
  output: "export",
  // Disable image optimization (Tauri handles assets directly)
  images: {
    unoptimized: true,
  },
  // Round 120O (D2): the dev-only Next badge sat on the rail's "More" button at the bottom left; keep it on the right.
  devIndicators: { position: "bottom-right" },
  // Allow API calls to localhost gateway
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
        ],
      },
    ];
  },
};

export default nextConfig;
