const fs = require("fs");
const path = require("path");
const solc = require("solc");

const src = "contracts/HerBlocXRegistryV2.sol";
const input = {
  language: "Solidity",
  sources: { [src]: { content: fs.readFileSync(src, "utf8") } },
  settings: {
    optimizer: { enabled: true, runs: 200 },
    evmVersion: "paris",
    outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } },
  },
};

function findImports(p) {
  const full = path.join("node_modules", p);
  return fs.existsSync(full) ? { contents: fs.readFileSync(full, "utf8") } : { error: "not found: " + p };
}

const out = JSON.parse(solc.compile(JSON.stringify(input), { import: findImports }));
let failed = false;
for (const e of out.errors || []) {
  console.log(e.formattedMessage);
  if (e.severity === "error") failed = true;
}
if (failed) process.exit(1);
const c = out.contracts[src].HerBlocXRegistryV2;
fs.mkdirSync("build", { recursive: true });
fs.writeFileSync("build/HerBlocXRegistryV2.json", JSON.stringify({ abi: c.abi, bytecode: c.evm.bytecode.object }, null, 2));
console.log("OK, bytecode bytes:", c.evm.bytecode.object.length / 2);
