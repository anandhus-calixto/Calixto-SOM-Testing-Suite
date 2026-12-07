"""AM62L-STAMP-EVB board definition. Fully tested."""
import os

from .tests import (
    DtboApplyRunner,
    test_can,
    test_emmc,
    test_ethernet,
    test_rs485,
    test_rtc,
    test_usb_host,
    test_usb_otg,
)

BOARD_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BOARD_DIR, "assets")

PERIPHERALS = [
    ("emmc", "eMMC", test_emmc),
    ("usb_host", "USB Host", test_usb_host),
    ("usb_otg", "USB OTG", test_usb_otg),
    ("rtc", "RTC", test_rtc),
    ("ethernet", "Ethernet", test_ethernet),
    ("can", "CAN", test_can),
    ("rs485", "RS485", test_rs485),
]

BOARD = {
    "display_name": "AM62L-STAMP",
    "subtitle": "9 Peripherals · eMMC · USB Host · USB OTG · RTC · Ethernet · CAN · RS485 · MIPI DSI · Parallel RGB",
    "image_path": os.path.join(ASSETS_DIR, "am62l_stamp.png"),
    "warning_image": os.path.join(ASSETS_DIR, "am62l_stamp_warning.png"),
    "peripherals": PERIPHERALS,
    "controls": {
        "show_login": True,
        "show_reboot": True,
        "dtbo_options": [
            ("MIPI DSI", "ti/k3-am62l-calixto-stamp-dsi-waveshare-4inch-panel.dtbo"),
            ("Parallel RGB", "ti/k3-am62l-calixto-stamp-parallel-RGB-panel.dtbo"),
        ],
    },
    "dtbo_runner": DtboApplyRunner,
    "displays": ["MIPI DSI", "Parallel RGB"],
    "order": 10,
    "enabled": True,
}
