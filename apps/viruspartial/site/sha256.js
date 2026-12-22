'use strict';
// SHA-256 in plain JavaScript. Browsers switch off crypto.subtle on http://
// sites, which is how RIPPLE serves everything, so it can't be used here.
// Takes data in pieces, so large files don't have to fit in memory.
class Sha256 {
  constructor() {
    this.h = new Uint32Array([0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]);
    this.w = new Uint32Array(64);
    this.buf = new Uint8Array(64);
    this.used = 0;
    this.total = 0;
  }

  update(bytes) {
    this.total += bytes.length;
    let i = 0;
    if (this.used) {
      const n = Math.min(64 - this.used, bytes.length);
      this.buf.set(bytes.subarray(0, n), this.used);
      this.used += n;
      i = n;
      if (this.used < 64) return this;
      this.block(this.buf, 0);
      this.used = 0;
    }
    for (; i + 64 <= bytes.length; i += 64) this.block(bytes, i);
    this.buf.set(bytes.subarray(i));
    this.used = bytes.length - i;
    return this;
  }

  hex() {
    const pad = new Uint8Array(this.used < 56 ? 64 : 128);
    pad.set(this.buf.subarray(0, this.used));
    pad[this.used] = 0x80;
    const view = new DataView(pad.buffer);
    view.setUint32(pad.length - 8, Math.floor(this.total / 0x20000000));
    view.setUint32(pad.length - 4, (this.total * 8) >>> 0);
    for (let i = 0; i < pad.length; i += 64) this.block(pad, i);
    return Array.from(this.h, x => x.toString(16).padStart(8, '0')).join('');
  }

  block(b, o) {
    const w = this.w, K = Sha256.K;
    for (let i = 0; i < 16; i++, o += 4) w[i] = (b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3];
    for (let i = 16; i < 64; i++) {
      const x = w[i - 15], y = w[i - 2];
      const s0 = ((x >>> 7) | (x << 25)) ^ ((x >>> 18) | (x << 14)) ^ (x >>> 3);
      const s1 = ((y >>> 17) | (y << 15)) ^ ((y >>> 19) | (y << 13)) ^ (y >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
    }
    let [a, c1, c, d, e, f, g, h] = this.h;
    for (let i = 0; i < 64; i++) {
      const S1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
      const t1 = (h + S1 + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
      const S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
      const t2 = (S0 + ((a & c1) ^ (a & c) ^ (c1 & c))) | 0;
      h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = c1; c1 = a; a = (t1 + t2) | 0;
    }
    const H = this.h;
    H[0] += a; H[1] += c1; H[2] += c; H[3] += d; H[4] += e; H[5] += f; H[6] += g; H[7] += h;
  }
}
// Round constants: the first 32 bits of the fractional parts of the cube roots
// of the first 64 primes.
Sha256.K = (() => {
  const k = [];
  for (let n = 2; k.length < 64; n++) {
    let prime = true;
    for (let d = 2; d * d <= n; d++) if (n % d === 0) { prime = false; break; }
    if (prime) { const r = Math.cbrt(n); k.push(((r - Math.floor(r)) * 0x100000000) | 0); }
  }
  return Int32Array.from(k);
})();
