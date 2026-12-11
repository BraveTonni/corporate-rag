import { defineConfig } from "@hey-api/openapi-ts";

const input = process.env["OPENAPI_INPUT"] ?? "./openapi/openapi.json";

export default defineConfig({
  input,
  output: {
    path: "./lib/sdk/generated",
    clean: true,
  },
  plugins: [
    {
      name: "@hey-api/client-fetch",
      runtimeConfigPath: "./lib/sdk/runtime",
    },
    "@hey-api/sdk",
    "@hey-api/typescript",
  ],
});
