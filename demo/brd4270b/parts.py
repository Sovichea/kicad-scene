"""Part and net definitions for the BRD4270B-inspired demo.

The reference is Silicon Labs BRD4270B-A03 (EFR32FG25, 915 MHz).  This demo
keeps the radio core and a standalone USB supply.  It intentionally omits the
WSTK headers, board-ID EEPROM and test points.  All passives are 0402.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Pin:
    number: str
    name: str
    x: float
    y: float
    angle: float
    length: float
    etype: str = "passive"
    hide: bool = False


@dataclass(frozen=True)
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass(frozen=True)
class SymbolDef:
    name: str
    prefix: str
    pins: tuple[Pin, ...]
    rects: tuple[Rect, ...] = ()
    power: bool = False
    pin_names_hidden: bool = False
    pin_numbers_hidden: bool = False


def _mcu_pins(nets: dict[str, str | None]) -> tuple[Pin, ...]:
    names = [
        "PC00", "PC01", "PC02", "PC03", "PC04", "PC05", "PC06", "IOVDD0",
        "PC07", "PC08", "PC09", "HFCLKOUT", "HFXTAL_I", "HFXTAL_O",
        "RESETn", "RFVDD", "RFVSS", "SUBG_I", "PAVSS", "SUBG_OP", "SUBG_ON", "PAVDD",
        "PB05", "PB04", "PB03", "PB02", "PB01", "PB00",
        "PA00", "PA01", "PA02", "PA03", "PA04", "PA05", "PA06", "PA07",
        "PA08", "PA09", "PA10", "PA11", "IOVDD1", "DECOUPLE",
        "VREGSW", "VREGVDD", "VREGVSS", "DVDD", "AVDD", "PD07", "PD06", "IOVDD2",
        "PD05", "PD04", "PD03", "PD02", "PD01", "PD00",
    ]
    pins: list[Pin] = []
    for index, name in enumerate(names):
        number = str(index + 1)
        if index < 28:
            # 28 pins down the left side, 28 up the right side keeps every
            # label horizontal and on a distinct 2.54 mm row.
            pins.append(Pin(number, name, -22.86, 34.29 - index * 2.54, 0, 5.08, _mcu_type(name)))
        else:
            pins.append(Pin(number, name, 22.86, -34.29 + (index - 28) * 2.54, 180, 5.08, _mcu_type(name)))
    pins.append(Pin("57", "EP", 0.0, -43.18, 90, 5.08, "power_in"))
    return tuple(pins)


def _mcu_type(name: str) -> str:
    if name in ("IOVDD0", "IOVDD1", "IOVDD2", "RFVSS", "PAVSS", "VREGVSS", "EP"):
        return "power_in"
    if name in ("HFXTAL_I", "HFXTAL_O", "SUBG_I", "SUBG_OP", "SUBG_ON", "RFVDD", "PAVDD", "AVDD", "VREGVDD", "VREGSW", "DVDD", "DECOUPLE"):
        return "passive"
    if name in ("RESETn",):
        return "input"
    return "bidirectional"


MCU_NETS: dict[str, str | None] = {
    "1": "FLASH_MOSI", "2": "FLASH_MISO", "3": "FLASH_SCLK", "4": "FLASH_CS",
    "5": None, "6": None, "7": None,
    "8": "VMCU", "9": None, "10": None, "11": None, "12": None,
    "13": "XTAL_HF_I", "14": "XTAL_HF_O", "15": "RESET",
    "16": "RFVDD", "17": "GND", "18": None, "19": "GND", "20": "SUBG_OP", "21": "SUBG_ON", "22": "PAVDD",
    "23": None, "24": None, "25": None, "26": None, "27": None, "28": None,
    "29": None, "30": "SWCLK", "31": "SWDIO", "32": "SWO",
    "33": None, "34": None, "35": None, "36": None, "37": None, "38": None, "39": None, "40": None,
    "41": "VMCU", "42": "DECOUPLE", "43": "VREGSW", "44": "VREGVDD", "45": "GND", "46": "DVDD",
    "47": "AVDD", "48": None, "49": None, "50": "VMCU", "51": None, "52": None, "53": None, "54": None,
    "55": "XTAL_LF_I", "56": "XTAL_LF_O", "57": "GND",
}


def _horizontal_pin(number: str, name: str, x: float, length: float = 2.54, etype: str = "passive") -> Pin:
    # Pin angle points from the connection point toward the body.
    angle = 180 if x > 0 else 0
    return Pin(number, name, x, 0.0, angle, length, etype)


SYMBOLS: dict[str, SymbolDef] = {
    "EFR32FG25": SymbolDef(
        "EFR32FG25",
        "U",
        _mcu_pins(MCU_NETS),
        (Rect(-17.78, -38.1, 17.78, 38.1),),
        pin_names_hidden=False,
    ),
    "R": SymbolDef("R", "R", (_horizontal_pin("1", "", -5.08), _horizontal_pin("2", "", 5.08)), (Rect(-2.54, -1.27, 2.54, 1.27),), pin_numbers_hidden=True),
    "C": SymbolDef("C", "C", (_horizontal_pin("1", "", -3.81), _horizontal_pin("2", "", 3.81)), (Rect(-0.762, -2.54, -0.254, 2.54), Rect(0.254, -2.54, 0.762, 2.54)), pin_numbers_hidden=True),
    "L": SymbolDef("L", "L", (_horizontal_pin("1", "", -5.08), _horizontal_pin("2", "", 5.08)), (Rect(-2.54, -1.27, 2.54, 1.27),), pin_numbers_hidden=True),
    "Crystal4": SymbolDef(
        "Crystal4",
        "Y",
        (
            _horizontal_pin("1", "", -3.81),
            Pin("2", "", 0.0, -3.81, 90, 1.27),
            _horizontal_pin("3", "", 3.81),
            Pin("4", "", 0.0, 3.81, 270, 1.27),
        ),
        (Rect(-1.27, -2.54, 1.27, 2.54), Rect(-1.905, -2.54, -1.397, 2.54), Rect(1.397, -2.54, 1.905, 2.54)),
        pin_numbers_hidden=True,
    ),
    "Crystal2": SymbolDef(
        "Crystal2",
        "Y",
        (_horizontal_pin("1", "", -3.81), _horizontal_pin("2", "", 3.81)),
        (Rect(-1.27, -2.54, 1.27, 2.54), Rect(-1.905, -2.54, -1.397, 2.54), Rect(1.397, -2.54, 1.905, 2.54)),
        pin_numbers_hidden=True,
    ),
    "MX25R8035F": SymbolDef(
        "MX25R8035F",
        "U",
        (
            Pin("1", "CS", -12.7, 3.81, 0, 2.54, "input"),
            Pin("2", "SO", -12.7, 1.27, 0, 2.54, "output"),
            Pin("3", "WP", -12.7, -1.27, 0, 2.54, "input"),
            Pin("4", "GND", -12.7, -3.81, 0, 2.54, "power_in"),
            Pin("5", "SI", 12.7, 3.81, 180, 2.54, "input"),
            Pin("6", "SCLK", 12.7, 1.27, 180, 2.54, "input"),
            Pin("7", "RESET", 12.7, -1.27, 180, 2.54, "input"),
            Pin("8", "VCC", 12.7, -3.81, 180, 2.54, "power_in"),
        ),
        (Rect(-10.16, -6.35, 10.16, 6.35),),
    ),
    "TPS79933": SymbolDef(
        "TPS79933",
        "U",
        (
            Pin("1", "IN", -7.62, 2.54, 0, 2.54, "power_in"),
            Pin("2", "GND", 0.0, -6.35, 90, 2.54, "power_in"),
            Pin("3", "EN", -7.62, 0.0, 0, 2.54, "passive"),
            Pin("4", "NR", -7.62, -2.54, 0, 2.54, "passive"),
            Pin("5", "OUT", 7.62, 0.0, 180, 2.54, "power_out"),
        ),
        (Rect(-5.08, -3.81, 5.08, 3.81),),
    ),
    "BALUN_0900BL15C050": SymbolDef(
        "BALUN_0900BL15C050",
        "U",
        (
            Pin("1", "UBAL", -10.16, 2.54, 0, 2.54, "passive"),
            Pin("2", "BIAS", 0.0, -7.62, 90, 2.54, "passive"),
            Pin("3", "BAL_A", 10.16, 2.54, 180, 2.54, "passive"),
            Pin("4", "BAL_B", 10.16, -2.54, 180, 2.54, "passive"),
            Pin("5", "GND", -10.16, -2.54, 0, 2.54, "power_in"),
            Pin("6", "NC", 0.0, 7.62, 270, 2.54, "no_connect"),
        ),
        (Rect(-7.62, -5.08, 7.62, 5.08),),
    ),
    "USB_MICRO_B": SymbolDef(
        "USB_MICRO_B",
        "J",
        (
            Pin("1", "VBUS", -10.16, 2.54, 0, 2.54, "power_out"),
            Pin("2", "D-", -10.16, 0.0, 0, 2.54, "bidirectional"),
            Pin("3", "D+", -10.16, -2.54, 0, 2.54, "bidirectional"),
            Pin("4", "ID", 10.16, 2.54, 180, 2.54, "passive"),
            Pin("5", "GND", 10.16, 0.0, 180, 2.54, "power_in"),
            Pin("6", "SHIELD", 10.16, -2.54, 180, 2.54, "power_in"),
        ),
        (Rect(-7.62, -5.08, 7.62, 5.08),),
    ),
    "SMA": SymbolDef(
        "SMA",
        "J",
        (
            Pin("1", "RF", -7.62, 0.0, 0, 2.54, "passive"),
            Pin("2", "GND", 0.0, -7.62, 90, 2.54, "power_in"),
            Pin("3", "GND", 2.54, -7.62, 90, 2.54, "power_in"),
            Pin("4", "GND", -2.54, -7.62, 90, 2.54, "power_in"),
            Pin("5", "GND", 5.08, -7.62, 90, 2.54, "power_in"),
        ),
        (Rect(-5.08, -5.08, 5.08, 5.08),),
    ),
    "SWD_2x05": SymbolDef(
        "SWD_2x05",
        "J",
        (
            Pin("1", "VMCU", -7.62, 5.08, 0, 2.54, "power_in"),
            Pin("3", "GND", -7.62, 2.54, 0, 2.54, "power_in"),
            Pin("5", "GND", -7.62, 0.0, 0, 2.54, "power_in"),
            Pin("7", "KEY", -7.62, -2.54, 0, 2.54, "no_connect"),
            Pin("9", "GND", -7.62, -5.08, 0, 2.54, "power_in"),
            Pin("2", "SWDIO", 7.62, 5.08, 180, 2.54, "bidirectional"),
            Pin("4", "SWCLK", 7.62, 2.54, 180, 2.54, "output"),
            Pin("6", "SWO", 7.62, 0.0, 180, 2.54, "input"),
            Pin("8", "NC", 7.62, -2.54, 180, 2.54, "no_connect"),
            Pin("10", "RESET", 7.62, -5.08, 180, 2.54, "output"),
        ),
        (Rect(-5.08, -7.62, 5.08, 7.62),),
    ),
    "SMF5_0A": SymbolDef(
        "SMF5_0A",
        "D",
        (_horizontal_pin("1", "K", -3.81), _horizontal_pin("2", "A", 3.81)),
        (Rect(-1.27, -2.54, 1.27, 2.54),),
        pin_numbers_hidden=True,
    ),
    "GND": SymbolDef(
        "GND",
        "#PWR",
        (Pin("1", "GND", 0.0, 0.0, 270, 0.0, "power_in"),),
        (Rect(-1.27, -1.27, 1.27, -0.508),),
        power=True,
        pin_names_hidden=True,
        pin_numbers_hidden=True,
    ),
    "VMCU": SymbolDef(
        "VMCU",
        "#PWR",
        (Pin("1", "VMCU", 0.0, 0.0, 90, 0.0, "power_in"),),
        (Rect(-1.27, 0.508, 1.27, 1.27),),
        power=True,
        pin_names_hidden=True,
        pin_numbers_hidden=True,
    ),
    "+5V": SymbolDef(
        "+5V",
        "#PWR",
        (Pin("1", "+5V", 0.0, 0.0, 90, 0.0, "power_in"),),
        (Rect(-1.27, 0.508, 1.27, 1.27),),
        power=True,
        pin_names_hidden=True,
        pin_numbers_hidden=True,
    ),
    "PWR_FLAG": SymbolDef(
        "PWR_FLAG",
        "#FLG",
        (Pin("1", "pwr", 0.0, 0.0, 90, 0.0, "power_out"),),
        (Rect(-0.762, 0.762, 0.762, 2.032),),
        power=True,
        pin_names_hidden=True,
        pin_numbers_hidden=True,
    ),
}


@dataclass
class Part:
    ref: str
    symbol: str
    value: str
    footprint: str
    at: tuple[float, float]
    nets: dict[str, str | None]
    rotation: float = 0.0
    fields: dict[str, str] = field(default_factory=dict)


QFN56 = "Package_DFN_QFN:QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm"
R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
L0402 = "Inductor_SMD:L_0402_1005Metric"


PARTS: list[Part] = [
    Part("U1", "EFR32FG25", "EFR32FG25B222F1920IM56", QFN56, (299.72, 154.94), MCU_NETS),
    Part("U2", "MX25R8035F", "MX25R8035F", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", (80.01, 245.11), {
        "1": "FLASH_CS", "2": "FLASH_MISO", "3": "FLASH_WP", "4": "GND",
        "5": "FLASH_MOSI", "6": "FLASH_SCLK", "7": "FLASH_RESET", "8": "VMCU",
    }),
    Part("U3", "TPS79933", "TPS79933", "Package_TO_SOT_SMD:SOT-23-5", (149.86, 100.33), {
        "1": "+5V", "2": "GND", "3": "LDO_EN", "4": "LDO_NR", "5": "VMCU",
    }),
    Part("U4", "BALUN_0900BL15C050", "0900BL15C050", "Package_TO_SOT_SMD:SOT-363_SC-70-6", (459.74, 90.17), {
        "1": "RF_UBAL", "2": "RF_BIAS", "3": "SUBG_OP", "4": "SUBG_ON", "5": "GND", "6": None,
    }),
    Part("X1", "Crystal4", "39.000 MHz", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", (490.22, 299.72), {
        "1": "XTAL_HF_I", "2": "GND", "3": "XTAL_HF_O", "4": "GND",
    }),
    Part("X2", "Crystal2", "32.768 kHz", "Crystal:Crystal_SMD_3215-2Pin_3.2x1.5mm", (490.22, 350.52), {
        "1": "XTAL_LF_I", "2": "XTAL_LF_O",
    }),
    Part("J1", "SMA", "SMA", "Connector_Coaxial:SMA_Amphenol_132289_EdgeMount", (568.96, 210.82), {
        "1": "RF_SMA", "2": "GND", "3": "GND", "4": "GND", "5": "GND",
    }),
    Part("J2", "USB_MICRO_B", "USB_Micro_B", "Connector_USB:USB_Micro-B_Molex_47346-0001", (54.61, 49.53), {
        "1": "+5V", "2": None, "3": None, "4": None, "5": "GND", "6": "GND",
    }),
    Part("J3", "SWD_2x05", "SWD", "Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical", (110.49, 330.2), {
        "1": "VMCU", "2": "SWDIO", "3": "GND", "4": "SWCLK", "5": "GND",
        "6": "SWO", "7": None, "8": None, "9": "GND", "10": "RESET",
    }),
    Part("D1", "SMF5_0A", "SMF5.0A", "Diode_SMD:D_SMF", (100.33, 30.48), {"1": "+5V", "2": "GND"}),
    Part("R1", "R", "10k", R0402, (180.34, 299.72), {"1": "RESET", "2": "VMCU"}),
    Part("R2", "R", "330k", R0402, (180.34, 240.03), {"1": "FLASH_CS", "2": "VMCU"}),
    Part("R3", "R", "10k", R0402, (180.34, 254.0), {"1": "FLASH_WP", "2": "VMCU"}),
    Part("R4", "R", "10k", R0402, (180.34, 269.24), {"1": "FLASH_RESET", "2": "VMCU"}),
    Part("R5", "R", "100k", R0402, (114.3, 110.49), {"1": "LDO_EN", "2": "+5V"}),
    Part("L1", "L", "2u2", L0402, (444.5, 149.86), {"1": "VMCU", "2": "RF_BIAS"}),
    Part("L2", "L", "2n2", L0402, (510.54, 90.17), {"1": "RF_A", "2": "GND"}, rotation=90),
    Part("L3", "L", "0n8", L0402, (510.54, 170.18), {"1": "RF_B", "2": "GND"}, rotation=90),
    Part("L4", "L", "7n5", L0402, (459.74, 210.82), {"1": "RF_B", "2": "RF_C"}),
    Part("L5", "L", "0R", L0402, (274.32, 284.48), {"1": "VMCU", "2": "RFVDD"}),
    Part("L6", "L", "0R", L0402, (274.32, 304.8), {"1": "VMCU", "2": "PAVDD"}),
    Part("L7", "L", "0R", L0402, (274.32, 325.12), {"1": "VMCU", "2": "AVDD"}),
    Part("L8", "L", "18n", L0402, (274.32, 345.44), {"1": "VREGSW", "2": "VREGVDD"}, rotation=90),
    Part("L9", "L", "0R", L0402, (274.32, 365.76), {"1": "VREGVDD", "2": "DVDD"}),
    Part("C1", "C", "100n", C0402, (444.5, 175.26), {"1": "RF_BIAS", "2": "GND"}),
    Part("C2", "C", "5p7", C0402, (459.74, 130.81), {"1": "RF_UBAL", "2": "RF_A"}),
    Part("C3", "C", "5p7", C0402, (459.74, 170.18), {"1": "RF_A", "2": "RF_B"}),
    Part("C4", "C", "4p2", C0402, (510.54, 130.81), {"1": "RF_B", "2": "GND"}, rotation=90),
    Part("C5", "C", "100p", C0402, (535.94, 210.82), {"1": "RF_C", "2": "RF_SMA"}),
    Part("C6", "C", "220p", C0402, (510.54, 210.82), {"1": "RF_SMA", "2": "GND"}, rotation=90),
    Part("C7", "C", "100n", C0402, (260.35, 85.09), {"1": "VMCU", "2": "GND"}),
    Part("C8", "C", "1u", C0402, (280.67, 85.09), {"1": "VMCU", "2": "GND"}),
    Part("C9", "C", "100n", C0402, (299.72, 85.09), {"1": "VMCU", "2": "GND"}),
    Part("C10", "C", "1u", C0402, (320.04, 85.09), {"1": "VMCU", "2": "GND"}),
    Part("C11", "C", "100n", C0402, (340.36, 85.09), {"1": "VMCU", "2": "GND"}),
    Part("C12", "C", "1u", C0402, (260.35, 215.9), {"1": "VMCU", "2": "GND"}),
    Part("C13", "C", "100n", C0402, (280.67, 215.9), {"1": "VMCU", "2": "GND"}),
    Part("C14", "C", "1u", C0402, (299.72, 215.9), {"1": "VMCU", "2": "GND"}),
    Part("C15", "C", "100n", C0402, (320.04, 215.9), {"1": "VMCU", "2": "GND"}),
    Part("C16", "C", "1u", C0402, (340.36, 215.9), {"1": "VMCU", "2": "GND"}),
    Part("C17", "C", "1u", C0402, (330.2, 284.48), {"1": "RFVDD", "2": "GND"}),
    Part("C18", "C", "100n", C0402, (360.68, 284.48), {"1": "RFVDD", "2": "GND"}),
    Part("C19", "C", "1u", C0402, (330.2, 304.8), {"1": "PAVDD", "2": "GND"}),
    Part("C20", "C", "100n", C0402, (360.68, 304.8), {"1": "PAVDD", "2": "GND"}),
    Part("C21", "C", "1u", C0402, (330.2, 325.12), {"1": "AVDD", "2": "GND"}),
    Part("C22", "C", "100n", C0402, (360.68, 325.12), {"1": "AVDD", "2": "GND"}),
    Part("C23", "C", "1u", C0402, (330.2, 345.44), {"1": "DECOUPLE", "2": "GND"}),
    Part("C24", "C", "1u", C0402, (360.68, 345.44), {"1": "VREGVDD", "2": "GND"}),
    Part("C25", "C", "1u", C0402, (330.2, 365.76), {"1": "DVDD", "2": "GND"}),
    Part("C26", "C", "10p", C0402, (454.66, 299.72), {"1": "XTAL_HF_I", "2": "GND"}),
    Part("C27", "C", "10p", C0402, (524.51, 299.72), {"1": "XTAL_HF_O", "2": "GND"}),
    Part("C28", "C", "12p", C0402, (454.66, 350.52), {"1": "XTAL_LF_I", "2": "GND"}),
    Part("C29", "C", "12p", C0402, (524.51, 350.52), {"1": "XTAL_LF_O", "2": "GND"}),
    Part("C30", "C", "100n", C0402, (49.53, 299.72), {"1": "VMCU", "2": "GND"}),
    Part("C31", "C", "10n", C0402, (114.3, 124.46), {"1": "LDO_NR", "2": "GND"}),
    Part("C32", "C", "1u", C0402, (100.33, 59.69), {"1": "+5V", "2": "GND"}),
    Part("C33", "C", "1u", C0402, (170.18, 129.54), {"1": "VMCU", "2": "GND"}),
    Part("C34", "C", "10u", C0402, (170.18, 144.78), {"1": "VMCU", "2": "GND"}),
    Part("C35", "C", "1u", C0402, (170.18, 160.02), {"1": "VMCU", "2": "GND"}),
    Part("C36", "C", "100n", C0402, (100.33, 80.01), {"1": "+5V", "2": "GND"}),
    Part("C37", "C", "100n", C0402, (180.34, 314.96), {"1": "RESET", "2": "GND"}),
]


def _snap(value: float) -> float:
    return round(value / 1.27) * 1.27


for _part in PARTS:
    _part.at = (_snap(_part.at[0]), _snap(_part.at[1]))
