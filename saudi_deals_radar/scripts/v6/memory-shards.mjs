// Price memory stored as 16 gzip shards (by FNV-1a hash of the unit key) instead of one file.
// Measured 2026-12-13 on production: 250k units = 83 MB raw JSON / 9.6 MB gzip / 1.4 s parse / 329 MB heap.
// One file at 1M units would be ~331 MB raw — close to V8's ~512 MB string limit. 16 shards keep each file
// ~21 MB raw at 1M units, so the store can grow ~10x further without a format change.
//
// Safety rules:
//  - Reading prefers shards; the legacy single file is read only when NO shard exists (one-time migration).
//  - A partial set of shards (some present, some missing) is refused (STATE_CORRUPT): a missing shard would
//    silently erase a sixteenth of the history, so the run stops and the restore falls back to the backup.
//  - Each shard is written atomically (tmp + rename). Every key lives in exactly one shard, so shards from
//    two different checkpoints are still mutually consistent.
//  - The legacy file is deleted only after all 16 shards were written, so it is never published stale.
import fs from "node:fs/promises";
import { gzipSync, gunzipSync } from "node:zlib";

export const SHARDS = 16;
export const LEGACY = "price-memory.json.gz";
export const shardName = i => `price-memory-${String(i).padStart(2, "0")}.json.gz`;

export function shardOf(key) {
  let h = 0x811c9dc5;
  const s = String(key);
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return h % SHARDS;
}

export function splitMemory(mem) {
  const parts = Array.from({ length: SHARDS }, () => ({}));
  for (const [k, v] of Object.entries(mem)) parts[shardOf(k)][k] = v;
  return parts;
}

const exists = async p => { try { await fs.access(p); return true; } catch { return false; } };
function parseGz(buf, p) {
  try { return JSON.parse(gunzipSync(buf).toString("utf8")); } catch (e) { throw new Error(`STATE_CORRUPT ${p}: ${String(e).slice(0, 120)}`); }
}

export async function readMemory(dir) {
  const present = [];
  for (let i = 0; i < SHARDS; i++) if (await exists(`${dir}/${shardName(i)}`)) present.push(i);
  if (present.length > 0 && present.length < SHARDS) {
    throw new Error(`STATE_CORRUPT ${dir}: ${SHARDS - present.length} of ${SHARDS} price-memory shards missing`);
  }
  if (present.length === SHARDS) {
    const mem = {};
    for (let i = 0; i < SHARDS; i++) {
      const p = `${dir}/${shardName(i)}`;
      const part = parseGz(await fs.readFile(p), p);
      if (!part || typeof part !== "object" || Array.isArray(part)) throw new Error(`STATE_CORRUPT ${p}: not an object`);
      Object.assign(mem, part);
    }
    return { memory: mem, source: "shards" };
  }
  const legacy = `${dir}/${LEGACY}`;
  if (await exists(legacy)) return { memory: parseGz(await fs.readFile(legacy), legacy), source: "legacy" };
  return { memory: {}, source: "empty" };
}

let seq = 0;
export async function writeMemory(dir, mem) {
  const parts = splitMemory(mem);
  for (let i = 0; i < SHARDS; i++) {
    const p = `${dir}/${shardName(i)}`;
    const tmp = `${p}.tmp-${process.pid}-${++seq}`;
    await fs.writeFile(tmp, gzipSync(Buffer.from(JSON.stringify(parts[i])), { level: 6 }));
    await fs.rename(tmp, p);
  }
  await fs.rm(`${dir}/${LEGACY}`, { force: true }); // migrated: never publish the stale single file again
}
