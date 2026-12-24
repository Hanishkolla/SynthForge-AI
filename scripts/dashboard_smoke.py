"""Real Chromium smoke against a running local API (optional playwright)."""
from __future__ import annotations
import argparse, json, os
from pathlib import Path
from playwright.sync_api import sync_playwright
def main():
    a=argparse.ArgumentParser();a.add_argument("--url",default="http://127.0.0.1:8765");a.add_argument("--output",type=Path,required=True);a.add_argument("--chromium",default=None);args=a.parse_args()
    token=os.environ["SYNTHFORGE_API_TOKEN"];args.output.mkdir(parents=True,exist_ok=False)
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=args.chromium,headless=True,args=["--no-sandbox"] if args.chromium else [])
        page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto(args.url,wait_until="networkidle")
        page.locator("#token").fill(token);page.locator("#connect").click()
        page.wait_for_function("document.querySelector('#total').textContent !== '—'")
        page.wait_for_function("document.querySelectorAll('#taskRows tr td button').length > 0")
        page.wait_for_function("document.querySelector('#curriculum').textContent.includes('random')")
        page.locator("#taskRows tr:first-child button").click();page.locator("#detail").wait_for(state="visible")
        page.wait_for_function("document.querySelector('#taskDetail').textContent.includes('task_id')")
        page.locator("#taskRows tr:first-child input").check()
        with page.expect_download() as info:page.locator("#export").click()
        data=info.value.path().read_text();record=json.loads(data.splitlines()[0]);assert record["task_id"] and "public_prompt" in record
        page.locator("#family").select_option("document.invoice_extract");page.locator("#seed").fill("94751");page.locator("#generate button").click()
        page.wait_for_function("document.querySelector('#notice').textContent === 'Job completed.'",timeout=30000)
        page.locator("#overview").scroll_into_view_if_needed();page.screenshot(path=args.output/"desktop.png",full_page=False)
        page.set_viewport_size({"width":390,"height":844});page.goto(args.url,wait_until="networkidle")
        page.locator("#token").fill(token);page.locator("#connect").click()
        page.wait_for_function("document.querySelector('#total').textContent !== '—'")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        page.screenshot(path=args.output/"mobile.png",full_page=False)
        browser.close()
    assert not errors,errors
    result={"desktop_and_mobile":True,"public_task_inspected":True,"public_export_downloaded":True,"generation_job_completed":True,"responsive_no_horizontal_overflow":True,"page_errors":errors}
    (args.output/"report.json").write_text(json.dumps(result,indent=2)+"\n");print(result)
if __name__=="__main__":main()
