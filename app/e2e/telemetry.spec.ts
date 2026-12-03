import { expect, test } from "@playwright/test"
import { PROTECTED, TOKEN } from "./servers"
import { stubMapTiles, watchProblems, signInWith } from "./support"

// The System page's activity follows the device through the telemetry link (a WebSocket) on the real servers: the mock display draws the
// playlist's pages, and a change of settings is reported.
test.beforeEach(async ({ page }) => stubMapTiles(page))

test("the activity goes live, shows what the panel shows, and reports a change of settings", async ({ page, request }) => {
	const watch = watchProblems(page)
	await page.goto("/#/system")
	const gutter = page.locator(".system-live")
	await expect(gutter).toHaveAttribute("data-link", "live")
	// the mock display drew the playlist's page when the server started: its thumbnail loads
	const now = gutter.getByRole("region", { name: "Now showing" }).getByRole("button", { name: /full size/ }).getByRole("img").first()
	await expect(now).toBeVisible({ timeout: 20000 })
	await expect.poll(() => now.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0)
	// the panel's own pixels, not the 320 pixel thumbnail: the card is wider than that, and an enlarged thumbnail is blurred
	await expect(now).toHaveAttribute("src", /size=full/)
	const [natural, shown] = await now.evaluate((img: HTMLImageElement) => [img.naturalWidth, img.getBoundingClientRect().width])
	expect(natural).toBeGreaterThanOrEqual(Math.min(shown, 800))
	// and never enlarged (#964): a dithered picture stretched by a ratio that is not whole ripples (moiré); at most one panel pixel to one screen pixel
	const ratio = await page.evaluate(() => window.devicePixelRatio)
	expect(shown * ratio).toBeLessThanOrEqual(natural + 0.5)

	// and who made it, on a line with its layer's glyph: the playlist, the track and the plugin; or, in the minute after a quarter hour,
	// the fixture's Quarter-hour clock task on the priority layer (it covers the playlist then: the test cannot choose the time it runs). Known
	// by its plugin, not its title: schedule.spec.ts renames that task on the same server while this runs beside it (#979's run, at :45)
	const layers = gutter.getByTestId("layers")
	await expect(layers).toContainText(/(.+ › .+ \(.+\))|(.+ \(Priority Update\))/)
	await expect(layers.locator("i.mi").first()).toBeVisible()
	await expect(layers.getByRole("img", { name: /Background|Foreground|Priority/ }).first()).toBeVisible()
	// the layer is said once, by its glyph: no chip repeats it
	await expect(gutter.getByRole("region", { name: "Now showing" }).getByText(/^(override|background)$/)).toHaveCount(0)

	// somebody saves the system settings: the change reaches the activity by area, not by path
	const current = await (await request.get("/api/settings/system")).json()
	expect((await request.put("/api/settings/system", { data: current })).ok()).toBeTruthy()
	await expect(gutter.getByText("The settings changed.").first()).toBeVisible({ timeout: 15000 })
	await expect(gutter.getByText(/storage|\.json/)).toHaveCount(0)

	// the full image opens in a dialog
	await now.click()
	await expect(page.getByRole("dialog").getByRole("img")).toBeVisible()
	watch.expectNone()
})

test("on the server with a token, the link connects once the page has signed in", async ({ page }) => {
	const watch = watchProblems(page, [401])
	await page.goto(`${PROTECTED.url}/#/system`)
	await signInWith(page, "API token", TOKEN)
	await expect(page.locator(".system-live")).toHaveAttribute("data-link", "live", { timeout: 15000 })
	watch.expectNone()
})

test("in a short window the System page scrolls inside its area and the events inside theirs, so the last ones can be reached", async ({ page }) => {
	const watch = watchProblems(page)
	await page.setViewportSize({ width: 1200, height: 450 })
	await page.goto("/#/system")
	const activity = page.locator(".system-live")
	await expect(activity).toHaveAttribute("data-link", "live")
	const events = activity.getByRole("region", { name: "Activity" })
	await expect(events.getByRole("listitem").first()).toBeVisible({ timeout: 20000 })

	// nothing is taller than the window: the page scrolls inside its area, to its end (the Activity panel ends the taller column) ...
	const router = page.locator(".router-view")
	expect(await page.evaluate(() => document.querySelector(".router-view")!.getBoundingClientRect().bottom)).toBeLessThanOrEqual(450)
	expect(await router.evaluate(e => e.scrollHeight - e.clientHeight)).toBeGreaterThan(0)
	await router.evaluate(e => { e.scrollTop = e.scrollHeight })
	// (any of it: with many events the panel is taller than the window)
	await expect(events).toBeInViewport()
	expect(await router.evaluate(e => Math.ceil(e.scrollTop + e.clientHeight) >= e.scrollHeight)).toBe(true)
	// ... and the events list scrolls inside its own box: its last event can be reached
	const list = events.getByRole("list")
	await list.evaluate(e => { e.scrollTop = e.scrollHeight })
	const last = events.getByRole("listitem").last()
	await last.evaluate(e => { e.scrollIntoView({ block: "end" }) })
	await expect(last).toBeInViewport()
	watch.expectNone()
})

test("the System page's parts have their own surface, which follows the theme", async ({ page }) => {
	const watch = watchProblems(page)
	await page.goto("/#/system")
	const live = page.locator(".system-live")
	await expect(live).toHaveAttribute("data-link", "live")
	const background = () => page.getByRole("region", { name: "Activity" }).evaluate(el => getComputedStyle(el).backgroundColor)
	const light = (rgb: string) => { const [r, g, b] = (rgb.match(/\d+/g) ?? []).map(Number); return ((r ?? 0) + (g ?? 0) + (b ?? 0)) / 765 }
	await page.evaluate(() => document.documentElement.classList.remove("app-dark-mode"))
	// painted, not the page showing through
	expect(await background()).not.toBe("rgba(0, 0, 0, 0)")
	expect(light(await background())).toBeGreaterThan(0.6)
	await page.evaluate(() => document.documentElement.classList.add("app-dark-mode"))
	expect(light(await background())).toBeLessThan(0.25)
	watch.expectNone()
})

test("the playlist, the activity, what is showing and what was shown are the larger part of the System page, each a panel of its own, and a narrow window stacks the page", async ({ page }) => {
	const watch = watchProblems(page)
	await page.setViewportSize({ width: 1500, height: 900 })
	await page.goto("/#/system")
	const live = page.locator(".system-live")
	await expect(live).toHaveAttribute("data-link", "live")
	const events = live.getByRole("region", { name: "Activity" })
	await expect(events.getByRole("listitem").first()).toBeVisible({ timeout: 20000 })
	const now = live.getByRole("region", { name: "Now showing" })
	const recent = live.getByRole("region", { name: "Recently shown" })
	const machine = page.getByRole("region", { name: "Device" })
	const playlist = live.getByRole("region", { name: "Playlist" })
	const [l, e, n, r, m, p] = await Promise.all([live.boundingBox(), events.boundingBox(), now.boundingBox(), recent.boundingBox(), machine.boundingBox(), playlist.boundingBox()])
	// the panels take more than the facts beside them; four of them, one under the other: the playlist, what is showing, what was shown before it, the activity
	expect(l!.width).toBeGreaterThan(m!.width)
	await expect(live.locator(":scope > section.card")).toHaveCount(4)
	expect(n!.y).toBeGreaterThan(p!.y + p!.height - 2)
	expect(r!.y).toBeGreaterThan(n!.y + n!.height - 2)
	expect(e!.y).toBeGreaterThan(r!.y + r!.height - 2)
	// a narrow window stacks the page's two columns
	await page.setViewportSize({ width: 800, height: 900 })
	const [stackedNow, stackedMachine] = await Promise.all([now.boundingBox(), machine.boundingBox()])
	expect(stackedNow!.y).toBeGreaterThan(stackedMachine!.y)
	watch.expectNone()
})

test("Home's line is the latest activity, with how long ago, and opens it in the System page's Activity (#824)", async ({ page }) => {
	const watch = watchProblems(page)
	await page.goto("/")
	await expect(page.locator(".panel-now")).toHaveAttribute("data-link", "live")
	const line = page.getByTestId("latest-activity")
	await expect(line).toHaveAttribute("href", /activity=(all|problems)/, { timeout: 20000 })
	await expect(line).toContainText(/· (just now|\d+ (min|h|d) ago)$/)
	// a problem opens Activity narrowed to problems; anything else opens all of it
	const problem = (await line.getAttribute("data-problem")) === "true"
	await line.click()
	await expect.poll(() => new URL(page.url()).hash).toBe(`#/system?activity=${problem ? "problems" : "all"}`)
	const activity = page.getByTestId("activity")
	await expect(activity).toBeVisible()
	const only = activity.getByRole("switch", { name: "Problems only" }).or(activity.getByLabel("Problems only"))
	if (problem) await expect(only.first()).toBeChecked()
	else await expect(only.first()).not.toBeChecked()
	watch.expectNone()
})

test.describe("on a screen scaled to 125%, as Windows often is (#964)", () => {
	test.use({ deviceScaleFactor: 1.25, viewport: { width: 1800, height: 1000 } })
	test("the panel's picture is drawn one panel pixel to one screen pixel, not stretched to the card", async ({ page }) => {
		const watch = watchProblems(page)
		await page.goto("/#/system")
		const card = page.locator(".system-live").getByRole("region", { name: "Now showing" })
		const now = card.getByRole("button", { name: /full size/ }).getByRole("img").first()
		await expect.poll(() => now.evaluate((img: HTMLImageElement) => img.naturalWidth), { timeout: 20000 }).toBeGreaterThan(0)
		const natural = await now.evaluate((img: HTMLImageElement) => img.naturalWidth)
		// the card is wider than the picture's pixels: it is not stretched to fill it
		await expect.poll(() => now.evaluate((img: HTMLImageElement) => img.getBoundingClientRect().width)).toBeCloseTo(natural / 1.25, 0)
		// the full size dialog: the same, at most the picture's own pixels
		await card.getByRole("button", { name: /full size/ }).click()
		const full = page.getByRole("dialog").getByRole("img")
		await expect.poll(() => full.evaluate((img: HTMLImageElement) => img.naturalWidth > 0 ? img.getBoundingClientRect().width * 1.25 : 0)).toBeGreaterThan(0)
		const fullShown = await full.evaluate((img: HTMLImageElement) => img.getBoundingClientRect().width)
		expect(fullShown * 1.25).toBeLessThanOrEqual(natural + 0.5)
		watch.expectNone()
	})
})
