"""Preview a trusted local visualize fragment in an offline, temporary browser."""

import argparse
import asyncio
import math
import os
import runpy
import tempfile
import time
from pathlib import Path


def host(directory):
    if directory is not None:
        return (directory / "scripts/render.py").resolve(strict=True)
    if os.environ.get("VISUALIZE_SKILL_DIR"):
        return (Path(os.environ["VISUALIZE_SKILL_DIR"]) / "scripts/render.py").resolve(
            strict=True
        )
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    paths = list(
        (home / "plugins/cache").glob(
            "openai-*/visualize/*/skills/visualize/scripts/render.py"
        )
    )
    if len(paths) != 1:
        raise ValueError(
            "Specify the installed visualize skill directory as the second argument"
        )
    return paths[0]


MEASURE = """() => {
 const root=document.documentElement, problems=[];
 if(root.scrollWidth>root.clientWidth+1) problems.push("horizontal overflow");
 const seen=e=>e.getClientRects().length>0 && getComputedStyle(e).visibility==='visible' && !e.closest('[hidden],.sr-only');
 for(const img of document.images){
   if(seen(img) && (!img.complete || !img.naturalWidth)) problems.push("missing image");
 }
 const targets=document.querySelectorAll('button,input,select,svg,.guide-mark');
 for(const t of targets){
   if(!seen(t))continue;
   const box=t.getBoundingClientRect();
   if(box.left< -1 || box.right>root.clientWidth+1) problems.push("control offscreen "+t.tagName);
   if(t.classList.contains("guide-mark")){
     const a=t.parentElement.querySelector("img").getBoundingClientRect();
     if(box.width<1 || box.height<1 || box.left<a.left-1 || box.right>a.right+1 ||
        box.top<a.top-1 || box.bottom>a.bottom+1) problems.push("mark outside screenshot");
   }
   if(t.tagName.toLowerCase()!=="svg" || box.width>48 || box.height>48)continue;
   for(let p=t.parentElement;p && p!==document.body;p=p.parentElement){
     const style=getComputedStyle(p);
     if(!style.display.includes("flex") || !style.flexDirection.startsWith("row")) continue;
     const row=p.getBoundingClientRect();
     if(box.top<row.top-1 || box.bottom>row.bottom+1) problems.push("icon outside row: "+p.innerText.slice(0,50));
     break;
   }
 }
 const content=Array.from(document.body.children).filter(seen).map(e=>e.getBoundingClientRect().bottom);
 if(!content.length||Math.max(...content)<1) problems.push("empty content");
 return {problems,height:Math.ceil(Math.max(1,...content))};
}"""


async def review(browser, page_html, width, dest, action_timeout):
    ctx = await browser.new_context(
        offline=True,
        viewport={"width": width + 32, "height": 1232},
        color_scheme="dark" if width == 320 else "light",
        has_touch=width == 320,
    )
    page = await ctx.new_page()
    events = []
    page.on("pageerror", lambda e: events.append(str(e)[:120]))
    page.on("popup", lambda _: events.append("popup"))
    page.set_default_timeout(action_timeout * 1000)
    url = "https://preview.invalid/inline"
    await ctx.route("**/*", lambda r: r.abort())
    await page.route(
        url,
        lambda r: r.fulfill(
            status=200, content_type="text/html; charset=utf-8", body=page_html
        ),
    )
    await page.goto(url)
    iframe = await page.locator("iframe").element_handle()
    f = await iframe.content_frame()
    if f is None:
        raise RuntimeError("The renderer did not attach its preview frame")
    await f.wait_for_function(
        "document.body && document.body.children.length>0 && document.readyState==='complete'"
    )
    await f.evaluate(
        "async()=>{await document.fonts.ready; await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))}"
    )
    pos = await iframe.bounding_box()
    if not pos:
        raise RuntimeError("The preview frame is not visible")
    return await inspect_views(page, f, pos, dest, width, events)


async def inspect_views(page, f, pos, dest, width, events):
    switches = f.locator(".local-ui-guide > [data-start] > button")
    count = await switches.count()
    results = []
    for index in range(count or 1):
        problems = []
        suffix = ""
        if count:
            await switches.nth(index).click()
            visible = f.locator('.local-ui-guide .guide-view[aria-hidden="false"]')
            if (
                await visible.count() != 1
                or await f.locator(".guide-view")
                .nth(index)
                .get_attribute("aria-hidden")
                != "false"
            ):
                problems.append("view selection out of sync")
            suffix = f"-{index + 1}"
        data = await f.evaluate(MEASURE)
        if data["height"] > pos["height"] + 1:
            problems.append("very tall; check the full view")
        height = min(data["height"], pos["height"])
        capture = dest.with_name(f"{dest.stem}-{width}{suffix}.png")
        await page.screenshot(
            path=capture,
            clip={"x": pos["x"], "y": pos["y"], "width": width, "height": height},
        )
        results.append((capture, problems + data["problems"] + events))
        events.clear()
    return results


async def run(args):
    deadline = time.monotonic() + args.timeout
    from playwright.async_api import Error as BrowserError

    try:
        return await render_preview(args, deadline)
    except BrowserError as error:
        raise RuntimeError(str(error)) from error


async def launch_browser(chromium, choice, seconds, browser_error):
    deadline = time.monotonic() + seconds
    options = {
        "headless": True,
        "timeout": seconds * 1000,
        "args": [
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-sync",
        ],
    }
    # A headless-shell-only Playwright installation has no full Chromium binary.
    if choice == "chrome":
        return await chromium.launch(channel="chrome", **options)
    try:
        return await chromium.launch(**options)
    except browser_error as exc:
        if choice != "auto" or "executable doesn't exist" not in str(exc).lower():
            raise
        options["timeout"] = remaining(deadline) * 1000
        return await chromium.launch(channel="chrome", **options)


def output_path(folder, name):
    if folder is None:
        folder = Path(tempfile.mkdtemp(prefix="explain-inline-"))
    folder = folder.resolve()
    folder.mkdir(exist_ok=True, parents=True)
    return folder / name


def remaining(deadline):
    budget = deadline - time.monotonic()
    if budget <= 0:
        raise asyncio.TimeoutError
    return budget


async def capture_views(p, args, html, dest, deadline):
    from playwright.async_api import Error as BrowserError

    browser = await launch_browser(
        p.chromium,
        args.browser,
        min(args.launch_timeout, remaining(deadline)),
        BrowserError,
    )
    try:
        budget = remaining(deadline)
        action_timeout = min(args.action_timeout, budget)
        return await asyncio.wait_for(
            asyncio.gather(
                *(review(browser, html, w, dest, action_timeout) for w in (736, 320))
            ),
            timeout=budget,
        )
    finally:
        await browser.close()


async def render_preview(args, deadline):
    from playwright.async_api import async_playwright

    path = args.fragment.resolve(strict=True)
    html = runpy.run_path(str(host(args.visualize_dir)))["render"](path)
    remaining(deadline)
    dest = output_path(args.out, path.name)
    # Cancelling Playwright during its driver handshake can strand a subprocess.
    # Charge setup to the same budget but close resources outside the timed work.
    async with async_playwright() as p:
        batches = await capture_views(p, args, html, dest, deadline)
    results = [entry for batch in batches for entry in batch]
    for image, issues in results:
        print(image, issues or "geometry ok")
    return int(any(issues for _, issues in results))


def seconds(value):
    n = float(value)
    if not math.isfinite(n) or n <= 0 or not math.isfinite(n * 1000):
        raise argparse.ArgumentTypeError(
            "Expected a positive, finite duration in seconds"
        )
    return n


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fragment", type=Path)
    parser.add_argument(
        "visualize_dir",
        type=Path,
        nargs="?",
        help="Trusted installed visualize skill directory",
    )
    parser.add_argument(
        "--browser", choices=("auto", "chrome", "chromium"), default="auto"
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="Local screenshot directory (default: a unique temporary directory)",
    )
    for option, default, purpose in (
        ("timeout", "6", "Overall preview"),
        ("launch-timeout", "2.8", "Browser launch"),
        ("action-timeout", "2", "Individual page actions"),
    ):
        env = "EXPLAIN_INLINE_" + option.upper().replace("-", "_")
        parser.add_argument(
            "--" + option,
            type=seconds,
            default=os.environ.get(env, default),
            help=f"{purpose} in seconds (default {default}, env {env})",
        )
    return parser.parse_args(argv)


def main():
    args = parse_args()
    start = time.perf_counter()
    try:
        code = asyncio.run(run(args))
    except (
        OSError,
        ImportError,
        KeyError,
        RuntimeError,
        ValueError,
        asyncio.TimeoutError,
    ) as err:
        detail = (
            str(err)[:150] or f"Exceeded {args.timeout:g}s total timeout (--timeout)"
        )
        print("Preview unavailable:", type(err).__name__, detail)
        code = 2
    print(f"{time.perf_counter() - start:.2f}s")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
