# simple_lanelet2 task runner.
#
# The two virtualenvs are the heart of the workflow:
#   .venv      our library, built by maturin
#   .venv-ref  the real lanelet2==1.2.3 from PyPI, kept pristine
# `just diff` runs every test case under both and compares the output.

default: build diff

# Create both virtualenvs. Safe to re-run.
venvs:
    uv venv --python 3.11 .venv
    uv pip install --python .venv maturin
    uv venv --python 3.11 .venv-ref
    uv pip install --python .venv-ref lanelet2==1.2.3
    uv pip freeze --python .venv-ref > tests/ref-requirements.txt

# Build and install into .venv. --no-sync keeps `uv run` from re-syncing (and thus
# rebuilding and reinstalling) the project on every invocation.
build:
    uv run --no-sync --python .venv maturin develop --uv

# The Autoware oracle's counterpart: our wheel on Python 3.10, so that both sides of
# an `# ORACLE: aw` case speak the same ABI. The reference itself is a ROS overlay
# workspace, reached by sourcing it -- see SIMPLE_LL2_AW_SETUP in tests/runner.py.
venv-aw: build-wheel
    # 3.12 to match the pinned oracle: both sides of an `# ORACLE: aw`
    # comparison must be the same interpreter, and RoboStack picks it.
    uv venv --python 3.12 .venv-aw
    uv pip install --python .venv-aw --reinstall target/wheels/*.whl

# A real wheel rather than an editable install; `# ORACLE: aw` cases need one.
build-wheel:
    rm -f target/wheels/*.whl
    uv run --no-sync --python .venv maturin build --out target/wheels

build-release:
    uv run --no-sync --python .venv maturin develop --uv --release

# The cross-implementation diff harness. Runs under .venv's interpreter because it
# needs tomllib (3.11+); it imports nothing from either environment itself.
diff *ARGS:
    ./.venv/bin/python tests/runner.py {{ARGS}}

# Faster dev loop: only assert REF == COMPAT, skip the COMPAT-vs-FIXED check.
diff-compat *ARGS:
    ./.venv/bin/python tests/runner.py --mode compat {{ARGS}}

# API-surface burn-down.
coverage:
    ./.venv/bin/python tests/runner.py --coverage

# All three streams for one case, side by side.
show CASE:
    ./.venv/bin/python tests/runner.py --show {{CASE}}

test-rust:
    cargo test --workspace

# Upstream's own test suite, run unmodified against our implementation, in both
# modes. It passes either way: none of the repaired defects is one upstream tests.
# Upstream's own tests, fetched at HEAD rather than read from the vendored copies.
# Reports separately on tests that fail (we are incompatible) and tests that merely
# changed (our copies are stale). This is what CI runs.
upstream-fresh:
    python3 tools/fetch_upstream_tests.py || true
    ./.venv/bin/python -m pytest tests/upstream-fresh -q
    LANELET2_BUG_COMPAT=1 ./.venv/bin/python -m pytest tests/upstream-fresh -q

upstream-tests:
    LANELET2_BUG_COMPAT=1 ./.venv/bin/python -m pytest tests/upstream -q
    ./.venv/bin/python -m pytest tests/upstream -q
    # The extension's own tests, likewise unmodified.
    LANELET2_BUG_COMPAT=1 ./.venv/bin/python -m pytest tests/upstream-awext -q
    ./.venv/bin/python -m pytest tests/upstream-awext -q

# Regenerate the type stubs from the built extension.
stubs: build
    ./.venv/bin/python tools/gen_stubs.py

# A Pyodide wheel, into target/pyodide (README, "Pyodide"). Needs pyodide-build with
# its xbuildenv and emsdk installed, and `rustup target add wasm32-unknown-emscripten`.
# `pyodide build` makes only the last directory of -o, and a fresh clone has no target/.
pyodide-wheel:
    rm -rf target/pyodide
    mkdir -p target
    pyodide build -o target/pyodide

# The Pyodide wheel loaded in Node, a map routed through it. PYODIDE_INDEX_URL names a
# Pyodide distribution of the version the wheel is built for; `pyodide` must be
# resolvable from the repository (npm install pyodide@<that version>).
pyodide-smoke: pyodide-wheel
    node tools/smoke_pyodide.mjs

# The WebAssembly map viewer. `web/pkg` and `web/sample` are build outputs.
web:
    tools/build_web.sh
    node tools/smoke_web.mjs

# The same, plus a real browser driving the demo, the iframe and the element.
# Needs Playwright; without it the script says so and passes.
web-test: web
    node tools/browser_test.mjs

# Build it and serve it; ES modules and fetch both need a real origin.
web-serve:
    tools/build_web.sh
    python3 -m http.server 8000 --directory web

# A map to an SVG, without a browser anywhere.
svg MAP OUT="map.svg":
    cargo run --release -p ll2-viz --example osm2svg -- {{MAP}} {{OUT}}

# The same, drawn in relief from the elevation the map's nodes carry. EXAGGERATE
# multiplies it, for a map that is kilometres wide and tens of metres tall.
svg3d MAP OUT="map-3d.svg" YAW="30" PITCH="55" EXAGGERATE="1":
    cargo run --release -p ll2-viz --example osm2svg -- {{MAP}} {{OUT}} \
        --3d --yaw={{YAW}} --pitch={{PITCH}} --exaggerate={{EXAGGERATE}}

# A map to a scene as JSON, for a renderer that is not in this repository.
scene MAP OUT="scene.json" NAME="map":
    cargo run --release -p ll2-viz --example scene2json -- {{MAP}} {{OUT}} {{NAME}}

# A map to a Rerun recording, keeping the elevations. Open it with `rerun map.rrd`.
# FLAGS turn on the optional layers: --centerlines, --points,
# --traffic-light-facing, --traffic-light-link. OUT must be given when FLAGS are.
rrd MAP OUT="map.rrd" *FLAGS:
    cargo run --release -p ll2-rerun --example osm2rrd -- {{MAP}} {{OUT}} {{FLAGS}}

# The same map, straight into a viewer. Needs `rerun` on PATH.
rrd-view MAP *FLAGS:
    cargo run --release -p ll2-rerun --example osm2rrd -- {{MAP}} --spawn {{FLAGS}}

fmt:
    cargo fmt --all

lint:
    cargo clippy --workspace --all-targets -- -D warnings

clean:
    cargo clean
    rm -rf .venv .venv-ref target/wheels
