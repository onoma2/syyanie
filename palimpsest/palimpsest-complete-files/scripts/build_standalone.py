#!/usr/bin/env python3
"""Build a single-file offline PALIMPSEST prototype with an embedded model."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "public" / "palimpsest-model.json"
OUTPUT_PATH = ROOT / "public" / "palimpsest-prototype.html"


HTML = r'''<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="color-scheme" content="dark">
  <title>Палимпсест — standalone prototype</title>
  <style>
    :root{--paper:#ece9dc;--ink:#121411;--panel:#101310;--line:#454940;--soft:#a6aa9f;--screen:#d9ffd2;--acid:#b7e530}
    *{box-sizing:border-box}html{background:var(--paper)}body{margin:0;color:var(--ink);font-family:Arial,Helvetica,sans-serif;background:linear-gradient(100deg,#ece9dc 0 54%,#dcd8c9 100%)}
    button,input{font:inherit}button{cursor:pointer}.page{min-height:100vh;padding:24px clamp(18px,4vw,72px) 40px;display:grid;grid-template-rows:auto 1fr auto;gap:32px}
    header,footer{display:flex;align-items:center;justify-content:space-between;font-size:11px;font-weight:700;letter-spacing:.13em;text-transform:uppercase}
    .brand{display:flex;align-items:center;gap:12px}.brand i{width:34px;height:2px;background:var(--acid)}
    main{display:grid;grid-template-columns:minmax(300px,.8fr) minmax(610px,1.2fr);align-items:center;gap:clamp(32px,6vw,96px);max-width:1500px;width:100%;margin:auto}
    .copy{max-width:570px}.eyebrow{margin:0 0 18px;font-size:12px;font-weight:800;letter-spacing:.17em}.copy h1{margin:0;font-size:clamp(64px,9vw,148px);font-weight:900;letter-spacing:-.07em;line-height:.78;text-transform:uppercase}.lead{max-width:540px;margin:34px 0 24px;font-size:clamp(17px,1.5vw,23px);line-height:1.4}.data{display:flex;flex-wrap:wrap;gap:8px 20px;font:700 11px/1.3 monospace;text-transform:uppercase}.data span{border-bottom:2px solid var(--acid);padding-bottom:5px}
    .panel{color:#e5e6df;background:linear-gradient(145deg,#181b18,#0b0d0b);border:1px solid #454a42;border-radius:4px;padding:20px;box-shadow:0 24px 60px #191a173b,inset 0 0 0 1px #000;min-width:0}
    .top{display:flex;justify-content:space-between;font:700 11px monospace;letter-spacing:.12em}.status{color:#7e837a}.status.run{color:var(--acid)}
    .screen{margin:16px auto 22px;border:10px solid #050705;background:#050806;box-shadow:inset 0 0 0 1px #394038,0 0 0 1px #000;max-width:680px}.screen canvas{display:block;width:100%;aspect-ratio:2/1;image-rendering:pixelated}
    .controls{display:grid;grid-template-columns:1fr 1.15fr 1.15fr 1fr;gap:12px;align-items:start}.control,.encoder{display:grid;justify-items:center;gap:7px;min-width:0}.label{font:700 9px monospace;letter-spacing:.06em;text-align:center;white-space:nowrap;color:#b4b8ae}.value{font:700 11px monospace;color:var(--acid)}
    input[type=range]{width:100%;accent-color:var(--acid)}.encoder-row{display:flex;align-items:center;gap:5px}.encoder-row button{width:30px;height:30px;color:#e6e7df;background:#1a1d19;border:1px solid #545a50;border-radius:50%}.encoder-row .select{width:45px;height:45px;background:radial-gradient(circle at 40% 35%,#30352e,#111310 68%);border-color:#70766a;font-weight:800}.param{font:700 10px monospace;color:var(--acid)}
    .transport{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:18px}.transport button{border:1px solid #6a7064;background:transparent;color:#f0f1e9;padding:12px;font-size:10px;font-weight:800;letter-spacing:.1em}.transport .start{background:var(--acid);border-color:var(--acid);color:#141711}.transport button:disabled{opacity:.45;cursor:not-allowed}
    .io{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:15px;padding-top:13px;border-top:1px solid #42473f;font:9px monospace;color:#aeb2a8}.io b{color:#edf0e6}.offline{padding:9px 12px;border:1px solid #b7b3a5;background:#e3dfd1;font:700 10px monospace;text-transform:uppercase}
    @media(max-width:980px){main{grid-template-columns:1fr}.copy{max-width:760px}.copy h1{font-size:clamp(62px,18vw,132px)}.panel{max-width:800px;width:100%;margin:auto}}
    @media(max-width:620px){.page{padding:18px 12px 26px}.controls{grid-template-columns:1fr 1fr}.panel{padding:13px}.screen{border-width:7px}.io{grid-template-columns:1fr 1fr}.copy h1{font-size:19vw}.lead{font-size:16px}header .edition{display:none}}
  </style>
</head>
<body>
  <div class="page">
    <header><span class="brand">PALIMPSEST <i></i> GRAPH SEQUENCER</span><span class="edition">SINGLE FILE / OFFLINE</span></header>
    <main>
      <section class="copy">
        <p class="eyebrow">GRAPH SEQUENCER × WAVETABLE</p>
        <h1>Палимпсест</h1>
        <p class="lead">64 состояния образуют граф переходов. Каждый clock пересчитывает маршрут, ритмическое событие и кадр wavetable.</p>
        <div class="data" id="data"></div>
      </section>
      <section class="panel" aria-label="Интерактивный прототип Палимпсеста">
        <div class="top"><span>PALIMPSEST / T41</span><span class="status" id="status">IDLE</span></div>
        <div class="screen"><canvas id="oled" width="128" height="64" aria-label="OLED 128 by 64"></canvas></div>
        <div class="controls">
          <label class="control"><span class="label">VECTOR / CV1</span><input id="vector" type="range" min="0" max="1" step=".01" value=".63"><span class="value" id="vector-value">63</span></label>
          <div class="encoder"><span class="label">ENCODER / GRAPH</span><div class="encoder-row"><button data-graph="-1">−</button><button class="select" id="graph-select">1</button><button data-graph="1">+</button></div><span class="param" id="graph-param">VECTOR</span></div>
          <div class="encoder"><span class="label">ENCODER / WAVE</span><div class="encoder-row"><button data-wave="-1">−</button><button class="select" id="wave-select">1</button><button data-wave="1">+</button></div><span class="param" id="wave-param">MORPH</span></div>
          <label class="control"><span class="label">VARIATION / CV2</span><input id="variation" type="range" min="0" max="1" step=".01" value=".38"><span class="value" id="variation-value">38</span></label>
        </div>
        <div class="transport"><button class="start" id="run" disabled>START</button><button id="feedback" disabled>APPLY FEEDBACK</button></div>
        <div class="io"><span><b>TR1</b> CLOCK</span><span><b>TR2</b> FEEDBACK</span><span><b>OUT A</b> PITCH</span><span><b>OUT B</b> GATE</span></div>
      </section>
    </main>
    <footer><span>ORN8 · TEENSY 4.1 · OLED 128×64</span><span class="offline">Открывается без интернета</span></footer>
  </div>
  <script id="palimpsest-model" type="application/json">__MODEL_JSON__</script>
  <script>
    (() => {
      const model = JSON.parse(document.getElementById('palimpsest-model').textContent);
      const graphNames = ['VECTOR','VAR','DECAY','RANGE'];
      const graphKeys = ['vector','variation','decay','range'];
      const waveNames = ['MORPH','TEXTURE','LEVEL'];
      const waveKeys = ['morph','texture','level'];
      const controls = {vector:.63,variation:.38,decay:.997,range:.72};
      const voice = {morph:.34,texture:.28,level:.82};
      const live = {cell:0,acc:0,fire:false,tick:0,pitch:0};
      let graphIndex=0,waveIndex=0,running=false,timer=null,audio=null;
      let adaptiveWeights = model.cells.map(c => .08 + c.density * .18);
      try { const saved=JSON.parse(localStorage.getItem('palimpsest-feedback-v1')); if(saved?.length===64) adaptiveWeights=saved; } catch (_) {}
      live.cell=model.cells.reduce((a,b)=>b.density>a.density?b:a).id;
      live.pitch=model.cells[live.cell].pitchSemitones;

      const $ = id => document.getElementById(id);
      $('data').innerHTML=`<span>${model.profile.tracks} поездок</span><span>${model.profile.points.toLocaleString('ru-RU')} точек</span><span>${model.profile.totalDistanceKm.toFixed(1)} км данных</span>`;
      $('run').disabled=false;$('feedback').disabled=false;

      function seededNoise(value){const x=Math.sin(value*12.9898+78.233)*43758.5453;return x-Math.floor(x)}
      function softmax(values){const max=Math.max(...values),e=values.map(v=>Math.exp(v-max)),sum=e.reduce((a,b)=>a+b,0);return e.map(v=>v/sum)}
      function choose(items,weights,random){let p=random;for(let i=0;i<items.length;i++){p-=weights[i];if(p<=0)return items[i]}return items.at(-1)}

      function draw(){
        const canvas=$('oled'),ctx=canvas.getContext('2d'),cell=model.cells[live.cell];
        ctx.imageSmoothingEnabled=false;ctx.fillStyle='#050806';ctx.fillRect(0,0,128,64);ctx.strokeStyle=ctx.fillStyle='#d9ffd2';ctx.lineWidth=1;ctx.font='7px monospace';ctx.textBaseline='top';
        ctx.fillText('GRAPH',2,2);ctx.fillText('WAVE',67,2);ctx.fillRect(63,0,1,64);
        cell.next.slice(0,6).forEach((next,i)=>{const angle=i/6*Math.PI*2-Math.PI/2,r=15+next.p*7,x=Math.round(31+Math.cos(angle)*r),y=Math.round(29+Math.sin(angle)*r);ctx.strokeRect(x-1,y-1,3,3);ctx.beginPath();ctx.moveTo(31,29);ctx.lineTo(x,y);ctx.stroke()});
        ctx.fillRect(28,26,7,7);if(live.fire)ctx.strokeRect(26,24,11,11);ctx.fillText(String(live.pitch).padStart(2,'0'),48,18);
        ctx.strokeRect(3,50,56,5);ctx.fillRect(4,51,Math.max(1,Math.round(54*live.acc)),3);ctx.fillText(graphNames[graphIndex],2,57);ctx.fillText(String(Math.round(controls[graphKeys[graphIndex]]*100)).padStart(3,'0'),46,57);
        ctx.beginPath();cell.wave.forEach((v,i)=>{const x=66+i*(59/Math.max(cell.wave.length-1,1)),y=29-v*15;i?ctx.lineTo(x,y):ctx.moveTo(x,y)});ctx.stroke();
        [...adaptiveWeights].map((value,id)=>({value,id})).sort((a,b)=>b.value-a.value).slice(0,12).forEach((item,i)=>{const h=Math.max(1,Math.round(item.value*10));ctx.fillRect(68+i*5,48-h,3,h)});
        ctx.fillText(waveNames[waveIndex],67,53);ctx.fillText(String(Math.round(voice[waveKeys[waveIndex]]*100)).padStart(3,'0'),108,53);
      }

      async function ensureAudio(){
        if(audio){await audio.context.resume();return}
        const context=new (window.AudioContext||window.webkitAudioContext)(),osc=context.createOscillator(),gain=context.createGain(),filter=context.createBiquadFilter();
        filter.type='lowpass';filter.frequency.value=6200;filter.Q.value=.7;gain.gain.value=.0001;osc.connect(gain).connect(filter).connect(context.destination);osc.start();audio={context,osc,gain};await context.resume();
      }
      function sound(cell,target,fire,pitch){
        if(!audio)return;const real=new Float32Array(cell.harmonics.length+1),imag=new Float32Array(cell.harmonics.length+1);
        cell.harmonics.forEach(([r,i],index)=>{const [tr,ti]=target.harmonics[index],tilt=1+voice.texture*(index/cell.harmonics.length)*.8;real[index+1]=(r*(1-voice.morph)+tr*voice.morph)*tilt;imag[index+1]=(i*(1-voice.morph)+ti*voice.morph)*tilt});
        audio.osc.setPeriodicWave(audio.context.createPeriodicWave(real,imag));if(!fire)return;const now=audio.context.currentTime,f=55*2**((pitch+12)/12);audio.osc.frequency.cancelScheduledValues(now);audio.osc.frequency.setTargetAtTime(f,now,.008);audio.gain.gain.cancelScheduledValues(now);audio.gain.gain.setValueAtTime(.0001,now);audio.gain.gain.exponentialRampToValueAtTime(.32*voice.level,now+.012);audio.gain.gain.exponentialRampToValueAtTime(.0001,now+.05+cell.gate*.16);
      }
      function clock(){
        const source=model.cells[live.cell],candidates=source.next.slice(0,6),angle=controls.vector*Math.PI*2,vector=[Math.cos(angle),Math.sin(angle)];
        const scores=candidates.map(({id,p})=>{const c=model.cells[id],alignment=c.direction[0]*vector[0]+c.direction[1]*vector[1],weight=Math.log(.04+adaptiveWeights[id]);return(Math.log(p+1e-7)+1.35*alignment+(1.1-2.2*controls.variation)*weight)/(.22+1.25*controls.variation)});
        const selected=choose(candidates,softmax(scores),seededNoise(live.tick+live.cell*.31)),next=model.cells[selected.id],alignment=next.direction[0]*vector[0]+next.direction[1]*vector[1],mismatch=Math.max(0,Math.min(1,(1-alignment)*.5));
        live.acc+=.22+.74*mismatch+.18*next.irregularity;live.fire=live.acc>=1;if(live.fire){live.acc-=1;adaptiveWeights[next.id]=Math.min(1,adaptiveWeights[next.id]+.035)}adaptiveWeights=adaptiveWeights.map(v=>v*controls.decay);live.cell=next.id;live.pitch=Math.round(12+(next.pitchSemitones-12)*controls.range);live.tick++;sound(next,model.cells[next.next[0].id],live.fire,live.pitch);draw();
      }
      function refresh(){
        $('vector').value=controls.vector;$('variation').value=controls.variation;$('vector-value').textContent=Math.round(controls.vector*100);$('variation-value').textContent=Math.round(controls.variation*100);$('graph-param').textContent=graphNames[graphIndex];$('wave-param').textContent=waveNames[waveIndex];$('graph-select').textContent=graphIndex+1;$('wave-select').textContent=waveIndex+1;draw();
      }
      $('vector').addEventListener('input',e=>{controls.vector=+e.target.value;refresh()});$('variation').addEventListener('input',e=>{controls.variation=+e.target.value;refresh()});
      $('graph-select').onclick=()=>{graphIndex=(graphIndex+1)%graphNames.length;refresh()};$('wave-select').onclick=()=>{waveIndex=(waveIndex+1)%waveNames.length;refresh()};
      document.querySelectorAll('[data-graph]').forEach(button=>button.onclick=()=>{const key=graphKeys[graphIndex],step=key==='decay'?.0005:.03,min=key==='decay'?.985:0,max=key==='decay'?.9995:1;controls[key]=Math.max(min,Math.min(max,controls[key]+step*+button.dataset.graph));refresh()});
      document.querySelectorAll('[data-wave]').forEach(button=>button.onclick=()=>{const key=waveKeys[waveIndex];voice[key]=Math.max(0,Math.min(1,voice[key]+.03*+button.dataset.wave));refresh()});
      $('run').onclick=async()=>{if(!running)await ensureAudio();running=!running;$('run').textContent=running?'STOP':'START';$('status').textContent=running?'RUN':'IDLE';$('status').classList.toggle('run',running);if(running)timer=setInterval(clock,134);else clearInterval(timer)};
      $('feedback').onclick=()=>{adaptiveWeights[live.cell]=Math.min(1,adaptiveWeights[live.cell]+.24);try{localStorage.setItem('palimpsest-feedback-v1',JSON.stringify(adaptiveWeights))}catch(_){}live.fire=true;draw()};
      refresh();
    })();
  </script>
</body>
</html>
'''


def main() -> None:
    model_json = MODEL_PATH.read_text(encoding="utf-8").replace("<", "\\u003c")
    OUTPUT_PATH.write_text(HTML.replace("__MODEL_JSON__", model_json), encoding="utf-8")
    print(f"wrote {OUTPUT_PATH} ({OUTPUT_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
