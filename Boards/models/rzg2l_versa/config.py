"""RZG2L-VERSA-EVB board definition. Not fully validated yet."""
import os
from functools import partial

from .tests import test_camera, test_emmc, test_ethernet, test_rtc, test_usb_host

BOARD_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BOARD_DIR, "assets")

PERIPHERALS = [
    ("emmc", "eMMC", test_emmc),
    ("usb_host", "USB Host", test_usb_host),
    ("usb_otg", "USB OTG", test_usb_host),
    ("rtc", "RTC", test_rtc),
    ("ethernet0", "Ethernet 0", partial(test_ethernet, iface="eth0")),
    ("ethernet1", "Ethernet 1", partial(test_ethernet, iface="eth1")),
    ("can", "CAN", None),
    ("rs485", "RS485", None),
    ("mipi_csi", "MIPI CSI", test_camera),
    ("mipi_dsi", "MIPI DSI", None),
]

BOARD = {
    "display_name": "RZG2L-VERSA",
    "subtitle": "10 peripherals · Dual Ethernet · eMMC · USB Host/OTG · RTC · CAN · RS485 · MIPI CSI/DSI",
    "image_path": os.path.join(ASSETS_DIR, "rzg2l_versa.png"),
    # TODO: rzg2l_versa_warning.png was referenced in the old config but never existed
    "warning_image": os.path.join(ASSETS_DIR, "rzg2l_versa_warning.png"),
    "peripherals": PERIPHERALS,
    "controls": {
        "show_login": True,
        "show_reboot": True,
        "dtbo_options": [],
    },
    "displays": ["MIPI DSI"],
    "order": 30,
    "enabled": True,
}
