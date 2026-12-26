"""Run with Playwright while the web verification server is running."""
import os
import shutil
from pathlib import Path
Path("results").mkdir(exist_ok=True)
from playwright.sync_api import sync_playwright


def verify(page):
    page.wait_for_function("!document.querySelector('#run').disabled")
    assert page.is_visible('#output'), page.inner_text('#status')
    return [float(x) for x in page.locator('strong').all_inner_texts()]


def verify_results(page, nodes, supports):
    page.wait_for_selector('#plots g.xtick text')
    # Plotly overlays another SVG above its traces. It must stay transparent.
    assert page.locator('#plots svg.main-svg').evaluate_all(
        "els=>els.length>=2 && els.every(el=>getComputedStyle(el).backgroundImage==='none')")
    for button, count in [('showDisplacements', nodes), ('showReactions', supports)]:
        page.click('#'+button)
        assert page.locator('#nodeTable tbody tr').count()==count
        page.fill('#nodeFilter','N12')
        assert 0 < page.locator('#nodeTable tbody tr:visible').count() < count
        page.click('#closeDetail')


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page(viewport={'width': 1310, 'height': 950})
    errors = []
    page.on("pageerror", lambda error: errors.append(error))
    page.goto(os.getenv('WEB_URL','http://127.0.0.1:3000/'))
    pressure, contact, _, reaction = verify(page)
    verify_results(page,290,289)
    assert page.locator("[data-load=MZ]").count() == 1
    page.click("[data-id=Q1]")
    assert page.locator("tr.active").count() == 4
    assert "Bearing Pressure" in page.inner_text("#plateDialog")
    page.click("#closeDetail")
    page.select_option("#metric", index=2)
    assert page.locator("tr.active td").first.inner_text() == "Q1"
    page.click("#loads")
    assert page.locator("[data-load]").count() == 0
    page.click("#loads")
    page.select_option("#metric", index=0)
    assert abs(contact - 60.358) < .01 and reaction == 100
    page.wait_for_selector('#viewport canvas')
    assert page.input_value('#digits')=='2'
    page.check('#dots')
    page.check('#meshEdges')
    page.check('#corners')
    assert page.locator('#scene .plateCorner').count()==289
    page.select_option('#mode','bearing')
    page.wait_for_selector('#scaleBar b')
    assert page.locator('#scaleBar b').count()==10
    page.locator('#viewport canvas').click()
    page.wait_for_selector('#plateDialog')
    page.click('#closeDetail')
    page.select_option('#digits','3')
    assert len(page.locator('strong').first.inner_text().split('.')[1])==3
    for mode in ('geometry','pressure','pm'):
        page.select_option('#mode',mode)
        page.wait_for_function("!document.querySelector('#vtk').hidden && document.querySelector('#vtk').naturalWidth>0")
        page.locator('article').first.screenshot(path=f'results/{mode}.png')
    assert page.locator('#curves .js-plotly-plot').count()==2
    assert page.locator('#plots .js-plotly-plot').count()==2
    page.select_option('#cut',index=1)
    for key in ('beamAxes','plateAxes','nodeIDs','plateIDs','rxns'):
        page.check('#'+key)
    assert page.locator('#scene text').count()>500
    assert page.locator('#reactions tbody tr').count()==290
    page.select_option('#mode','geometry')
    page.fill('#FY','100')
    page.fill('#MZ','0')
    page.fill('#anchor','100000')
    page.click('#run')
    assert verify(page)[3]==-100
    assert page.locator('#reactions').inner_text().count('Anchor')==4
    page.fill('#anchor','0')
    page.select_option('#spring','tension')
    page.click('#run')
    assert verify(page)[3]==-100
    page.select_option('#spring','both')
    page.select_option('#connection','H')
    page.select_option("#material","steel")
    page.fill("#thickness","0.03")
    page.click('#run')
    assert verify(page)[3]==-100
    assert "Mp" in page.inner_text("#strip")
    page.select_option('#preset',index=1)
    verify(page)
    page.fill('#MZ', '0')
    assert not page.is_visible('#output')
    page.click('#run')
    pressure, contact, _, reaction = verify(page)
    assert abs(pressure - 6.25) < .01 and contact == 100 and reaction == 100
    page.select_option('#preset', index=2)
    assert verify(page)[3] == 100
    page.click('#top')
    assert page.locator("[data-load=FY]").count() == 0
    assert page.locator("[data-load=FX]").count() == 4
    page.select_option('#metric', index=2)
    assert page.locator('polygon').count() == 64
    with page.expect_download() as download:
        page.click('#save')
    assert download.value.suggested_filename == '3D-Analysis-report.json'
    assert '연직 평형 일치' in page.inner_text('#balance')
    assert page.locator('polygon[data-id="Q1"]').count() == 1
    page.fill('#FY', '-50')
    with page.expect_download() as draft:
        page.click('#draft')
    page.fill('#FY', '-30')
    page.set_input_files('#file', draft.value.path())
    page.wait_for_function("document.querySelector('#FY').value === '-50'")
    assert verify(page)[3] == 200
    page.set_input_files('#file', download.value.path())
    page.wait_for_function("document.querySelector('#FY').value === '-25'")
    assert verify(page)[3] == 100
    page.click('#iso')
    page.screenshot(path='results/standalone.png', full_page=True)
    page.fill('#mesh' , '0.1')
    page.click('#run')
    page.wait_for_selector('text=해석 실패', timeout=4000)
    page.select_option('#preset',index=2)
    verify(page)
    page.select_option('#footprint','ring')
    page.select_option('#pedestal','octagon')
    page.fill('#pw','0.5')
    page.fill('#soilHeight','0.8')
    page.fill('#tog','1')
    page.fill('#grout','0.05')
    page.select_option('#weight','on')
    page.click('#run')
    assert abs(verify(page)[3]-389.987)<.001
    assert page.input_value('#height')=='1.75'
    page.click('#larger')
    page.wait_for_function("!document.querySelector('#vtk').hidden && !document.querySelector('#notice').textContent")
    page.locator('article').first.screenshot(path='results/ring.png')
    page.click('#zoomIn')
    page.click('#top')
    page.click('[data-id="Q5"]')
    page.wait_for_function("document.querySelectorAll('#inspection .js-plotly-plot').length===4")
    for plot in page.locator('#inspection .chart').all():
        for axis in ('x','y'):
            assert plot.locator(f'g.{axis}tick text').count()==11
    page.locator('#plateDialog').screenshot(path='results/detail.png')
    page.click('#closeDetail')
    page.select_option('#ties','custom')
    page.uncheck('#pairs input[value="4"]')
    page.fill('#tieOffset','0.2')
    page.click('#run')
    assert verify(page)[3]>389.987
    assert '연직 평형 일치' in page.inner_text('#balance')
    page.wait_for_function("!document.querySelector('#vtk').hidden && !document.querySelector('#notice').textContent")
    page.locator('article').first.screenshot(path='results/ties.png')
    page.select_option('#mode','plan')
    page.wait_for_selector('#drawing text')
    assert 'C1' in page.text_content('#drawing')
    page.click('#swap')
    page.wait_for_selector('#drawing text')
    assert 'Tie top EL +0.200' in page.text_content('#drawing')
    page.click('#columnCut')
    page.wait_for_selector('#drawing text')
    assert 'C1' in page.text_content('#drawing')
    page.locator('#drawing').screenshot(path='results/ties_section.png')
    page.goto(page.url.rstrip('/')+'/example')
    page.wait_for_selector('#stats:not(:empty)')
    verify_results(page,231,221)
    page.click('#pressure')
    page.wait_for_selector('#scaleBar b')
    assert page.locator('#scaleBar b').count()==10
    page.select_option('#graphCut',index=1)
    page.wait_for_selector('#plots .js-plotly-plot')
    assert page.evaluate("document.querySelector('#plots .js-plotly-plot').layout.yaxis.tickvals.length")==11
    assert not errors, errors
    browser.close()
