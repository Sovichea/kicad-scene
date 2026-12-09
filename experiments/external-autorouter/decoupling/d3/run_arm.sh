#!/bin/bash
set -euo pipefail
W=${W:-/mnt/data/experiment-d3}; S="$W/scripts"; A="$W/$1"; P=/mnt/data/stm32h750-experiment-d/evidence/placement; B=/mnt/data/stm32h750-experiment-d/D-decoupling-clean/stm32h750-dev.kicad_pcb
N=/mnt/data/reference-work/native/AppDir; R=/mnt/data/reference-work/d-router/squashfs-root/AppRun
export PYTHONPATH=/mnt/data/reference-work/kicad-scene-main/src:/mnt/data/reference-work/ref-src/src
export KICAD_CONFIG_HOME="$A/config"
cd "$A"
python "$S/create_seed.py" "$B" plan.json seed moves.json
"$N/sharun" python3.11 "$S/native_pose.py" write seed/stm32h750-dev.kicad_pcb moves.json seed/stm32h750-dev.kicad_pcb
"$N/AppRun" kicad-cli pcb drc --format json --severity-all --refill-zones --save-board --schematic-parity -o seed-drc.json seed/stm32h750-dev.kicad_pcb > seed-drc.log 2>&1
python - <<'PY'
import json
x=json.load(open('seed-drc.json')); print('seed', {k:len(x[k]) for k in ('violations','unconnected_items','schematic_parity')});assert not x['violations'] and not x['schematic_parity'] and len(x['unconnected_items'])==6
PY
python "$S/extract_review_geometry.py" seed/stm32h750-dev.kicad_pcb seed-geometry.json
"$N/sharun" python3.11 "$S/native_pose.py" read seed/stm32h750-dev.kicad_pcb seed-poses.json
python "$S/audit_placement.py" "$P/D-final-poses.json" seed-poses.json "$P/D-final-geometry.json" seed-geometry.json moves.json "$B" seed/stm32h750-dev.kicad_pcb seed-audit.json
python "$S/benchmark.py" --native-python "$N/sharun python3.11" prepare seed/stm32h750-dev.kicad_pcb prepared --width .102 > prepare.log 2>&1
python "$S/strip_nc_dsn.py" prepared/input.dsn prepared/nc.dsn nc-ledger.json > nc.log 2>&1
cp -a prepared/exchange exchange-seed
cp seed/stm32h750-dev.kicad_pcb exchange-seed/stm32h750-dev.kicad_pcb
PYTHONPATH="$S:$PYTHONPATH" python - <<'PY'
from benchmark import exchange_board
from pathlib import Path
p=Path('exchange-seed/stm32h750-dev.kicad_pcb');p.write_text(exchange_board(p.read_text())[0])
PY
"$N/sharun" python3.11 "$S/benchmark.py" _native export exchange-seed/stm32h750-dev.kicad_pcb seed.dsn > export.log 2>&1
python "$S/normalize_fixed_dsn.py" seed.dsn seed-normalized.dsn quantization.json
python "$S/protected_exchange.py" prepare prepared/nc.dsn seed-normalized.dsn seed/stm32h750-dev.kicad_pcb prepared/input.dsn fixed-ledger.json > protect.log 2>&1
PYTHONPATH="$S:$PYTHONPATH" python - <<'PY'
from benchmark import sha,write
from pathlib import Path
import json
p=Path('prepared/prepare.json');d=json.loads(p.read_text());d['dsn_sha256']=sha(Path('prepared/input.dsn'));write(p,d)
PY
set +e
python "$S/benchmark.py" --native-python "$N/sharun python3.11" --kicad-cli "$N/AppRun kicad-cli" --timeout 180 run prepared route --signal-layers F.Cu,In3.Cu,B.Cu --router-command "xvfb-run -a $R -de {dsn} -do {ses} --gui.enabled=false --api_server.enabled=false --usage_and_diagnostic_data.disable_analytics=true --router.layers.routable=true,false,false,true,false,true --router.autorouter.max_threads=2 --router.optimizer.max_threads=2 --router.optimizer.enabled=false --router.automatic_neckdown=false --router.neck_width_um=102 --router.autorouter.save_intermediate_stages=true --router.job_timeout=00:02:30" > route.log 2>&1
rc=$?
set -e
[ "$rc" = 0 ] || [ "$rc" = 2 ]
python "$S/scope_back_session.py" route/native/stm32h750-dev.kicad_pcb plan.json scoped.kicad_pcb scope-ledger.json
cp -a route/native final
python "$S/protected_exchange.py" merge seed/stm32h750-dev.kicad_pcb scoped.kicad_pcb final/stm32h750-dev.kicad_pcb merge-ledger.json > merge.log 2>&1
"$N/AppRun" kicad-cli pcb drc --format json --severity-all --refill-zones --save-board --schematic-parity -o final-drc.json final/stm32h750-dev.kicad_pcb > final-drc.log 2>&1
python "$S/extract_review_geometry.py" final/stm32h750-dev.kicad_pcb final-geometry.json
"$N/sharun" python3.11 "$S/native_pose.py" read final/stm32h750-dev.kicad_pcb final-poses.json
python "$S/audit_placement.py" "$P/D-final-poses.json" final-poses.json "$P/D-final-geometry.json" final-geometry.json moves.json "$B" final/stm32h750-dev.kicad_pcb final-audit.json
python "$S/verify_d3.py" "$B" final/stm32h750-dev.kicad_pcb seed/stm32h750-dev.kicad_pcb plan.json "$P/original-protected.json" final-drc.json verification.json
sha256sum final/stm32h750-dev.kicad_pcb > before-recheck.sha
"$N/AppRun" kicad-cli pcb drc --format json --severity-all --refill-zones --save-board --schematic-parity -o recheck-drc.json final/stm32h750-dev.kicad_pcb > recheck.log 2>&1
sha256sum -c before-recheck.sha
python - <<'PY'
import json
x=json.load(open('recheck-drc.json'));assert all(not x[k] for k in ('violations','unconnected_items','schematic_parity'))
PY
echo DONE
