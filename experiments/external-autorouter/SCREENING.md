# First actual external-router screening

User supplied Fastroute 0.1.16 Linux x64 and Freerouting 2.6.0 x86_64 AppImage.
Both ran locally on the identical prepared D1 DSN (SHA-256
d72310a4dc810ff2617ce912a39192f2da1b2beff199cc1e9e12355f9f86c7cd).
Native KiCad 10.0.8 imported SES, refilled planes and checked the original
rules. Input has 124 components, six copper layers, 462 native open items,
0.102 mm nominal traces and clearance, 0.4064/0.2032 mm through vias.
Both restricted routing to F.Cu, In3.Cu, B.Cu.

## Reproduce

Use the prepare command from README and the existing benchmark harness.
Fastroute command:
`fastroute -de {dsn} -do {ses} --router.layers.routable=true,false,false,true,false,true --router.min_trace_width_um=102 --router.autorouter.max_threads=2 --router.optimizer.max_threads=2 --max-time=110 --multi-start=1`

Freerouting AppImage extracted with --appimage-extract, run via:
`xvfb-run -a /path/to/squashfs-root/AppRun -de {dsn} -do {ses} --gui.enabled=false --api_server.enabled=false --router.layers.routable=true,false,false,true,false,true --router.autorouter.max_threads=2 --router.optimizer.max_threads=2 --router.job_timeout=00:01:50 --router.min_trace_width_um=102`

The last Freerouting flag was rejected as unknown and must not be considered
effective. Freerouting also attempted analytics delivery, which failed DNS;
disable analytics or isolate network for subsequent runs. Native execution
harness timeout 150 seconds. Fastroute saved its best session at the time limit;
Freerouting finished with TIMED_OUT and exported a partial SES. Runs overlapped
on a four-vCPU/4 GiB cgroup. This is a short concurrent screening, not a
controlled speed ranking. Default algorithms and fanout differ; Freerouting
used single-threaded autorouter and two optimizer threads. No repeat or
long-budget run; optimizer stage was not reached.

Input archive SHA-256:
- fastroute-0.1.16-linux-x64.tar.gz:
  7caceb25dcd0f0acdd59f314ac9739c8acb7fabbbdbe62519d0e61e03d35b59a
- freerouting-2.6.0-x86_64.AppImage:
  8f055118db48f7332b13126fbc30ac868aeee464804a6b51ad2e7281064ea7c0

## Native measurements

| Metric | D1 reference | Fastroute | Freerouting |
| --- | ---: | ---: | ---: |
| Native open items | 0 | 151 | 61 |
| Native other DRC findings | 0 | 0 | 176 |
| Native parity issues | 0 | 0 | 0 |
| Segments | 5328 | 880 | 1590 |
| Through vias | 740 | 23 | 452 |
| Track length mm | 4735.939 | 1889.067 | 3143.131 |
| Backend wall time s | not comparable | 110.135 | 113.967 |

Freerouting reported zero internal violations but native found 136 dangling
track warnings, 39 dangling via warnings, one 0.0764 mm track on LCD_B4
below the 0.102 mm minimum. No native copper-clearance violations.
Fastroute reported zero internal violations; native confirmed zero ordinary
violations, but all 23 imported via drills are 0.203 mm rather than 0.2032 mm.
One footprint's X origin changed from 131.199999 to 131.2 mm, a 1 nm
serialization quantization. Exact invariant checking correctly reported both.
Do not weaken constraints silently; preserve original pose data and audit
any dimension normalization. Freerouting preserved all nonrouting native
objects. Both preserved the original project/schematic/rule files and used
only permitted signal layers. Five inherited ignored checks remain.
Fastroute used only seven segments on In3.Cu and connected many power pads
with top traces. Freerouting used 452 segments on In3.Cu; visually its BGA
fanout is much more regular than D1 but contains dangling launches. It
automatically proposed 265 BGA escapes and committed 250; NC fanout and
redundant stubs deserve investigation. Lower partial-board length and via
counts cannot establish quality superiority.

## Decision

Both backends fail the connectivity gate in this short screen. Freerouting
is promising for regular BGA escape and coordinated multilayer routing;
Fastroute's via selection and limited inner-layer use deserve configuration
investigation. No replacement decision or claim of superior complete layout.
Next bounded local experiment: separate sequential runs with the README
1800-second limit, enforce real native neck width, preserve original geometry,
compare finished copper with visual and native checks. Investigate disabling
unnecessary singleton fanout and use of critical-route input separately.
Do not tune the manufacturing rules to make a router pass.
The actual SES, native boards, DRC JSON, exact command logs and copper
comparison images were delivered in external-autorouter-screening-results.zip;
no vendor binaries or board archives are committed to this branch.
