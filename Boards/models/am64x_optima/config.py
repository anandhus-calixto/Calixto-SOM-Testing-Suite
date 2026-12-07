"""AM64X-OPTIMA-EVB board definition. Not fully validated yet."""
import os
from functools import partial

from .tests import (
    test_can,
    test_emmc,
    test_ethernet,
    test_rs485,
    test_rtc,
    test_usb_host,
)

BOARD_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BOARD_DIR, "assets")

# Keep the keys "can" / "rs485" - TestPage uses them to pass the USB
# adapter ports.
PERIPHERALS = [
    ("emmc", "eMMC", test_emmc),
    ("usb_host", "USB Host", test_usb_host),
    ("rtc", "RTC", test_rtc),
    ("ethernet0", "Ethernet 0", partial(test_ethernet, iface="eth0")),
    ("ethernet1", "Ethernet 1", partial(test_ethernet, iface="eth1")),
    ("ethernet2", "Ethernet 2", partial(test_ethernet, iface="eth2")),
    ("can", "CAN", partial(test_can, iface="main_mcan0", bitrate=200000)),
    ("rs485", "RS485", partial(test_rs485, tty_dev="/dev/ttyS1")),
]

BOARD = {
    "display_name": "AM64X-OPTIMA",
    "subtitle": "8 peripherals · Triple Ethernet · eMMC · USB · RTC · CAN · RS485",
    "image_path": os.path.join(ASSETS_DIR, "am64x_optima.png"),
    "warning_image": os.path.join(ASSETS_DIR, "am64x_optima_warning.png"),
    # Shown in the pre-test checklist popup, below the image
    "warning_notes": [
        "Keep the boot mode switch at 0001 for SD boot.",
    ],
    "peripherals": PERIPHERALS,
    "controls": {
        "show_login": True,
        "show_reboot": True,
        "dtbo_options": [],
    },
    # AM64x has no display subsystem
    "displays": [],
    "order": 15,
    "enabled": True,
}
