import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // [Self-Hosted] Minimal server bundle for the published Docker image
  output: "standalone",
  // [Security] Whitelist dev origins for HMR and local cross-origin development
  allowedDevOrigins: ["127.0.0.1", "localhost", "docs.localhost"],
};

export default nextConfig;
