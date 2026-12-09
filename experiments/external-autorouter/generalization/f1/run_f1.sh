#!/bin/bash
# W=new run directory, BASELINE=existing native radio.kicad_pcb, N=KiCad AppDir,
# R=Freerouting AppRun, CORE=core snapshot, S=this script directory (optional).
set -euo pipefail
: "${W:?}" "${BASELINE:?}" "${N:?}" "${R:?}" "${CORE:?}"
S=${S:-$(cd "$(dirname "$0")" && pwd)}
export PYTHONPATH="$S:$CORE/src" KICAD_CONFIG_HOME="$W/config"
mkdir -p "$W" "$KICAD_CONFIG_HOME"; cd "$W"
# Copy baseline locally for native check without modifying supplied input.
cp -a "$(dirname "$BASELINE")" baseline
B="$W/baseline/$(basename "$BASELINE")"
NATIVE=("$N/AppRun" kicad-cli pcb drc --format json --severity-all --refill-zones --save-board --schematic-parity)
"${NATIVE[@]}" -o baseline-drc.json "$B"
python "$S/benchmark.py" --native-python "$N/sharun python3.11" prepare "$B" prepared --width .15
python "$S/strip_nc_dsn.py" prepared/input.dsn prepared/nc.dsn nc-ledger.json
python "$S/plan_gpio.py" "$B" seed plan.json
"${NATIVE[@]}" -o seed-drc.json seed/radio.kicad_pcb
"$N/sharun" python3.11 "$S/benchmark.py" _native export seed/radio.kicad_pcb seed.dsn
python "$S/normalize_fixed_dsn.py" seed.dsn seed-normalized.dsn quantization.json
python - <<'PY'
from pathlib import Path
import json
from protected_exchange import prepare
from benchmark import sha,write
p=Path('prepared');r=prepare(p/'nc.dsn',Path('seed-normalized.dsn'),Path('seed/radio.kicad_pcb'),p/'input.dsn',via_padstacks={'Via[0-3]_500:200_um':(.5,.2,['F.Cu','B.Cu'])});write(Path('fixed-ledger.json'),r);d=json.loads((p/'prepare.json').read_text());d['dsn_sha256']=sha(p/'input.dsn');write(p/'prepare.json',d)
PY
for arm in outer inner; do
  layers=F.Cu,B.Cu; flags=true,false,false,true
  if [ "$arm" = inner ]; then layers=F.Cu,In2.Cu,B.Cu; flags=true,false,true,true; fi
  rc=0
  python "$S/benchmark.py" --native-python "$N/sharun python3.11" --kicad-cli "$N/AppRun kicad-cli" --timeout 100 run prepared "$arm-route" --signal-layers "$layers" --router-command "xvfb-run -a $R -de {dsn} -do {ses} --gui.enabled=false --api_server.enabled=false --usage_and_diagnostic_data.disable_analytics=true --router.layers.routable=$flags --router.autorouter.max_threads=2 --router.optimizer.max_threads=2 --router.optimizer.enabled=false --router.automatic_neckdown=false --router.neck_width_um=150 --router.autorouter.save_intermediate_stages=true --router.job_timeout=00:01:20" > "$arm-route.log" 2>&1 || rc=$?
  [ "$rc" = 0 ] || [ "$rc" = 2 ]
  python "$S/scope_gpio.py" seed/radio.kicad_pcb "$arm-route/native/radio.kicad_pcb" plan.json "$arm-candidate" "$arm-scope.json"
  "${NATIVE[@]}" -o "$arm-drc.json" "$arm-candidate/radio.kicad_pcb"
  python "$S/verify_gpio.py" "$B" seed/radio.kicad_pcb "$arm-candidate/radio.kicad_pcb" plan.json baseline-drc.json "$arm-drc.json" "$arm-verification.json" --allowed "$layers"
done
