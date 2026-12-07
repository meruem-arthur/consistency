import type { NextConfig } from "next";
import path from "path";
const config: NextConfig = {
  turbopack: { root: path.join(__dirname, "./") },
  output: "export",
  images: { unoptimized: true },
};
export default config;
