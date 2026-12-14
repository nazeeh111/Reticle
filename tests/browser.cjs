// The generated report is local and contains synthetic metadata only.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium } = require("playwright-core");
const axe = require("axe-core");

async function check(browser, width) {
  const page = await browser.newPage({
    viewport: { width, height: 900 }, reducedMotion: "reduce",
  });
  page.setDefaultTimeout(8000);
  const response = await page.goto("http://127.0.0.1:4796/comparison.html");
  assert.equal(response.status(), 200);
  assert.equal(await response.text(), fs.readFileSync("reports/comparison.html", "utf8"));
  assert.deepEqual(await page.locator(".summary dd").allTextContents(), ["1", "1", "1"]);
  assert.equal(await page.locator("section").count(), 3);
  await page.screenshot({ path: `reports/screens/${width}-comparison.png`, fullPage: true });
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await page.locator("#pair-1:focus").waitFor();
  await page.getByText("Compared file identities", { exact: true }).first().press("Enter");
  assert.equal(await page.locator("#pair-1 details code").first().isVisible(), true);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
  assert.ok(await page.locator(".scroll").evaluateAll((regions) =>
    regions.every((r) => r.scrollWidth <= r.clientWidth + 1)));
  await page.evaluate(axe.source);
  const violations = await page.evaluate(async () => {
    const result = await window.axe.run({ runOnly: {
      type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
    } });
    return result.violations.map((v) => [v.id, v.nodes.map((n) => n.target)]);
  });
  assert.deepEqual(violations, []);
  await page.close();
  console.log(`Verified ${width}px report, navigation and expanded identities`);
}

(async () => {
  fs.mkdirSync("reports/screens", { recursive: true });
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [320, 390, 768, 1440]) await check(browser, width);
  } finally {
    await browser.close();
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
