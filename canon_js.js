// Verifier side in JavaScript (e.g. a buyer web app): hash every record two ways.
//   naive : JSON.stringify with recursively sorted keys (what a developer would write by hand)
//   jcs   : RFC 8785 via the `canonicalize` package
// Input : a JSON file with [{"id": ..., "record": {...}}]   Output: JSON lines on stdout
const fs = require("fs");
const crypto = require("crypto");
const canonicalize = require("canonicalize");

function sortKeys(v) {
  if (Array.isArray(v)) return v.map(sortKeys);
  if (v && typeof v === "object") {
    const o = {};
    for (const k of Object.keys(v).sort()) o[k] = sortKeys(v[k]);
    return o;
  }
  return v;
}
const sha = (s) => crypto.createHash("sha256").update(Buffer.from(s, "utf8")).digest("hex");

const items = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const out = items.map((it) => ({
  id: it.id,
  naive: sha(JSON.stringify(sortKeys(it.record))),
  jcs: sha(canonicalize(it.record)),
}));
process.stdout.write(JSON.stringify(out));
