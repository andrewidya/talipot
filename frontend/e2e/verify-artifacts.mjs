import { readdir, readFile, rm, stat } from "node:fs/promises"
import { join } from "node:path"

const root = new URL("../test-results/", import.meta.url)
const sensitive = /tlpt_[A-Za-z0-9_-]+|csrf[_-]?token|authorization|invite[_-]?token/i

async function scan(directory) {
  let removed = 0
  let entries = []
  try {
    entries = await readdir(directory, { withFileTypes: true })
  } catch {
    return removed
  }
  for (const entry of entries) {
    const path = join(directory.pathname, entry.name)
    if (entry.isDirectory()) {
      removed += await scan(new URL(`${entry.name}/`, directory))
      continue
    }
    const content = await readFile(path).catch(() => null)
    if (content && sensitive.test(content.toString("utf8"))) {
      await rm(path)
      removed += 1
    }
  }
  return removed
}

const removed = await scan(root)
console.log(`E2E artifact scan complete; removed ${removed} sensitive artifact(s).`)
