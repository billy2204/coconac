"""Render the production listening graph in Web Audio, with no ESP32 needed.

Run with Python + Playwright Chromium. Detects inadequate rumble rejection,
wrong filter Q, disconnected stages, and a broken bypass control.
"""
from pathlib import Path
import json

from playwright.sync_api import sync_playwright


def main():
    html = (Path(__file__).resolve().parents[1]/"scripts/monitor.html").read_text()
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--mute-audio"])
        page = browser.new_page()
        page.route("http://monitor.test/**", lambda route: route.fulfill(
            body="[]" if route.request.url.endswith("/clips") else html,
            content_type="application/json" if route.request.url.endswith("/clips") else "text/html"))
        # Network transport is outside this check. The audio graph stays real.
        page.add_init_script("""
          window.WebSocket=class { close(){} };
          window.AudioContext=function(){
            const ctx=new OfflineAudioContext(1,48000,16000);
            ctx.resume=async()=>{};ctx.close=async()=>{};
            return ctx;
          };
        """)
        page.goto("http://monitor.test/")
        rows = []
        for cutoff in (80, 0):
            row = page.evaluate("""async cutoff=>{
              document.querySelector('#cut').value=String(cutoff);
              await start();
              const ctx=active.ctx, src=ctx.createBufferSource();
              const buf=src.buffer=ctx.createBuffer(1,48000,16000);
              const x=buf.getChannelData(0);
              for(let i=0;i<x.length;i++)x[i]=.15*Math.sin(2*Math.PI*20*i/16000)+.02*Math.sin(2*Math.PI*1000*i/16000);
              src.connect(active.filter);src.start();
              const y=(await ctx.startRendering()).getChannelData(0);
              const amplitude=hz=>{
                let a=0,b=0;
                for(let i=32000;i<48000;i++){
                  a+=y[i]*Math.cos(2*Math.PI*hz*i/16000);
                  b+=y[i]*Math.sin(2*Math.PI*hz*i/16000);
                }
                return 2*Math.hypot(a,b)/16000;
              };
              const result={cutoff,rumble_db:20*Math.log10(amplitude(20)/.15),tone_db:20*Math.log10(amplitude(1000)/.02)};
              active=null;return result;
            }""", cutoff)
            rows.append(row)
        browser.close()
    print(json.dumps(rows, indent=2))
    # DynamicsCompressor applies automatic makeup gain even below threshold.
    # Compare the actual filtered output with bypass through the same graph.
    rumble = rows[0]["rumble_db"] - rows[1]["rumble_db"]
    tone = rows[0]["tone_db"] - rows[1]["tone_db"]
    assert rumble < -45, (rumble, rows)
    assert abs(tone) < .15, (tone, rows)
    assert abs(rows[1]["rumble_db"] - rows[1]["tone_db"]) < .15, rows[1]
    print("PASS rendered rumble suppression, passband and bypass")


if __name__ == "__main__":
    main()
