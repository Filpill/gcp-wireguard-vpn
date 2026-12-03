// Render the WireGuard logo with the asciify engine (shape-vector glyph matching).
// Called by make-logo.sh. Usage: bun render-logo.ts <mark.png> <cols> <lineHeight> <gamma> <out.html>
// ASCIIFY points at a checkout of the asciify repo (default ~/projects/asciify).
import { spawnSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { homedir } from "node:os";
const ASCIIFY = process.env.ASCIIFY ?? `${homedir()}/projects/asciify`;
const { renderCells, resolveCharset, cellsToText } = await import(`${ASCIIFY}/shared/engine/index.ts`);

const [src, colsArg, lhArg, gammaArg, out] = process.argv.slice(2);
const cols = Number(colsArg), lh = Number(lhArg), gamma = Number(gammaArg);
// A monospace cell is ~0.6em wide and lineHeight em tall: keep the logo round.
const rows = Math.round(cols * 0.6 / lh * (1221 / 1200));
const charset = resolveCharset("classic");
const pw = cols * charset.grid.x, ph = rows * charset.grid.y;

const raw = spawnSync("magick", [src, "-filter", "Lanczos", "-resize", `${pw}x${ph}!`, "-depth", "8", "rgb:-"], { maxBuffer: 1 << 26 }).stdout;
const frame = { pixels: new Uint8Array(raw), channels: 3 as const, cellWidth: cols, cellHeight: rows };
const cells = renderCells(frame, { threshold: 8, gamma, color: true }, charset);

// Two colour classes: white dragon vs red circle, decided from the cell's colour.
const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lines: string[] = [];
for (let y = 0; y < rows; y++) {
  let html = "", cur: string | null = null, buf = "";
  const cellsRow: [string, string | null][] = [];
  for (let x = 0; x < cols; x++) {
    const i = y * cols + x;
    const ch = charset.chars[cells.glyphs[i]] ?? " ";
    let cls: string | null = null;
    const packed = cells.fg ? cells.fg[i] : 0;
    if (ch !== " " && packed) {
      const v = packed - 1, r = (v >> 16) & 255, g = (v >> 8) & 255, b = v & 255;
      cls = g > 120 && b > 120 ? "w" : "r";
    }
    cellsRow.push([ch === " " ? " " : ch, ch === " " ? null : cls]);
  }
  while (cellsRow.length && cellsRow[cellsRow.length - 1][0] === " ") cellsRow.pop();
  for (const [ch, cls] of [...cellsRow, ["", "__end"] as [string, string]]) {
    if (cls !== cur) {
      if (buf) html += cur ? `<span class="${cur}">${esc(buf)}</span>` : buf;
      cur = cls; buf = "";
    }
    buf += ch;
  }
  lines.push(html);
}
while (lines.length && !lines[lines.length - 1]) lines.pop();
while (lines.length && !lines[0]) lines.shift();
writeFileSync(out, lines.join("\n"));
console.log(cellsToText(cells, charset.chars));
