#!/bin/bash
# W fresh directory, B original radio.kicad_pcb, N KiCad AppDir, R Freerouting AppRun,
# CORE installed core source, REF reference source, CATALOG local catalog, F1 shared helper directory.
set -euo pipefail
: "${W:?}" "${B:?}" "${N:?}" "${R:?}" "${CORE:?}" "${REF:?}" "${CATALOG:?}" "${F1:?}"
S=$(cd "$(dirname "$0")" && pwd); export PYTHONPATH="$S:$F1:$CORE/src:$REF/src" KICAD_CONFIG_HOME="$W/config"
mkdir -p "$W/evidence" "$KICAD_CONFIG_HOME"; cd "$W"
native() { "$N/AppRun" kicad-cli pcb drc --format json --severity-all --refill-zones --save-board --schematic-parity -o "$1" "$2"; }
# Baseline DRC performed on copy, supplied input never changed.
cp -a "$(dirname "$B")" baseline; native evidence/baseline-drc.json baseline/radio.kicad_pcb
python "$S/review.py" "$CATALOG" "$B" evidence
python "$S/plan_group.py" "$B" seed evidence/plan.json
native evidence/seed-drc.json seed/radio.kicad_pcb
python "$F1/benchmark.py" --native-python "$N/sharun python3.11" prepare "$B" prepared --width .15 > evidence/prepare.log
python "$F1/strip_nc_dsn.py" prepared/input.dsn prepared/nc.dsn evidence/nc-ledger.json
"$N/sharun" python3.11 "$F1/benchmark.py" _native export seed/radio.kicad_pcb seed.dsn
python "$F1/normalize_fixed_dsn.py" seed.dsn seed-normalized.dsn evidence/quantization.json
python - <<'PY'
from pathlib import Path
import json
from protected_exchange import prepare
from benchmark import sha,write
p=Path('prepared');r=prepare(p/'nc.dsn',Path('seed-normalized.dsn'),Path('seed/radio.kicad_pcb'),p/'input.dsn',via_padstacks={'Via[0-3]_500:200_um':(.5,.2,['F.Cu','B.Cu'])});write(Path('evidence/fixed-ledger.json'),r);d=json.loads((p/'prepare.json').read_text());d['dsn_sha256']=sha(p/'input.dsn');write(p/'prepare.json',d)
PY
rc=0
python "$F1/benchmark.py" --native-python "$N/sharun python3.11" --kicad-cli "$N/AppRun kicad-cli" --timeout 65 run prepared route --signal-layers F.Cu,In2.Cu,B.Cu --router-command "xvfb-run -a $R -de {dsn} -do {ses} --gui.enabled=false --api_server.enabled=false --usage_and_diagnostic_data.disable_analytics=true --router.layers.routable=false,false,false,true --router.autorouter.max_threads=2 --router.optimizer.max_threads=2 --router.optimizer.enabled=false --router.automatic_neckdown=false --router.neck_width_um=150 --router.autorouter.save_intermediate_stages=true --router.job_timeout=00:00:45" > evidence/route.log 2>&1 || rc=$?
# Raw SES intentionally excludes INPUT_FIXED copper; native acceptance is after merge.
printf '%s\n' "$rc" > evidence/router.exit
[ "$rc" = 0 ] || [ "$rc" = 2 ]
python "$F1/scope_gpio.py" seed/radio.kicad_pcb route/native/radio.kicad_pcb evidence/plan.json candidate evidence/scope.json
native evidence/candidate-drc.json candidate/radio.kicad_pcb
python "$S/verify_group.py" "$B" seed/radio.kicad_pcb candidate/radio.kicad_pcb evidence/plan.json evidence/baseline-drc.json evidence/candidate-drc.json evidence/verification.json
