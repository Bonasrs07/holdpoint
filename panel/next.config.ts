import type { NextConfig } from "next";

const config: NextConfig = {
  output: "export", // plain files, served by the Python Worker
  turbopack: { root: __dirname },
};

export default config;
