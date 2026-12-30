import { expect, test } from "@playwright/test"

import { expectNoSensitiveBrowserStorage, installSyntheticApi } from "./synthetic-api"

test.describe("synthetic release journeys", () => {
  test("bootstraps, accepts an invitation, creates content, searches, and configures MCP", async ({
    page,
  }) => {
    await installSyntheticApi(page)

    await page.goto("/login")
    await page.getByLabel("Email").fill("owner@example.test")
    await page.getByLabel("Password").fill("safe synthetic password")
    await page.getByRole("button", { name: "Sign in" }).click()
    await expect(page).toHaveURL(/\/$/)

    await page.goto("/invitations/demo-token")
    await expect(page.getByText("Join Synthetic Workspace A")).toBeVisible()
    await page.getByLabel("Your name").fill("Invitee")
    await page.getByLabel("Password").fill("safe invitation password")
    await page.getByRole("button", { name: "Accept invitation" }).click()
    await expect(page).toHaveURL(/\/$/)

    await page.goto("/collections")
    await page.getByRole("button", { name: "New collection" }).click()
    await page.getByLabel("Name").fill("Release Knowledge")
    await page.getByRole("button", { name: "Create collection" }).click()
    await expect(page.getByText("Release Knowledge")).toBeVisible()

    await page.goto("/documents")
    await page.getByRole("button", { name: "Upload document" }).click()
    await page.locator('input[type="file"]').setInputFiles({
      name: "release-guide.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("Synthetic release content."),
    })
    await page.getByRole("button", { name: "Upload document" }).click()
    await expect(page.getByText("Release Guide")).toBeVisible()

    await page.goto("/playground")
    await page.getByRole("textbox").fill("release retrieval")
    await page.getByRole("button", { name: /Search/ }).click()
    await expect(page.getByText("Synthetic retrieval citation content.")).toBeVisible()
    await expect(page.getByText(/document:document-a#chunk:0/)).toBeVisible()

    await page.goto("/api-keys")
    await page.getByRole("button", { name: "Create API key" }).click()
    await page.locator("#api-key-name").fill("Synthetic integration")
    await page.getByRole("button", { name: "Create key" }).click()
    await expect(page.getByLabel("API key secret")).toHaveValue("one-time-demo-key")
    await page.getByRole("button", { name: "Done" }).click()

    await page.goto("/mcp")
    await expect(
      page.getByText("https://synthetic.example.test/mcp", { exact: true }),
    ).toBeVisible()
    await expect(page.getByText("The console never embeds or displays an API key")).toBeVisible()
    await expectNoSensitiveBrowserStorage(page)
  })

  test("shows empty, pending, forbidden, expired, and cross-tenant-safe states", async ({
    page,
  }) => {
    await installSyntheticApi(page, { delayedCollectionMutation: true })
    await page.goto("/collections")
    await expect(page.getByText("No collections yet")).toBeVisible()
    await page.getByRole("button", { name: "New collection" }).click()
    await page.getByLabel("Name").fill("Pending collection")
    await page.getByRole("button", { name: /Create collection/ }).click()
    await expect(page.getByRole("button", { name: "Saving…" })).toBeVisible()
    await expect(page.getByText("Pending collection")).toBeVisible()

    await page.unroute("**/v1/**")
    await installSyntheticApi(page, { role: "viewer" })
    await page.goto("/collections")
    await expect(page.getByRole("button", { name: "New collection" })).toHaveCount(0)
    await expect(page.getByText("Release Knowledge")).toBeVisible()

    await page.unroute("**/v1/**")
    await installSyntheticApi(page, { sessionStatus: 401 })
    await page.goto("/documents")
    await expect(page).toHaveURL(/\/login/)
    await expect(page.getByText("Sign in", { exact: true }).first()).toBeVisible()
  })
})
