import { expect, test, type Page } from "@playwright/test"
import { PROTECTED, TOKEN } from "./servers"
import { appSessionKeys, signInWith, stubMapTiles, watchProblems } from "./support"

// The second server requires `Authorization: Bearer e2e-token` on /api. The web app signs in once with the token;
// the server remembers it and the browser holds only an HttpOnly cookie.
test.use({ baseURL: PROTECTED.url })
const BEARER = { Authorization: `Bearer ${TOKEN}` }
const showingSettings = (page: Page) => page.locator(".p-select").filter({ hasText: "English" }).first()

/** How many times the sign-in dialog appeared, in all (seen in the browser from before each page loads, counted here: a sign-in reloads the page). */
async function askedCount(page: Page) {
	let opens = 0
	await page.exposeBinding("__dialogOpened", () => { opens++ })
	await page.addInitScript(() => {
		const w = window as unknown as { __dialogOpened: () => void }
		new MutationObserver(records => {
			for (const r of records) for (const n of Array.from(r.addedNodes)) {
				if (n instanceof HTMLElement && (n.matches("[data-testid=auth-dialog]") || n.querySelector("[data-testid=auth-dialog]"))) w.__dialogOpened()
			}
		}).observe(document, { childList: true, subtree: true })
	})
	return async () => opens
}

/** Nothing but the theme may be kept in the browser: no token, no session, nothing else. */
async function expectOnlyTheThemeStored(page: Page) {
	const stored = await page.evaluate(() => ({ local: Object.keys(localStorage), cookie: document.cookie }))
	expect(stored.local.filter(k => !k.startsWith("theme-")), "localStorage keys besides the theme").toEqual([])
	expect(await appSessionKeys(page), "sessionStorage keys").toEqual([])
	// the session cookie is HttpOnly: a script cannot see it
	expect(stored.cookie).not.toContain("eink_session")
}

test("the API refuses requests without the token", async ({ request }) => {
	expect((await request.get("/api/settings/system")).status()).toBe(401)
	expect((await request.get("/api/settings/system", { headers: { Authorization: "Bearer nope" } })).status()).toBe(401)
	expect((await request.get("/api/settings/system", { headers: BEARER })).status()).toBe(200)
})

test("signing in starts a server session that works without the token", async ({ request }) => {
	const refused = await request.post("/api/session", { headers: { Authorization: "Bearer nope" } })
	expect(refused.status()).toBe(401)
	expect(refused.headers()["set-cookie"]).toBeUndefined()

	const signedIn = await request.post("/api/session", { headers: BEARER })
	expect(signedIn.status()).toBe(200)
	const cookie = signedIn.headers()["set-cookie"].toLowerCase()
	expect(cookie).toContain("httponly")
	expect(cookie).toContain("samesite=strict")
	// the cookie holds an unguessable ID, never the token
	expect(cookie).not.toContain(TOKEN)
	// the request context keeps the cookie, so no Bearer token is needed any more
	expect((await request.get("/api/settings/system")).status()).toBe(200)

	expect((await request.delete("/api/session")).status()).toBe(200)
	expect((await request.get("/api/settings/system")).status()).toBe(401)
})

test("the telemetry socket asks a page that is not signed in to sign in, in a code the page can read (#970)", async ({ page }) => {
	await page.goto("/")
	// closed before its accept, uvicorn answered an HTTP 403 and the browser saw only 1006, so the page retried for ever and never signed in
	const code = await page.evaluate(() => new Promise<number>(resolve => {
		const ws = new WebSocket(new URL("api/telemetry/ws", location.href).toString().replace(/^http/, "ws"))
		ws.onclose = e => resolve(e.code)
	}))
	expect(code).toBe(4401)
})

test("the app asks for the token once, and the server remembers the sign-in", async ({ page, context }) => {
	await stubMapTiles(page)
	const watch = watchProblems(page, [401])
	const asked = await askedCount(page)

	await page.goto("/#/settings")
	await signInWith(page, "API token", TOKEN)
	await expect(showingSettings(page)).toBeVisible()
	expect(await asked(), "questions on the first load, though several requests failed at once").toBe(1)
	await expectOnlyTheThemeStored(page)

	// the browser has the session cookie, flagged so scripts cannot read it
	const cookie = (await context.cookies()).find(c => c.name === "eink_session")
	expect(cookie?.httpOnly).toBe(true)
	expect(cookie?.sameSite).toBe("Strict")
	expect(cookie?.value).not.toContain(TOKEN)

	await page.reload()
	await expect(showingSettings(page)).toBeVisible()
	expect(await asked(), "questions after a reload (the session cookie is kept, so no new one)").toBe(1)
	await expectOnlyTheThemeStored(page)
	watch.expectNone()
})

// the storage may have changed while the page waited (edited by hand, another browser), and the device may run a newer build: the whole page loads again
test("after signing in, the whole page is loaded again, at the same address, and says so", async ({ page }) => {
	await stubMapTiles(page)
	const watch = watchProblems(page, [401])
	const asked = await askedCount(page)
	let loads = 0
	page.on("load", () => { loads++ })
	await page.goto("/#/settings")
	await signInWith(page, "API token", TOKEN)
	await expect(page.locator(".p-toast-message-success")).toContainText("The page was reloaded with the latest data.")
	await expect(showingSettings(page)).toBeVisible()
	expect(loads, "the first load and the one after the sign-in").toBe(2)
	expect(new URL(page.url()).hash).toBe("#/settings")
	expect(await asked(), "questions: the reloaded page has the session").toBe(1)
	// a reload by hand later is not a sign-in: no toast
	await page.reload()
	await expect(showingSettings(page)).toBeVisible()
	await expect(page.locator(".p-toast-message-success")).toHaveCount(0)
	watch.expectNone()
})

test("cancelling the prompt leaves the page without data and shows the server's message", async ({ page }) => {
	await stubMapTiles(page)
	const watch = watchProblems(page, [401], [/Missing or invalid API token/])
	const asked = await askedCount(page)
	await page.goto("/#/settings")
	await page.getByTestId("auth-dialog").getByRole("button", { name: "Cancel" }).click()
	await expect(page.getByText(/Missing or invalid API token/).first()).toBeVisible()
	await expect(page.locator(".p-select").filter({ hasText: "English" })).toHaveCount(0)
	expect(await asked(), "questions, though several requests failed at once").toBe(1)
	await expectOnlyTheThemeStored(page)
	watch.expectNone()
})

test("a wrong token is refused and nothing is kept", async ({ page, context }) => {
	await stubMapTiles(page)
	const watch = watchProblems(page, [401], [/Missing or invalid API token/])
	const asked = await askedCount(page)
	await page.goto("/#/settings")
	await signInWith(page, "API token", "wrong-token")
	// the dialog stays open and says why; closing it leaves the page without data
	await expect(page.getByTestId("auth-dialog").getByRole("alert")).toHaveText(/Missing or invalid API token/)
	await page.getByTestId("auth-dialog").getByRole("button", { name: "Cancel" }).click()
	await expect(page.getByText(/Missing or invalid API token/).first()).toBeVisible()
	expect((await context.cookies()).some(c => c.name === "eink_session")).toBe(false)
	expect(await asked(), "questions, though the page loads in several waves of requests").toBe(1)
	await expectOnlyTheThemeStored(page)
	watch.expectNone()
})
