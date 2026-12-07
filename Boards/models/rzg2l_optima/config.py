"""RZG2L-OPTIMA-EVB board definition. Not fully validated yet."""
import os

from .tests import test_camera, test_emmc, test_ethernet, test_rtc, test_usb_host

BOARD_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BOARD_DIR, "assets")

PERIPHERALS = [
    ("emmc", "eMMC", test_emmc),
    ("usb_host", "USB Host", test_usb_host),
    ("usb_otg", "USB OTG", test_usb_host),
    ("rtc", "RTC", test_rtc),
    ("ethernet", "Ethernet", test_ethernet),
    ("can", "CAN", None),
    ("rs485", "RS485", None),
    ("mipi_csi", "MIPI CSI", test_camera),
    ("mipi_dsi", "MIPI DSI", None),
]

BOARD = {
    "display_name": "RZG2L-OPTIMA",
    "subtitle": "9 peripherals · eMMC · USB Host/OTG · RTC · Ethernet · CAN · RS485 · MIPI CSI/DSI",
    "image_path": os.path.join(ASSETS_DIR, "rzg2l_optima.png"),
    # TODO: rzg2l_optima_warning.png was referenced in the old config but never existed
    "warning_image": os.path.join(ASSETS_DIR, "rzg2l_optima_warning.png"),
    "peripherals": PERIPHERALS,
    "controls": {
        "show_login": True,
        "show_reboot": True,
        "dtbo_options": [],
    },
    "displays": ["MIPI DSI"],
    "order": 20,
    "enabled": True,
}
