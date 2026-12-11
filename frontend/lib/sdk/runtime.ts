import type { CreateClientConfig } from "./generated/client.gen";
import { API_URL } from "../config";

export const createClientConfig: CreateClientConfig = (config) => ({
  ...config,
  baseUrl: API_URL,
  credentials: "include",
});
