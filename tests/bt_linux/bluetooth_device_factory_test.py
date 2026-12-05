from bt_dualboot.bt_linux.bluetooth_device_factory import *
import os

SAMPLES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data_samples")
SMPL_BT_SAMPLE_01 = os.path.join(SAMPLES_DIR, "bt_sample_01")
SAMPLE_DEVICE_INFO_PATH = os.path.join(
    SMPL_BT_SAMPLE_01, "A4:6B:6C:9D:E2:FB", "B6:C2:D3:E5:F2:0D", "info"
)
BLE_DEVICE_INFO_PATH = os.path.join(
    SMPL_BT_SAMPLE_01, "A4:6B:6C:9D:E2:FB", "E4:5F:01:23:45:67", "info"
)
INVALID_MACS_DEVICE_INFO_PATH = os.path.join(SMPL_BT_SAMPLE_01, "invalid", "info")


def test_extract_macs():
    expected = {"device_mac": "B6:C2:D3:E5:F2:0D", "adapter_mac": "A4:6B:6C:9D:E2:FB"}
    assert extract_macs(SAMPLE_DEVICE_INFO_PATH) == expected


def test_extract_info():
    expected = {
        "name": "DEV-1-02-Name",
        "class": "0x000540",
        "pairing_key": "A515CBE4E8F2E236FF999C0A53369EF6",
    }
    assert extract_info(SAMPLE_DEVICE_INFO_PATH) == expected


def test_bluetooth_device_factory():
    device = bluetooth_device_factory(SAMPLE_DEVICE_INFO_PATH)

    # fmt: off
    assert device.__class__.__name__    == "BluetoothDevice"
    assert device.klass                 == "0x000540"
    assert device.mac                   == "B6:C2:D3:E5:F2:0D"
    assert device.name                  == "DEV-1-02-Name"
    assert device.pairing_key           == "A515CBE4E8F2E236FF999C0A53369EF6"
    # fmt: on


def test_extract_info__ble_without_link_key():
    expected = {
        "name": "MX Anywhere 3",
        "class": None,
        "pairing_key": None,
    }
    assert extract_info(BLE_DEVICE_INFO_PATH) == expected


def test_bluetooth_device_factory__ble_returns_none():
    assert bluetooth_device_factory(BLE_DEVICE_INFO_PATH) is None


def test_bluetooth_device_factory__invalid_mac_returns_none():
    assert bluetooth_device_factory(INVALID_MACS_DEVICE_INFO_PATH) is None
