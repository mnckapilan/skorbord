"""Real browser phones (Playwright Chromium, phone-sized, throttled like a weak connection)
that play alongside the bots. They're the only way to see what a player actually sees: they
join through the UI, keep the app open, and at the end the sim checks that their Board shows
the same scores as the server, with screenshots and console errors in the report.

Needs `make sim-install` once (downloads Chromium for Playwright).
"""

import time
from pathlib import Path
from typing import Any

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

from skorbord_sim.record import Recorder

# Chrome DevTools network conditions (kB/s, ms).
THROTTLE = {
    "store-4g": {
        "latency": 150,
        "downloadThroughput": 1_500_000 / 8,
        "uploadThroughput": 750_000 / 8,
    },
    "weak": {"latency": 600, "downloadThroughput": 400_000 / 8, "uploadThroughput": 150_000 / 8},
}


class Witnesses:
    def __init__(self, base_url: str, recorder: Recorder, shots: Path) -> None:
        self.base_url = base_url
        self.recorder = recorder
        self.shots = shots
        self._pw: Playwright | None = None
        self._browser: Browser | None = None

    async def start(self) -> None:
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch()

    async def phone(self, name: str, code: str, team: str, profile: str) -> "Witness":
        assert self._browser is not None
        ctx = await self._browser.new_context(
            viewport={"width": 390, "height": 844},
            is_mobile=True,
            has_touch=True,
            device_scale_factor=2,
        )
        w = Witness(name, ctx, await ctx.new_page(), self)
        await w.join(code, team, profile)
        return w

    async def stop(self) -> None:
        if self._browser is not None:
            await self._browser.close()
        if self._pw is not None:
            await self._pw.stop()


class Witness:
    def __init__(self, name: str, ctx: BrowserContext, page: Page, owner: Witnesses) -> None:
        self.name = name
        self.ctx = ctx
        self.page = page
        self.owner = owner
        self.game_id = ""
        self.errors: list[str] = []
        page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: self.errors.append(str(e)))

    async def join(self, code: str, team: str, profile: str) -> None:
        page = self.page
        if profile in THROTTLE:
            cdp = await self.ctx.new_cdp_session(page)
            await cdp.send("Network.enable")
            await cdp.send(
                "Network.emulateNetworkConditions", {"offline": False, **THROTTLE[profile]}
            )
        await page.goto(f"{self.owner.base_url}/join/{code}")
        await page.get_by_label("Your name").fill(self.name)
        await page.get_by_role("button", name="Join", exact=True).click()
        # Then the team picker: tap the team, join it from the bar, land on Play.
        await page.wait_for_url("**/g/*/team", timeout=30_000)
        await page.get_by_role("button", name=team, exact=False).first.click()
        await page.get_by_role("button", name=f"Join {team}", exact=True).click()
        await page.wait_for_url(lambda url: url.rstrip("/").split("/")[-2] == "g", timeout=30_000)
        self.game_id = page.url.split("/g/")[1].split("/")[0]
        self.owner.recorder.event("witness_joined", name=self.name)

    async def offline(self, offline: bool) -> None:
        await self.ctx.set_offline(offline)

    async def board(self) -> dict[str, int]:
        """Team name -> points as the Board screen shows them."""
        if "/board" not in self.page.url:
            await self.page.goto(f"{self.owner.base_url}/g/{self.game_id}/board")
        await self.page.locator("ol li").first.wait_for(timeout=20_000)
        out = {}
        for li in await self.page.locator("ol li").all():
            lines = [x.strip() for x in (await li.inner_text()).splitlines() if x.strip()]
            # rank, name [(you)], points, ...
            name = lines[1].removesuffix(" (you)")
            out[name] = int(lines[2].replace("−", "-"))
        return out

    async def check_board(self, expected: dict[str, int], timeout: float = 20) -> None:
        """The Board must catch up with the server within `timeout` seconds, without reloading
        (live updates only)."""
        rec = self.owner.recorder
        start = time.monotonic()
        seen: dict[str, Any] = {}
        while time.monotonic() - start < timeout:
            try:
                seen = await self.board()
            except Exception as e:
                seen = {"error": str(e)[:100]}
            if seen == expected:
                rec.event(
                    "witness_board_ok", name=self.name, after_s=round(time.monotonic() - start, 1)
                )
                break
            await self.page.wait_for_timeout(1000)
        else:
            rec.finding(
                "browser-board",
                "fail",
                f"{self.name}'s Board shows {seen}, the server says {expected}",
            )
        await self.screenshot("board")
        if self.errors:
            rec.finding(
                "browser-console",
                "warn",
                f"{self.name}: {len(self.errors)} console errors",
                first=self.errors[:5],
            )

    async def screenshot(self, label: str) -> None:
        path = self.owner.shots / f"{self.owner.recorder.scenario}-{self.name}-{label}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        await self.page.screenshot(path=str(path), full_page=True)

    async def close(self) -> None:
        await self.ctx.close()
