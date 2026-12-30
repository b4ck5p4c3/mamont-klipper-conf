// Extend the Mainsail 2.20 Miscellaneous card without modifying the distribution.
(() => {
  if (!document.getElementById('app')) return
  const pin = 'output_pin _chamber_light'
  const fans = ['temperature_fan _controller_fan_01', 'temperature_fan _controller_fan_02']
  const query = [pin, ...fans].map(encodeURIComponent).join('&')
  const box = document.createElement('div')
  box.id = 'mamont-controls'
  box.innerHTML = `
    <style>
      .temperature-panel tr.mamont-group > td {border-top:2px solid #8885!important}
      #mamont-controls .device {display:flex;align-items:center;justify-content:space-between;
        gap:8px;min-height:44px;padding:0 16px;border-top:1px solid #8884;font-size:14px}
      #mamont-controls output {font-variant-numeric:tabular-nums;white-space:nowrap}
      #mamont-controls small {opacity:.72;margin-right:12px}
      #mamont-controls .levels {display:flex;margin:8px 0;border:1px solid #8886;border-radius:8px;overflow:hidden}
      #mamont-controls button {padding:6px 12px;font-size:13px;font-weight:500;min-height:38px}
      #mamont-controls button+button {border-left:1px solid #8886}
      #mamont-controls button[aria-pressed=true] {background:var(--v-primary-base,#1976d2);color:white}
      #mamont-controls button:focus-visible {outline:2px solid currentColor;outline-offset:-3px}
      #mamont-controls button:disabled {opacity:.55}
    </style>
    <div class="device" title="Octopus PA4 · Commanded speed">Electronics Fan 1<output>—</output></div>
    <div class="device" title="Octopus PA5 · Commanded speed">Electronics Fan 2<output>—</output></div>
    <small style="display:block;padding:0 16px 10px" id="fan-source"></small>
    <div class="device">Chamber Light<div class="levels" role="group" aria-label="Chamber light">
      <button disabled>Off</button><button disabled>50%</button><button disabled>100%</button>
    </div></div>`
  const levels = [...box.querySelectorAll('button')]
  const outputs = box.querySelectorAll('output')
  const source = box.querySelector('#fan-source')
  const labels = new Map([
    ['Extruder','Hotend'], ['Heater Bed','Bed'], ['Bed Probe','Probe'],
    ['Host Cpu','Host CPU'], ['Toolhead Mcu','Toolhead MCU']
  ])
  function labelSensors() {
    const panel = document.querySelector('.temperature-panel')
    if (!panel) return
    const walker = document.createTreeWalker(panel, NodeFilter.SHOW_TEXT)
    while (walker.nextNode()) {
      const node = walker.currentNode
      const name = node.data.trim()
      if (name === 'Chamber' || name === 'Host Cpu' || name === 'Host CPU')
        node.parentElement.closest('tr')?.classList.add('mamont-group')
      if (labels.has(name)) node.data = node.data.replace(name, labels.get(name))
    }
  }
  let pending = false
  let changing = false
  async function refresh() {
    if (pending || changing || document.hidden) return
    labelSensors()
    const panel = document.querySelector('.miscellaneous-panel ._fan-slider-subheader')
    if (!panel) return
    const body = panel.closest('.container')?.parentElement?.parentElement
    if (!body || !body.closest('.miscellaneous-panel')) return
    for (const label of body.querySelectorAll('._fan-slider-subheader > span')) {
      if (label.textContent.trim() === 'Fan') label.textContent = 'Part Cooling'
    }
    if (box.parentElement !== body) body.append(box)
    pending = true
    try {
      const response = await fetch('/printer/objects/query?' + query, {cache:'no-store',signal:AbortSignal.timeout(4500)})
      const state = (await response.json()).result.status
      const targets = fans.map(key => state[key].target)
      source.textContent = 'Auto · Host CPU · Target ' + [...new Set(targets)].join(' / ') + ' °C'
      fans.forEach((key,i) => {
        const fan = state[key]
        const rpm = document.createElement('small')
        rpm.textContent = fan.rpm == null ? '' : Math.round(fan.rpm) + ' RPM'
        outputs[i].replaceChildren(rpm, Math.round(fan.speed * 100) + ' %')
      })
      if (!changing) levels.forEach((button,index) => {
        button.setAttribute('aria-pressed', String(Math.abs(state[pin].value - index / 2) < 0.01))
        button.disabled = false
      })
    } catch {
      levels.forEach(button => button.disabled = true)
      source.textContent = ''
      outputs.forEach(o => o.textContent = '—')
    } finally {pending = false}
  }
  levels.forEach((button,index) => {
    button.onclick = async () => {
      changing = true
      levels.forEach(b => b.disabled = true)
      try {
        const response = await fetch('/printer/gcode/script', {
          method:'POST', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({script:'SET_PIN PIN=_chamber_light VALUE=' + index / 2})
        })
        if (!response.ok) throw Error()
        button.title = ''
      } catch {button.title = 'Check the printer connection'}
      finally {setTimeout(() => {changing=false;refresh()}, 450)}
    }
  })
  setInterval(refresh, 2000)
  document.addEventListener('visibilitychange', refresh)
  refresh()
})()
