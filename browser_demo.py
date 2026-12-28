"""Run with the installed Studio command, DuckDB extra and Playwright Chromium."""

import json
import os
import sqlite3
import subprocess
from contextlib import closing

from playwright.sync_api import expect, sync_playwright


def exercise(page, url):
    page.set_default_timeout(15000)
    page.goto(url)

    def run(title):
        page.locator("#trusted").check()
        page.locator("#run").click()
        expect(page.locator("#result h2")).to_have_text(title, timeout=15000)

    expect(page.locator("#run")).to_be_disabled()
    run("Counterexample")
    expect(page.locator("#result")).to_contain_text("7000")
    page.locator("#result").evaluate("el=>el.blur()")
    page.screenshot(path="studio.png", full_page=True)

    def read(name):
        with page.expect_download() as info:
            page.get_by_text(name, exact=False).click()
        return info.value.path().read_text()

    report = json.loads(read("evidence.json"))
    sql = read("repro.sql")
    assert report["evidence"]["sql"] == sql
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(sql)
        assert db.execute(report["evidence"]["case"]["candidate"]).fetchall() == [
            (7000,)
        ]
    page.locator("#sample").select_option(index=1)
    expect(page.locator("#run")).to_be_disabled()
    expect(page.locator("#result a")).to_have_count(0)
    run("Bounded match")
    page.locator("#budget").fill("1")
    run("Unknown")
    page.locator("#budget").fill("10000")
    page.locator("#sample").select_option(index=2)
    page.locator("#backend").select_option("duckdb")
    page.set_viewport_size({"width": 390, "height": 844})
    run("Counterexample")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.locator("summary").click()
    page.locator("#schema").fill("{")
    run("Input error")
    print("Verified two engines, four states, mobile width and both downloads")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    with subprocess.Popen(
        ["grainwitness-studio"], stdout=subprocess.PIPE, text=True
    ) as proc:
        try:
            proc.stdout.readline()
            url = proc.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
                print(browser.version)
                exercise(browser.new_page(viewport={"width": 1280, "height": 860}), url)
                browser.close()
        finally:
            proc.terminate()
