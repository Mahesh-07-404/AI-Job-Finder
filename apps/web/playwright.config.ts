import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  use: { baseURL: "http://127.0.0.1:3100", browserName: "chromium", viewport: { width: 1440, height: 960 } },
  webServer: {
    command: "pnpm exec next dev --hostname 127.0.0.1 --port 3100",
    url: "http://127.0.0.1:3100",
    env: { NEXT_PUBLIC_OPERATOR_MODE: "true", NEXT_PUBLIC_API_URL: "http://127.0.0.1:8000" },
    timeout: 120_000,
    reuseExistingServer: false,
  },
});
