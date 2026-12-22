'use strict';
/**
 * RFC-6455 WebSocket server — Node.js built-ins only.
 *
 * Fixes vs v1:
 *  - setNoDelay(true) on every socket (kills Nagle buffering for snappy nav)
 *  - head buffer flushed into parser after upgrade
 *  - OP_CONT frames accumulated and flushed on FIN frame
 *  - Double-close guard: socket 'close' event only emits once
 *  - Pong resets alive flag correctly
 *  - close() is idempotent and does not re-emit
 */
const crypto = require('crypto');
const { EventEmitter } = require('events');

const MAGIC = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11';

const OP_CONT  = 0x0;
const OP_TEXT  = 0x1;
const OP_BIN   = 0x2;
const OP_CLOSE = 0x8;
const OP_PING  = 0x9;
const OP_PONG  = 0xA;

// Largest message (single frame, or all fragments together) we will buffer.
// Matches the REST body limit — big enough for a deck full of images.
const MAX_MESSAGE_BYTES = 40 * 1024 * 1024;
const EMPTY = Buffer.alloc(0);
const CLOSE_TIMEOUT_MS = 3000;

class WSClient extends EventEmitter {
  constructor(socket) {
    super();
    this.socket   = socket;
    this.alive    = true;
    this._closed  = false;   // guard against double-close
    this._buf      = EMPTY;  // bytes being parsed (only set inside _onData)
    this._chunks   = [];     // received, not yet parsed
    this._chunkLen = 0;
    this._need     = 2;      // bytes required before the next frame can be parsed
    this._fragParts = null;  // continuation frame accumulator
    this._fragLen   = 0;
    this._fragOp    = 0;

    // Kill Nagle — critical for snappy navigation under LAN conditions
    socket.setNoDelay(true);

    socket.on('data',  (chunk) => this._onData(chunk));
    socket.on('close', ()      => this._onClose());
    socket.on('error', ()      => this._onClose());
  }

  _onClose() {
    if (this._closed) return;   // double-close guard
    this._closed = true;
    this.alive   = false;
    this.emit('close');
  }

  send(text) {
    if (this._closed) return;
    try {
      const payload = Buffer.from(text, 'utf8');
      const len     = payload.length;
      let   header;
      if (len < 126) {
        header    = Buffer.allocUnsafe(2);
        header[0] = 0x81;
        header[1] = len;
      } else if (len < 65536) {
        header    = Buffer.allocUnsafe(4);
        header[0] = 0x81;
        header[1] = 126;
        header.writeUInt16BE(len, 2);
      } else {
        header    = Buffer.allocUnsafe(10);
        header[0] = 0x81;
        header[1] = 127;
        header.writeBigUInt64BE(BigInt(len), 2);
      }
      this.socket.write(Buffer.concat([header, payload]));
    } catch (_) {}
  }

  ping() {
    if (this._closed) return;
    try { this.socket.write(Buffer.from([0x89, 0x00])); } catch (_) {}
  }

  close(code, reason = '') {
    if (this._closed) return;
    this._closed = true;
    this.alive   = false;
    try {
      let frame = Buffer.from([0x88, 0x00]);
      if (code) {
        const body = Buffer.concat([Buffer.alloc(2), Buffer.from(String(reason), 'utf8').slice(0, 123)]);
        body.writeUInt16BE(code, 0);
        frame = Buffer.concat([Buffer.from([0x88, body.length]), body]);
      }
      this.socket.write(frame);
      this.socket.end();
    } catch (_) {}
    // A peer that never finishes the closing handshake would otherwise hold the
    // socket open until the OS gives up on it.
    setTimeout(() => this.socket.destroy(), CLOSE_TIMEOUT_MS).unref();
    this._chunks = [];
    this._fragParts = null;
    this.emit('close');
  }

  // Drop the connection immediately, without a closing handshake — for peers
  // that have stopped responding (heartbeat eviction).
  terminate() {
    if (!this._closed) {
      this._closed = true;
      this.alive   = false;
      this.emit('close');
    }
    this.socket.destroy();
  }

  _onData(chunk) {
    if (this._closed) return;
    // Collect chunks and only join them once a whole frame can be parsed —
    // joining on every chunk made multi-megabyte messages quadratic.
    this._chunks.push(chunk);
    this._chunkLen += chunk.length;
    if (this._chunkLen < this._need) return;
    this._buf = this._chunks.length === 1 ? this._chunks[0] : Buffer.concat(this._chunks, this._chunkLen);
    this._chunks = [];
    this._chunkLen = 0;
    this._need = 2;
    this._parseFrames();
    if (!this._closed && this._buf.length) {
      this._chunks.push(this._buf);
      this._chunkLen = this._buf.length;
    }
    this._buf = EMPTY;
  }

  _parseFrames() {
    while (!this._closed && this._buf.length >= 2) {
      const b0     = this._buf[0];
      const b1     = this._buf[1];
      const fin    = !!(b0 & 0x80);
      const opcode = b0 & 0x0F;
      const masked = !!(b1 & 0x80);
      let   payloadLen = b1 & 0x7F;
      let   offset = 2;

      // RFC 6455 §5.1/§5.5: client frames must be masked; control frames must
      // be unfragmented with ≤125-byte payloads (so a pong always fits too).
      if (!masked) { this.close(1002, 'Client frames must be masked'); return; }
      if (opcode >= 0x8 && (!fin || payloadLen > 125)) { this.close(1002, 'Invalid control frame'); return; }

      if (payloadLen === 126) {
        if (this._buf.length < 4) { this._need = 4; return; }
        payloadLen = this._buf.readUInt16BE(2);
        offset = 4;
      } else if (payloadLen === 127) {
        if (this._buf.length < 10) { this._need = 10; return; }
        payloadLen = Number(this._buf.readBigUInt64BE(2));
        offset = 10;
      }

      // Refuse oversized frames up front instead of buffering until memory runs out.
      const fragSoFar = opcode === OP_CONT ? this._fragLen : 0;
      if (payloadLen + fragSoFar > MAX_MESSAGE_BYTES) {
        this.close(1009, 'Message too big');
        return;
      }

      const maskStart = offset;
      if (masked) offset += 4;
      if (this._buf.length < offset + payloadLen) { this._need = offset + payloadLen; return; }

      let payload = this._buf.subarray(offset, offset + payloadLen);
      if (masked) {
        const mask = this._buf.subarray(maskStart, maskStart + 4);
        payload    = Buffer.from(payload);
        for (let i = 0; i < payload.length; i++) payload[i] ^= mask[i % 4];
      }
      this._buf = this._buf.subarray(offset + payloadLen);

      // Control frames (never fragmented per spec)
      if (opcode === OP_PING) {
        const pong = Buffer.allocUnsafe(2 + payload.length);
        pong[0] = 0x8A; pong[1] = payload.length;
        payload.copy(pong, 2);
        try { if (!this._closed) this.socket.write(pong); } catch (_) {}
        continue;
      }
      if (opcode === OP_PONG) {
        this.alive = true;
        continue;
      }
      if (opcode === OP_CLOSE) {
        this.close(); // echo the close frame, then end and (if needed) destroy the socket
        return;
      }

      // Data frames with fragmentation support
      if (opcode === OP_TEXT || opcode === OP_BIN) {
        if (this._fragParts !== null) { this.close(1002, 'Expected a continuation frame'); return; }
        if (!fin) {
          this._fragOp    = opcode;
          this._fragParts = [payload];
          this._fragLen   = payload.length;
          continue;
        }
        if (opcode === OP_TEXT) this.emit('message', payload.toString('utf8'));
        continue;
      }

      if (opcode === OP_CONT) {
        if (this._fragParts === null) { this.close(1002, 'Unexpected continuation frame'); return; }
        this._fragParts.push(payload);
        this._fragLen += payload.length;
        if (fin) {
          if (this._fragOp === OP_TEXT) this.emit('message', Buffer.concat(this._fragParts, this._fragLen).toString('utf8'));
          this._fragParts = null;
          this._fragLen   = 0;
          this._fragOp    = 0;
        }
        continue;
      }

      this.close(1002, 'Unknown opcode');
      return;
    }
  }
}

class WSServer extends EventEmitter {
  // options.verifyClient(req) → false rejects the upgrade with 403.
  constructor(httpServer, options = {}) {
    super();
    this._verify = options.verifyClient || (() => true);
    httpServer.on('upgrade', (req, socket, head) => this._handleUpgrade(req, socket, head));
  }

  _handleUpgrade(req, socket, head) {
    const reject = (status, extra = '') =>
      socket.end(`HTTP/1.1 ${status}\r\nConnection: close\r\n${extra}Content-Length: 0\r\n\r\n`);
    const key = req.headers['sec-websocket-key'];
    if (req.method !== 'GET' || !key || !/\bwebsocket\b/i.test(req.headers.upgrade || '')) {
      return reject('400 Bad Request');
    }
    if (req.headers['sec-websocket-version'] !== '13') {
      return reject('426 Upgrade Required', 'Sec-WebSocket-Version: 13\r\n');
    }
    if (!this._verify(req)) return reject('403 Forbidden');
    const accept = crypto.createHash('sha1').update(key + MAGIC).digest('base64');
    socket.write(
      'HTTP/1.1 101 Switching Protocols\r\n' +
      'Upgrade: websocket\r\n' +
      'Connection: Upgrade\r\n' +
      `Sec-WebSocket-Accept: ${accept}\r\n\r\n`
    );
    const client = new WSClient(socket);
    if (head && head.length > 0) client._onData(head);
    this.emit('connection', client, req);
  }
}

module.exports = { WSServer, WSClient };
