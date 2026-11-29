#!/usr/bin/env python3
"""Add a bounded responsiveness rehearsal to a disposable public-site fixture.

Run after public_site_fixture.py. Never edit production assets. The overlay and
synthetic scrolling/clicks add measurement cost; results are offline observations,
not physical-phone, human-input, live-network or general performance acceptance.
"""
import argparse
import json
from pathlib import Path

PROBE = r"""
(() => {
  'use strict';
  const panel = document.createElement('aside');
  panel.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:99999;background:#fff;color:#111;padding:8px;font:14px monospace;max-height:35vh;overflow:auto';
  const start = document.createElement('button');
  start.id = 'responsiveness-start'; start.textContent = 'Start offline responsiveness rehearsal';
  const output = document.createElement('pre');
  output.id = 'responsiveness-result'; output.style.cssText = 'white-space:pre-wrap;margin:4px 0';
  output.textContent = 'Ready. Synthetic scrolling and room visits; initial loading excluded.';
  panel.append(start, output); document.body.append(panel);
  start.addEventListener('click', () => {
    if (!document.getElementById('room-link-workshop')) {
      output.textContent = 'SETUP REFUSED: Workshop is unavailable. Load the complete matching fixture before measuring.';
      return;
    }
    start.disabled = true;
    const duration = DURATION * 1000, began = performance.now();
    const frames = [], longTasks = [];
    let previous = began, lastAction = began, visits = 0, returns = 0, actionFailures = 0;
    let peakElements = 0, maxAction = 0, observer = null, longTaskSupported = false;
    const collect = entries => {
      for (const item of entries) if (item.startTime >= began && longTasks.length < 1000)
        longTasks.push(item.duration);
    };
    if (window.PerformanceObserver && PerformanceObserver.supportedEntryTypes.includes('longtask')) {
      observer = new PerformanceObserver(list => collect(list.getEntries()));
      observer.observe({type:'longtask'}); longTaskSupported = true;
    }
    const percentile = (values, fraction) => {
      if (!values.length) return null;
      const ordered = [...values].sort((a,b) => a-b);
      return +ordered[Math.ceil((ordered.length-1)*fraction)].toFixed(2);
    };
    function tick(now) {
      frames.push(now-previous); previous = now;
      if (now-lastAction >= 2000) {
        const before = performance.now();
        if (visits === returns) {
          const button = document.getElementById('room-link-workshop');
          if (button) {
            button.click();
            if (document.getElementById('room-link-workshop')?.getAttribute('aria-pressed') === 'true') visits++;
            else actionFailures++;
          } else actionFailures++;
        } else {
          const button = document.getElementById('back-to-rooms');
          if (button) {
            button.click();
            if (document.activeElement?.id === 'room-link-workshop') returns++;
            else actionFailures++;
          } else actionFailures++;
        }
        maxAction = Math.max(maxAction, performance.now()-before);
        peakElements = Math.max(peakElements, document.querySelectorAll('*').length);
        lastAction = now;
      }
      const extent = Math.max(0, document.documentElement.scrollHeight-innerHeight);
      window.scrollTo(0, extent * (0.5-0.5*Math.cos((now-began)/1700)));
      if (now-began < duration && frames.length < 20000) {requestAnimationFrame(tick); return;}
      if (observer) {collect(observer.takeRecords()); observer.disconnect();}
      const back = document.getElementById('back-to-rooms');
      if (visits > returns && back) {
        back.click();
        if (document.activeElement?.id === 'room-link-workshop') returns++;
        else actionFailures++;
      }
      window.scrollTo(0,0);
      output.textContent = JSON.stringify({
        kind:'offline-responsiveness-v1', width:innerWidth,
        elapsedMs:+(now-began).toFixed(2), frames:frames.length,
        frameP50Ms:percentile(frames,.5), frameP95Ms:percentile(frames,.95),
        frameP99Ms:percentile(frames,.99), maxFrameMs:percentile(frames,1),
        framesOver50Ms:frames.filter(value => value>50).length,
        longTaskSupported, longTasks:longTasks.length,
        maxLongTaskMs:percentile(longTasks,1), longTaskCapReached:longTasks.length===1000,
        visits, returns, actionFailures, maxSynchronousActionMs:+maxAction.toFixed(2), peakElements,
        visibility:document.visibilityState, sampleCapReached:frames.length===20000,
        note:'Synthetic clicks and scrolls; overlay/measurement overhead included. No input-latency, heap, physical-device or live-network claim.'
      });
      panel.dataset.complete = 'true';
    }
    requestAnimationFrame(tick);
  });
})();
"""


def prepare(index: Path, seconds: int) -> dict:
    # The fixed viewer gives each viewport 25 seconds including load and steps.
    if not 5 <= seconds <= 10:
        raise ValueError('duration must be 5 through 10 seconds (viewer budget)')
    original = index.read_bytes()
    if b'</body>' not in original:
        raise ValueError('fixture needs a closing body tag')
    output = index.with_name('responsiveness.html')
    script = index.with_name('responsiveness-probe.js')
    steps = index.with_name('responsiveness-steps.json')
    if any(path.exists() for path in (output, script, steps)):
        raise ValueError('probe outputs already exist; use a fresh fixture')
    script.write_text(PROBE.replace('DURATION', str(seconds)))
    output.write_bytes(original.replace(b'</body>', b'<script src="responsiveness-probe.js" defer></script></body>', 1))
    actions = [{'wait': 2000}, {'click': '#responsiveness-start'}]
    actions += [{'wait': 2000}] * ((seconds + 3) // 2)
    actions += [{'click': '#room-link-workshop'}, {'click': '#back-to-rooms'}]
    steps.write_text(json.dumps(actions))
    return {'page': str(output), 'steps': str(steps), 'seconds': seconds,
            'limitation': 'Offline instrumented rehearsal, not live performance acceptance'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('index', type=Path)
    parser.add_argument('--seconds', type=int, default=8)
    args = parser.parse_args()
    print(json.dumps(prepare(args.index, args.seconds)))
