from pytest import fixture, raises
from unittest.mock import patch
from bt_dualboot.bt_sync_manager import BtSyncManager, DeviceNotFoundError
from bt_dualboot.bluetooth_device import BluetoothDevice
from bt_dualboot.bt_windows.convert import mac_to_reg_key, hex_string_to_reg_value

# EXPERIMENTAL:
# import windows_registry_test fixtures
# implies usage of `tests.bt_windows.shared_fixtures` fixtures
#   which implies `tests.windows_registry.shared_fixtures`
#   with it's `windows_registry_test/sample_data/`
from tests.bt_windows.shared_fixtures import *
from tests.bt_linux.shared_fixtures import *


SAMPLE_PUSH_MAC1 = "C2:9E:1D:E2:3D:A5"
SAMPLE_PUSH_MAC2 = "B8:94:A5:FD:F1:0A"

ADAPTER_MAC = "A4:6B:6C:9D:E2:FB"
DEVICE_MAC_A = "A4:BF:C6:D0:E5:FF"
DEVICE_MAC_B = "B6:C2:D3:E5:F2:0D"
PAIRING_KEY_A = "A43C6BD9E1592C1FFA0DE17F3DB6F38B"
PAIRING_KEY_B = "A515CBE4E8F2E236FF999C0A53369EF6"

# multi-adapter fixtures (same device MAC on more than one adapter)
ADAPTER_A = "A4:6B:6C:9D:E2:FB"
ADAPTER_B = "B4:6B:6C:9D:E2:FB"
SHARED_MAC = "C2:9E:1D:E2:3D:A5"
LINUX_ONLY_MAC = "D1:8A:4E:71:5D:C1"
SHARED_KEY_A = "11111111111111111111111111111111"
SHARED_KEY_B = "22222222222222222222222222222222"
SHARED_OLD_KEY_A = "33333333333333333333333333333333"
SHARED_OLD_KEY_B = "44444444444444444444444444444444"


def _linux(mac, adapter, key):
    return BluetoothDevice(
        mac=mac,
        adapter_mac=adapter,
        pairing_key=key,
        source=BluetoothDevice.source_linux(),
    )


def _windows(mac, adapter, key):
    return BluetoothDevice(
        mac=mac,
        adapter_mac=adapter,
        pairing_key=key,
        source=BluetoothDevice.source_windows(),
    )


def _patch_devices(linux_devices, windows_devices):
    return (
        patch(
            "bt_dualboot.bt_sync_manager.bt_sync_manager.get_linux_devices",
            return_value=linux_devices,
        ),
        patch(
            "bt_dualboot.bt_sync_manager.bt_sync_manager.get_windows_devices",
            return_value=windows_devices,
        ),
    )



class FakeWindowsRegistry:
    def __init__(self):
        self.imported = []

    def import_dict(self, data_dict, *args, **kwargs):
        self.imported.append(data_dict)


@fixture
def sync_manager(import_devices, windows_registry):
    return BtSyncManager(windows_registry)


@fixture
@patch("bt_dualboot.bt_linux.devices.LINUX_BT_DIR", bt_linux_sample_01_unwrapped())
def just_pushed(sync_manager):
    sync_manager.push([SAMPLE_PUSH_MAC1])
    sync_manager.flush_cache()


@patch("bt_dualboot.bt_linux.devices.LINUX_BT_DIR", bt_linux_sample_01_unwrapped())
class TestBtSyncManager__Initial:
    def test_devices_both_synced(self, sync_manager):
        expected_macs = ["A4:BF:C6:D0:E5:FF", "B6:C2:D3:E5:F2:0D", "A4:80:1D:C5:4F:7E"]

        devices = sync_manager.devices_both_synced()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)

    def test_devices_needs_sync(self, sync_manager):
        expected_macs = [
            "C2:9E:1D:E2:3D:A5",
            "B8:94:A5:FD:F1:0A",
        ]

        devices = sync_manager.devices_needs_sync()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)

    def test_devices_absent_windows(self, sync_manager):
        expected_macs = ["D1:8A:4E:71:5D:C1", "C4:72:B3:6F:82:42"]

        devices = sync_manager.devices_absent_windows()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)


@patch("bt_dualboot.bt_linux.devices.LINUX_BT_DIR", bt_linux_sample_01_unwrapped())
class TestBtSyncManager__AfterSync:
    def test_devices_both_synced(self, sync_manager, just_pushed):
        expected_macs = [
            "A4:BF:C6:D0:E5:FF",
            "B6:C2:D3:E5:F2:0D",
            "A4:80:1D:C5:4F:7E",
            "C2:9E:1D:E2:3D:A5",
        ]

        devices = sync_manager.devices_both_synced()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)

    def test_devices_needs_sync(self, sync_manager, just_pushed):
        expected_macs = [
            "B8:94:A5:FD:F1:0A",
        ]

        devices = sync_manager.devices_needs_sync()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)

    def test_devices_absent_windows(self, sync_manager, just_pushed):
        expected_macs = ["D1:8A:4E:71:5D:C1", "C4:72:B3:6F:82:42"]

        devices = sync_manager.devices_absent_windows()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)


@patch("bt_dualboot.bt_linux.devices.LINUX_BT_DIR", bt_linux_sample_01_unwrapped())
class TestBtSyncManager__push:
    def assert_effect(self, sync_manager):
        expected_macs = ["B8:94:A5:FD:F1:0A"]

        devices = sync_manager.devices_needs_sync()
        devices_macs = [device.mac for device in devices]
        assert sorted(devices_macs) == sorted(expected_macs)

    def test_ensure_push_resets_cache(self, sync_manager):
        # populate & corrupt cache
        sync_manager.devices_needs_sync()
        sync_manager.index_cache[(SAMPLE_PUSH_MAC1, ADAPTER_MAC)]["windows"] = None

        sync_manager.push(BluetoothDevice(mac=SAMPLE_PUSH_MAC1))
        # EXPECT no exceptions raised
        assert True

    def test_push_accept_single_mac(self, sync_manager):
        sync_manager.push(SAMPLE_PUSH_MAC1)
        self.assert_effect(sync_manager)

    def test_push_accept_list_of_macs(self, sync_manager):
        sync_manager.push([SAMPLE_PUSH_MAC1])
        self.assert_effect(sync_manager)

    def test_push_accept_single_bt_instance(self, sync_manager):
        sync_manager.push(BluetoothDevice(mac=SAMPLE_PUSH_MAC1))
        self.assert_effect(sync_manager)

    def test_push_accept_list_of_bt_instances(self, sync_manager):
        sync_manager.push([BluetoothDevice(mac=SAMPLE_PUSH_MAC1)])
        self.assert_effect(sync_manager)

    def test_push_updates_multiple_devices(self, sync_manager):
        sync_manager.push([SAMPLE_PUSH_MAC1, SAMPLE_PUSH_MAC2])
        assert sync_manager.devices_needs_sync() == []


class TestBtSyncManager__update_windows_registry:
    def test_keeps_all_devices_of_same_adapter(self):
        windows_registry = FakeWindowsRegistry()
        sync_manager = BtSyncManager(windows_registry)
        device_a = BluetoothDevice(
            mac=DEVICE_MAC_A, adapter_mac=ADAPTER_MAC, pairing_key=PAIRING_KEY_A
        )
        device_b = BluetoothDevice(
            mac=DEVICE_MAC_B, adapter_mac=ADAPTER_MAC, pairing_key=PAIRING_KEY_B
        )

        sync_manager._update_windows_registry([device_a, device_b])

        assert len(windows_registry.imported) == 1
        imported = windows_registry.imported[0]

        section_key = sync_manager._get_reg_adapter_section_key(device_a)
        assert list(imported.keys()) == [section_key]

        expected_section = {
            f'"{mac_to_reg_key(DEVICE_MAC_A)}"': hex_string_to_reg_value(PAIRING_KEY_A),
            f'"{mac_to_reg_key(DEVICE_MAC_B)}"': hex_string_to_reg_value(PAIRING_KEY_B),
        }
        assert imported[section_key] == expected_section


class TestBtSyncManager__multi_adapter:
    def _indexed(self, linux_devices, windows_devices):
        windows_registry = FakeWindowsRegistry()
        sync_manager = BtSyncManager(windows_registry)
        linux_patch, windows_patch = _patch_devices(linux_devices, windows_devices)
        return sync_manager, windows_registry, linux_patch, windows_patch

    def test_index_keyed_by_device_and_adapter(self):
        linux_devices = [
            _linux(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
            _linux(SHARED_MAC, ADAPTER_B, SHARED_KEY_B),
        ]
        windows_devices = [
            _windows(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
            _windows(SHARED_MAC, ADAPTER_B, SHARED_KEY_B),
        ]
        sync_manager, _, linux_patch, windows_patch = self._indexed(
            linux_devices, windows_devices
        )

        with linux_patch, windows_patch:
            index = sync_manager._index_devices()

        assert set(index.keys()) == {
            (SHARED_MAC, ADAPTER_A),
            (SHARED_MAC, ADAPTER_B),
        }
        assert SHARED_MAC not in index
        for entry in index.values():
            assert entry["linux"] is not None
            assert entry["windows"] is not None

    def test_devices_needs_sync_includes_each_adapter(self):
        linux_devices = [
            _linux(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
            _linux(SHARED_MAC, ADAPTER_B, SHARED_KEY_B),
        ]
        windows_devices = [
            _windows(SHARED_MAC, ADAPTER_A, SHARED_OLD_KEY_A),
            _windows(SHARED_MAC, ADAPTER_B, SHARED_OLD_KEY_B),
        ]
        sync_manager, _, linux_patch, windows_patch = self._indexed(
            linux_devices, windows_devices
        )

        with linux_patch, windows_patch:
            devices = sync_manager.devices_needs_sync()

        assert len(devices) == 2
        assert [device.mac for device in devices] == [SHARED_MAC, SHARED_MAC]
        assert {device.adapter_mac for device in devices} == {ADAPTER_A, ADAPTER_B}

    def test_devices_both_synced_per_pair(self):
        linux_devices = [
            _linux(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
            _linux(SHARED_MAC, ADAPTER_B, SHARED_KEY_B),
            _linux(LINUX_ONLY_MAC, ADAPTER_A, SHARED_KEY_A),
        ]
        windows_devices = [
            _windows(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
            _windows(SHARED_MAC, ADAPTER_B, SHARED_KEY_B),
            _windows(LINUX_ONLY_MAC, ADAPTER_A, SHARED_OLD_KEY_A),
        ]
        sync_manager, _, linux_patch, windows_patch = self._indexed(
            linux_devices, windows_devices
        )

        with linux_patch, windows_patch:
            devices = sync_manager.devices_both_synced()

        assert len(devices) == 2
        assert [device.mac for device in devices] == [SHARED_MAC, SHARED_MAC]
        assert {device.adapter_mac for device in devices} == {ADAPTER_A, ADAPTER_B}

    def test_push_writes_each_pair_to_its_adapter(self):
        linux_devices = [
            _linux(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
            _linux(SHARED_MAC, ADAPTER_B, SHARED_KEY_B),
        ]
        windows_devices = [
            _windows(SHARED_MAC, ADAPTER_A, SHARED_OLD_KEY_A),
            _windows(SHARED_MAC, ADAPTER_B, SHARED_OLD_KEY_B),
        ]
        sync_manager, windows_registry, linux_patch, windows_patch = self._indexed(
            linux_devices, windows_devices
        )

        with linux_patch, windows_patch:
            sync_manager.push(SHARED_MAC)

        assert len(windows_registry.imported) == 1
        imported = windows_registry.imported[0]

        section_a = sync_manager._get_reg_adapter_section_key(windows_devices[0])
        section_b = sync_manager._get_reg_adapter_section_key(windows_devices[1])
        device_key = f'"{mac_to_reg_key(SHARED_MAC)}"'

        assert imported == {
            section_a: {device_key: hex_string_to_reg_value(SHARED_KEY_A)},
            section_b: {device_key: hex_string_to_reg_value(SHARED_KEY_B)},
        }

    def test_push_skips_pair_absent_on_windows(self):
        linux_devices = [
            _linux(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
            _linux(SHARED_MAC, ADAPTER_B, SHARED_KEY_B),
        ]
        windows_devices = [
            _windows(SHARED_MAC, ADAPTER_A, SHARED_OLD_KEY_A),
        ]
        sync_manager, windows_registry, linux_patch, windows_patch = self._indexed(
            linux_devices, windows_devices
        )

        with linux_patch, windows_patch:
            sync_manager.push(SHARED_MAC)

            assert len(windows_registry.imported) == 1
            imported = windows_registry.imported[0]
            assert list(imported.keys()) == [
                sync_manager._get_reg_adapter_section_key(windows_devices[0])
            ]

            absent_devices = sync_manager.devices_absent_windows()

        assert [device.adapter_mac for device in absent_devices] == [ADAPTER_B]

    def test_push_raises_when_no_pair_needs_sync(self):
        linux_devices = [
            _linux(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
        ]
        windows_devices = [
            _windows(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
        ]
        sync_manager, windows_registry, linux_patch, windows_patch = self._indexed(
            linux_devices, windows_devices
        )

        with linux_patch, windows_patch:
            with raises(DeviceNotFoundError) as exc_info:
                sync_manager.push(SHARED_MAC)

        assert str(exc_info.value) == (
            f"Can't push {SHARED_MAC}! Not found or already in sync!"
        )
        assert windows_registry.imported == []

    def test_devices_absent_windows_preserved(self):
        linux_devices = [
            _linux(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
            _linux(SHARED_MAC, ADAPTER_B, SHARED_KEY_B),
            _linux(LINUX_ONLY_MAC, ADAPTER_A, SHARED_KEY_A),
        ]
        windows_devices = [
            _windows(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
            _windows(SHARED_MAC, ADAPTER_B, SHARED_KEY_B),
        ]
        sync_manager, _, linux_patch, windows_patch = self._indexed(
            linux_devices, windows_devices
        )

        with linux_patch, windows_patch:
            devices = sync_manager.devices_absent_windows()

        assert len(devices) == 1
        assert devices[0].mac == LINUX_ONLY_MAC
        assert devices[0].adapter_mac == ADAPTER_A

    def test_no_multi_adapter_warning(self, capsys):
        linux_devices = [
            _linux(SHARED_MAC, ADAPTER_A, SHARED_KEY_A),
            _linux(SHARED_MAC, ADAPTER_B, SHARED_KEY_B),
        ]
        windows_devices = [
            _windows(SHARED_MAC, ADAPTER_A, SHARED_OLD_KEY_A),
            _windows(SHARED_MAC, ADAPTER_B, SHARED_OLD_KEY_B),
        ]
        sync_manager, _, linux_patch, windows_patch = self._indexed(
            linux_devices, windows_devices
        )

        with linux_patch, windows_patch:
            sync_manager._index_devices()

        captured = capsys.readouterr()
        assert "WARNING" not in captured.err
