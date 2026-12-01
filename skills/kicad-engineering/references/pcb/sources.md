# PCB engineering reference registry

Reviewed 2026-12-01. These are guidance sources and starting points, not blanket acceptance criteria. Use exact component/interface revision, relevant product standards and agreed fabrication data. Record section, revision, value and applicability when deriving a constraint. Links point to publisher material; do not copy proprietary figures/layouts or redistribute restricted models. PDF links are reference pointers, not a claim that every page was inspected.

| ID | Publisher / document | Use and applicability |
| --- | --- | --- |
| F1 | Analog Devices, [What Are the Basic Guidelines for Layout Design of Mixed-Signal PCBs?](https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html) | Current return, partitioning, grounding; device requirements override generic examples. |
| F2 | KiCad, [PCB Editor 10.0 manual](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html) | Physical stackup, native constraints, impedance/delay calculators, tuning and fabrication features; check installed version. |
| S1 | Texas Instruments, [High-Speed Interface Layout Guidelines, SPRAAR7J, rev. J](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf) | Reference planes, transitions, impedance and differential routing; interface-specific limits not universal. |
| S2 | Espressif, [ESP32-H2 PCB Layout Design](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32h2/pcb-layout-design.html) and [schematic checklist](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32h2/schematic-checklist.html) | Device-specific RF feed, matching, ground, crystal and antenna guidance. |
| S3 | Silicon Labs, [EFR32 Series 2 application notes](https://docs.silabs.com/wireless-hardware/2.0.0/wh-hd-an-efr32-series-2-ics/) (AN928.2, AN923.2, AN930.2) | Device/band-specific RF layout and matching. Select applicable radio, band and package. |
| S4 | Texas Instruments, [RS-485 Design Guide, SLLA272](https://www.ti.com/lit/an/slla272/slla272.pdf) | Transmission-line topology, termination and stubs; actual edge rate and cable matter. |
| S5 | Texas Instruments, [TIDA-01238 Selectable CAN Termination](https://www.ti.com/tool/TIDA-01238) | Bus end vs intermediate termination; application example. |
| S6 | Analog Devices, [A Practical Guide to High-Speed Printed-Circuit-Board Layout](https://www.analog.com/en/resources/analog-dialogue/articles/high-speed-printed-circuit-board-layout.html) | High-speed layout, bypass, parasitic capacitance and feedback. |
| P1 | Analog Devices, [MT-101 Decoupling Techniques](https://www.analog.com/media/en/training-seminars/tutorials/MT-101.pdf) | ESR/ESL and frequency-dependent bypass. |
| P2 | Texas Instruments, [SSZT090 PCB layout for DC/DC EMI](https://www.ti.com/document-viewer/lit/html/SSZT090/GUID-D62264EC-5FF1-497C-9311-E3E043EE6B4F) | Buck input loop and switch-node area. |
| P3 | Analog Devices, [AN-136 PCB Layout Considerations for Non-Isolated Switching Power Supplies](https://www.analog.com/en/resources/app-notes/an-136.html) | Power-stage placement, grounding and via arrangement. |
| P4 | Analog Devices, [RAQ 207: Minimizing Hot Loop PCB ESRs and ESLs](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html) | Layout-dependent parasitics, capacitor and via placement. |
| P5 | Analog Devices, [AN-1142 Techniques for High Speed ADC PCB Layout](https://www.analog.com/en/resources/app-notes/an-1142.html) | PDN resonance, planes and converter layout. |
| A1 | Analog Devices, [Layout for Precision Op Amps](https://www.analog.com/en/resources/technical-articles/layout-for-precision-op-amps.html) | Leakage guard, precision errors, thermal effects. |
| A2 | Analog Devices, [AN-1026 High Speed Differential ADC Driver Design Considerations](https://www.analog.com/en/resources/app-notes/an-1026.html) | Feedback parasitics and differential driver stability. |
| A3 | Analog Devices, [CN0350 charge amplifier](https://www.analog.com/en/resources/reference-designs/circuits-from-the-lab/CN0350.html) | High-impedance circuit guarding; reference circuit, not universal guard topology. |
| A4 | Texas Instruments, [SSZT805 current-sense layout](https://www.ti.com/document-viewer/lit/html/SSZT805/GUID-5F278960-BA94-4362-9099-87ABC753A4D6) | Kelvin sensing and shared resistance errors. |
| A5 | Analog Devices, [AN-82 Understanding and Applying Voltage References](https://www.analog.com/en/resources/app-notes/an-82f.html) | Reference leakage and thermal effects. |
| E1 | Texas Instruments, [ESD Protection Layout Guide, SLVA680A](https://www.ti.com/lit/an/slva680a/slva680a.pdf) | Entry protection, transient current path and parasitic inductance. |
| E2 | Texas Instruments, [TIDA-00731 RS-485 protection](https://www.ti.com/tool/TIDA-00731) | IEC ESD/EFT/surge design example, not proof for other systems. |
| E3 | Analog Devices, [Proper Layout and Component Selection Controls EMI](https://www.analog.com/en/resources/technical-articles/proper-layout-and-component-selection-controls-emi.html) | Return path, filter parasitics, layout and EMI. |
| M1 | Texas Instruments, [PowerPAD Layout Guidelines, SLOA120](https://www.ti.com/lit/an/sloa120/sloa120.pdf) | Exposed-pad and via/assembly guidance for specified packages; follow actual assembly process. |
| M2 | Texas Instruments, [PCB thermal calculator](https://www.ti.com/en-us/design-development/design-simulation-tools/pcb-thermal-calculator) | Thermal estimates with model assumptions. |
| M3 | Texas Instruments, [Isolation creepage and clearance calculator](https://dev.ti.com/gallery/view/Isolation/creapage_and_clearance_calculator/ver/1.0.0/) | Inputs include altitude and pollution degree; applicable safety standard and qualified review required. |
| T1 | [ngspice documentation](https://ngspice.sourceforge.io/docs.html) | Circuit simulation, line models, AC/transient; models and geometry-derived parasitics needed. |
| T2 | [openEMS documentation](https://docs.openems.de/en/latest/intro.html) | Full-wave EM field simulation; geometry, materials, mesh, ports and boundaries must be validated. |

For USB/PCIe/Ethernet/DDR/LVDS or other interfaces, obtain the applicable specification and exact transceiver/controller layout guide. For isolation, creepage and thermal/current design, consult applicable standards and manufacturer/fabricator documentation; no numeric rule is inferred from this registry.
