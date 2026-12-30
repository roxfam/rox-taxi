// Soft, synthesized fireworks pops and crowd cheers (Web Audio, no files). Off until the visitor turns it on.
let ctx = null, master = null, noise = null;
const listeners = new Set();
export const nySound = { on: false };

function noiseBuffer() {
  const len = ctx.sampleRate * 2;
  const buf = ctx.createBuffer(1, len, ctx.sampleRate);
  const d = buf.getChannelData(0);
  for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
  return buf;
}

export function setSound(on) {
  if (on && !ctx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    ctx = new AC();
    master = ctx.createGain();
    master.gain.value = 0.35;
    master.connect(ctx.destination);
    noise = noiseBuffer();
  }
  if (ctx) (on ? ctx.resume() : ctx.suspend()).catch(() => {});
  nySound.on = on;
  listeners.forEach((fn) => fn(on));
}

export function onSoundChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function noiseHit({ at, dur, freq, q = 1, gain, type = "bandpass", pan = 0 }) {
  const src = ctx.createBufferSource();
  src.buffer = noise;
  src.playbackRate.value = 0.8 + Math.random() * 0.4;
  const f = ctx.createBiquadFilter();
  f.type = type; f.frequency.value = freq; f.Q.value = q;
  const g = ctx.createGain();
  g.gain.setValueAtTime(0.0001, at);
  g.gain.exponentialRampToValueAtTime(gain, at + 0.008);
  g.gain.exponentialRampToValueAtTime(0.0001, at + dur);
  const p = ctx.createStereoPanner ? ctx.createStereoPanner() : null;
  src.connect(f).connect(g);
  if (p) { p.pan.value = pan; g.connect(p).connect(master); } else g.connect(master);
  src.start(at, Math.random() * 1.5, dur + 0.05);
}

// depth: 0.6 (far, quiet, delayed) .. 1.4 (near, louder); pan: -1..1 from screen position.
export function playPop(depth = 1, pan = 0) {
  if (!nySound.on || !ctx) return;
  const at = ctx.currentTime + 0.05 + (1.4 - depth) * 0.35;
  const vol = 0.25 + depth * 0.35;
  // Low thump + bright crack.
  const o = ctx.createOscillator(), og = ctx.createGain();
  o.frequency.setValueAtTime(90, at); o.frequency.exponentialRampToValueAtTime(38, at + 0.35);
  og.gain.setValueAtTime(0.0001, at); og.gain.exponentialRampToValueAtTime(vol * 0.9, at + 0.01); og.gain.exponentialRampToValueAtTime(0.0001, at + 0.5);
  o.connect(og).connect(master); o.start(at); o.stop(at + 0.55);
  noiseHit({ at, dur: 0.6, freq: 900, q: 0.6, gain: vol * 0.7, type: "lowpass", pan });
  // Glittery crackle tail.
  for (let i = 0; i < 10; i++) {
    noiseHit({ at: at + 0.25 + Math.random() * 1.1, dur: 0.03 + Math.random() * 0.04, freq: 2500 + Math.random() * 3500, q: 4, gain: vol * 0.12, pan: pan + (Math.random() - 0.5) * 0.4 });
  }
}

// Distant crowd cheer swelling in and out.
export function playCheer(strength = 1) {
  if (!nySound.on || !ctx) return;
  const at = ctx.currentTime + 0.1, dur = 2.6 + strength * 1.5;
  for (let v = 0; v < 3; v++) {
    const src = ctx.createBufferSource();
    src.buffer = noise; src.loop = true;
    const f = ctx.createBiquadFilter();
    f.type = "bandpass"; f.frequency.value = 700 + v * 450; f.Q.value = 1.6;
    const g = ctx.createGain();
    g.gain.setValueAtTime(0.0001, at);
    g.gain.exponentialRampToValueAtTime(0.06 * strength, at + 0.7);
    g.gain.exponentialRampToValueAtTime(0.0001, at + dur);
    // Wobble the pitch band so it sounds like many voices.
    const lfo = ctx.createOscillator(), lg = ctx.createGain();
    lfo.frequency.value = 3 + v * 1.7; lg.gain.value = 140;
    lfo.connect(lg).connect(f.frequency);
    src.connect(f).connect(g).connect(master);
    src.start(at); src.stop(at + dur); lfo.start(at); lfo.stop(at + dur);
  }
}
