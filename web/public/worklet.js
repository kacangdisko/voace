// Runs on the audio thread. Resamples arbitrary mic sampleRate -> 16 kHz mono
// and batches 100 ms (1600-sample) int16 PCM chunks + RMS level for live waveform.
// Works in Chrome, Safari, Edge, AND Firefox.
class PCM16Resampler extends AudioWorkletProcessor {
  constructor() {
    super();
    this.targetRate = 16000;
    this.ratio = sampleRate / this.targetRate;
    this.chunkSize = 1600; // 100 ms at 16 kHz
    this.buf = new Int16Array(this.chunkSize);
    this.n = 0;
    this.srcPos = 0;
    this.prevSample = 0;
    this.sumSq = 0;
  }

  process([input]) {
    const ch = input && input[0];
    if (!ch || ch.length === 0) return true;

    if (Math.abs(this.ratio - 1) < 1e-6) {
      for (let i = 0; i < ch.length; i++) {
        this._push(ch[i]);
      }
    } else {
      let pos = this.srcPos;
      while (pos < ch.length) {
        const idx = Math.floor(pos);
        const frac = pos - idx;
        const s0 = idx === 0 ? this.prevSample : ch[idx - 1];
        const s1 = ch[idx];
        const val = s0 + (s1 - s0) * frac;
        this._push(val);
        pos += this.ratio;
      }
      this.srcPos = pos - ch.length;
      this.prevSample = ch[ch.length - 1];
    }
    return true;
  }

  _push(sample) {
    const clamped = Math.max(-1, Math.min(1, sample));
    this.sumSq += clamped * clamped;
    this.buf[this.n++] = Math.round(clamped * 0x7fff);
    if (this.n === this.chunkSize) {
      const rms = Math.sqrt(this.sumSq / this.chunkSize);
      const pcm = this.buf.buffer;
      this.port.postMessage({ pcm, rms }, [pcm]);
      this.buf = new Int16Array(this.chunkSize);
      this.n = 0;
      this.sumSq = 0;
    }
  }
}

registerProcessor("pcm16", PCM16Resampler);
