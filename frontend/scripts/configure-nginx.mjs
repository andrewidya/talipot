import { readFileSync, writeFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { loadEnv } from "vite"

const frontendDir = fileURLToPath(new URL("../", import.meta.url))
const env = loadEnv("production", frontendDir)
const apiBaseUrl = URL.parse(env.VITE_API_BASE_URL ?? "")
const trustedOrigins = (env.VITE_API_TRUSTED_ORIGINS ?? "")
  .split(",")
  .map((origin) => origin.trim())

// Only a canonical HTTPS origin may be interpolated into the Nginx header.
const httpsOrigin = /^https:\/\/(?:[a-z0-9.-]+|\[[0-9a-f:]+\])(?::\d+)?$/
if (
  apiBaseUrl?.protocol !== "https:" ||
  !httpsOrigin.test(apiBaseUrl.origin) ||
  !trustedOrigins.includes(apiBaseUrl.origin)
) {
  throw new Error("VITE_API_BASE_URL must use a trusted HTTPS origin")
}

const config = new URL("../nginx.conf", import.meta.url)
const updated = readFileSync(config, "utf8").replaceAll(
  "connect-src 'self';",
  `connect-src 'self' ${apiBaseUrl.origin};`,
)
writeFileSync(config, updated)
