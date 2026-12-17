// Installs the Pyodide wheel (target/pyodide) in Pyodide under Node and puts a real
// map through it: load, the Autoware regulatory elements, a routing graph and a
// shortest path.
//
//   PYODIDE_INDEX_URL=/path/to/pyodide-314.0.8/pyodide/ node tools/smoke_pyodide.mjs
//
// Needs the `pyodide` npm package of the same version as the distribution
// (`npm install pyodide@314.0.8`), and `just pyodide-wheel` first.

import { readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { loadPyodide } from 'pyodide';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const wheels = readdirSync(join(root, 'target/pyodide')).filter((f) => f.endsWith('.whl'));
if (wheels.length !== 1) throw new Error(`expected one wheel in target/pyodide, found ${wheels.length}`);
const py = await loadPyodide({ indexURL: process.env.PYODIDE_INDEX_URL });
await py.loadPackage('micropip');
py.FS.writeFile('/tmp/' + wheels[0], readFileSync(join(root, 'target/pyodide', wheels[0])));
py.FS.writeFile('/tmp/map.osm', readFileSync(join(root, 'tests/data/mapping_example.osm')));
await py.runPythonAsync(`
import micropip
await micropip.install("emfs:/tmp/${wheels[0]}", deps=False)
import lanelet2, lanelet2.io, lanelet2.routing, lanelet2.traffic_rules, lanelet2.projection
import autoware_lanelet2_extension_python.regulatory_elements  # noqa: F401
m = lanelet2.io.load("/tmp/map.osm", lanelet2.projection.UtmProjector(lanelet2.io.Origin(49, 8.4)))
rules = lanelet2.traffic_rules.create(lanelet2.traffic_rules.Locations.Germany,
                                      lanelet2.traffic_rules.Participants.Vehicle)
g = lanelet2.routing.RoutingGraph(m, rules)
start = m.laneletLayer[4984315]
path = g.shortestPath(start, m.laneletLayer[2925017])
assert path is not None and len(path) > 1, path
print(f"pyodide smoke: {len(m.laneletLayer)} lanelets, a path of {len(path)}")
`);
