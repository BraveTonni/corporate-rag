import type { CreateClientConfig } from "./generated/client.gen";
import { API_URL } from "../config";

export const createClientConfig: CreateClientConfig = (config) => ({
  ...config,
  baseUrl: API_URL,
  // The API uses header-based keys and sets no cookies; credentialed CORS
  // requests would force the server to allow credentials explicitly.
  credentials: "omit",
});
