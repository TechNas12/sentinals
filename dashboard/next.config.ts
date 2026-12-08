import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The dev server only serves its scripts to localhost. Opening the dashboard from another
  // address (e.g. the Tailscale IP 100.86.97.24) left the page un-hydrated: no button worked.
  // Extra hostnames can be added with DEV_ORIGINS="host1,host2".
  allowedDevOrigins: [
    "100.86.97.24",
    ...(process.env.DEV_ORIGINS ?? "")
      .split(",")
      .map((h) => h.trim())
      .filter(Boolean),
  ],
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
