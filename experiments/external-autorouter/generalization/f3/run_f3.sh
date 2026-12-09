#!/bin/bash
# W existing fresh run directory containing seed; B F2 accepted parent; N native AppDir; R router AppRun; F1 shared helpers; CORE core source
set -euo pipefail
: "${W:?}" "${B:?}" "${N:?}" "${R:?}" "${F1:?}" "${CORE:?}"
S=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export PYTHONPATH=$F1:$CORE/src KICAD_CONFIG_HOME=$W/config; cd "$W"; mkdir -p evidence config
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
rc=0; python "$F1/benchmark.py" --native-python "$N/sharun python3.11" --kicad-cli "$N/AppRun kicad-cli" --timeout 65 run prepared route --signal-layers F.Cu,In2.Cu,B.Cu --router-command "xvfb-run -a $R -de {dsn} -do {ses} --gui.enabled=false --api_server.enabled=false --usage_and_diagnostic_data.disable_analytics=true --router.layers.routable=false,false,true,false --router.autorouter.max_threads=2 --router.optimizer.max_threads=2 --router.optimizer.enabled=false --router.automatic_neckdown=false --router.neck_width_um=150 --router.autorouter.save_intermediate_stages=true --router.job_timeout=00:00:45" > evidence/route.log 2>&1 || rc=$?; echo "$rc" > evidence/router.exit
python "$F1/scope_gpio.py" seed/radio.kicad_pcb route/native/radio.kicad_pcb evidence/plan.json candidate evidence/scope.json
"$N/AppRun" kicad-cli pcb drc --format json --severity-all --refill-zones --save-board --schematic-parity -o evidence/candidate-drc.json candidate/radio.kicad_pcb
# F2 is the directory containing the shared verify_group.py (updated at F3).
: "${F2:?}" "${BASE_DRC:?}"
PYTHONPATH="$F2:$PYTHONPATH" python "$S/verify_f3.py" "$B" seed/radio.kicad_pcb candidate/radio.kicad_pcb evidence/plan.json "$BASE_DRC" evidence/candidate-drc.json evidence/verification.json
