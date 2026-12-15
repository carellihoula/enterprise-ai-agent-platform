import type { NextConfig } from "next";
import packageJson from "./package.json";

const nextConfig: NextConfig = {
  // [Self-Hosted] Minimal server bundle for the published Docker image
  output: "standalone",
  // [Version] One number for the whole release: the Git tag in published images, else package.json
  env: {
    NEXT_PUBLIC_APP_VERSION: process.env.APP_VERSION || packageJson.version,
  },
  // [Security] Whitelist dev origins for HMR and local cross-origin development
  allowedDevOrigins: ["127.0.0.1", "localhost", "docs.localhost"],
};

export default nextConfig;
