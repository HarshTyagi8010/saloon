import type { NextConfig } from "next";
import { wgslTurbopackRule } from "@vgpu/wgsl/next";

const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.wgsl": wgslTurbopackRule(),
    },
  },
  webpack(config) {
    config.module.rules.push({
      test: /\.wgsl$/,
      use: ["@vgpu/wgsl/loader-webpack"],
    });
    return config;
  },
};

export default nextConfig;
