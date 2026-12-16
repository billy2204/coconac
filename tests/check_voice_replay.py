"""Run with Playwright Chromium. The test feeds known ESP PCM and checks
what the actual page schedules, including order, level and cancellation.
"""
from pathlib import Path
import struct
from playwright.sync_api import sync_playwright


def main():
    html = (Path(__file__).resolve().parents[1]/'scripts/monitor.html').read_text()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--mute-audio'])
        page = browser.new_page(viewport={'width':390, 'height':844})
        page.route('http://test.local/**', lambda r:r.fulfill(
            body='["20261217-013000-QUIET"]' if r.request.url.endswith('/clips') else html,
            content_type='application/json' if r.request.url.endswith('/clips') else 'text/html'))
        page.add_init_script("""window.plays=[];
            const start=AudioBufferSourceNode.prototype.start;
            AudioBufferSourceNode.prototype.start=function(...args){
              const data=this.buffer.getChannelData(0);
              plays.push([this.buffer.sampleRate,data.length,data[0],data[data.length-1]]);
              return start.apply(this,args);
            };""")
        sockets=[]
        page.route_web_socket('ws://test.local/**', lambda ws:sockets.append(ws))
        page.goto('http://test.local/')
        page.wait_for_selector('#source option:nth-child(2)',state='attached')
        assert page.locator('#record').count()==1, 'No ESP32 record and replay control'
        assert 'âm thử' in page.locator('#source option').last.text_content().lower()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert page.locator('#quiet').count()==1,'Cannot select a buffered Wi-Fi-off recording'
        for mode in ['cancel','gap','success','quiet']:
            if mode=='quiet':
                page.check('#quiet')
            page.click('#record')
            page.wait_for_timeout(150)
            ws=sockets[-1]
            assert ws.url.endswith('source=quiet' if mode=='quiet' else 'source=live')
            if mode=='quiet':
                ws.send('{"phase":"recording","seconds":14}')
                page.wait_for_function("document.querySelector('#state').textContent.includes('14')",timeout=1000)
            ws.send('{"mic":1,"version":"0.1.1","model":"FP32"}')
            ws.send('{"blocks":1,"gaps":0,"errors":0,"overflows":0}')
            ws.send(struct.pack('<1600i',*([-4194304]*1600)))
            page.wait_for_timeout(100)
            assert page.evaluate('plays')==[]
            if mode=='cancel':
                page.click('#play')
            elif mode=='gap':
                ws.send('{"blocks":25,"gaps":1,"errors":0,"overflows":0}')
                page.wait_for_function("!active && document.querySelector('#notice').textContent.length>0",timeout=1500)
            else:
                for i in range(149):
                    ws.send(struct.pack('<1600i',*([2097152]*1600)))
                page.wait_for_function('plays.length===1',timeout=2000)
                assert page.evaluate('plays')==[[16000,240000,-.5,.25]]
                if mode=='quiet':
                    assert '15' in page.inner_text('#stats'), 'Missing completed capture duration'
                page.click('#play')
                page.evaluate('plays.length=0')
            assert page.is_enabled('#record')
        browser.close()
    print('PASS muted capture, stop, reject gaps, replay 15 s, sample order and scale')


if __name__ == '__main__':
    main()
