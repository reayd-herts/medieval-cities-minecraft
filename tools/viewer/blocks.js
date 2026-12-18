// Shared by viewer.js and rate.js: read one export of tools/export_viewer.py (<base>.json and <base>.bin.gz).
// GitHub Pages and http.server send the .bin.gz as application/gzip without Content-Encoding, but a server that
// adds Content-Encoding: gzip hands over the bytes already unpacked: check the gzip magic number.
export async function loadExport(base) {
  const meta = await (await fetch(`${base}.json`)).json();
  let res = await fetch(`${base}.bin.gz`);
  if (!res.ok) res = await fetch(`${base}.bin`);
  let buf = await res.arrayBuffer();
  const head = new Uint8Array(buf, 0, 2);
  if (head[0] === 0x1f && head[1] === 0x8b && buf.byteLength !== meta.bytes)
    buf = await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const { n, W, D } = meta;
  const C = W * D;
  let o = 0;
  const u8 = (len) => { const a = new Uint8Array(buf, o, len); o += len; return a; };
  const a = { x: u8(n), y: u8(n), z: u8(n), c: u8(n), h: u8(C), tc: u8(C), cut: u8(C), hw: u8(C) };
  a.cutAt = new Uint32Array(buf.slice(o, o + 4 * C));
  return { meta, a };
}
