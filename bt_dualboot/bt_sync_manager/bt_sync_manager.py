from contextlib import contextmanager

# fmt: off
from bt_dualboot.bt_linux.devices   import get_devices as get_linux_devices
from bt_dualboot.bt_windows.devices import get_devices as get_windows_devices
from bt_dualboot.bt_windows.convert import mac_to_reg_key, hex_string_to_reg_value
from bt_dualboot.bluetooth_device   import BluetoothDevice
# fmt: on


class DeviceNotFoundError(Exception):
    pass


class BtSyncManager:
    """Provides service for syncing of bluetooth pairing keys between Linux and Windows

    Terms:
        push: write pairing keys from Linux to Windows
        pull: write pairing keys from Windows to Linx (not implemented, out of scope of this tool)
    """

    def __init__(self, windows_registry):
        self.windows_registry = windows_registry
        self.index_cache = None

    def flush_cache(self):
        self.index_cache = None

    @contextmanager
    def no_cache(self):
        """
        Usage:
            with sync_manager.no_cache():
                pass
        """
        self.flush_cache()
        yield
        self.flush_cache()

    def _index_devices(self):
        """
        Indexes and chache BluetoothDevice lists both from Linux and Windows

        Devices are paired by (device_mac, adapter_mac) so that the same device
        paired on multiple Bluetooth adapters is handled per adapter.

        !cached

        NOTE: this index used to match Windows and Linux devices prior copy&update data

        Returns:
            dict<(MAC, adapter_MAC):dict>: keys are (device_mac, adapter_mac) tuples
                (MACs in uppercase); values are dicts like
                {"linux": BluetoothDevice|None, "windows": BluetoothDevice|None}
        """
        if self.index_cache is not None:
            return self.index_cache

        index = {}

        # fmt: off
        linux_devices   = get_linux_devices()
        windows_devices = get_windows_devices(self.windows_registry)
        # fmt: on

        for device in linux_devices:
            key = (device.mac.upper(), device.adapter_mac.upper() if device.adapter_mac else None)
            index.setdefault(key, {"linux": None, "windows": None})["linux"] = device

        for device in windows_devices:
            key = (device.mac.upper(), device.adapter_mac.upper() if device.adapter_mac else None)
            index.setdefault(key, {"linux": None, "windows": None})["windows"] = device

        self.index_cache = index
        return self.index_cache

    def _get_reg_adapter_section_key(self, device):
        return (
            r"ControlSet001\Services\BTHPORT\Parameters\Keys" + "\\" + mac_to_reg_key(device.adapter_mac)
        )

    def devices_both_synced(self):
        """
        !uses cached

        Returns:
            list<BluetoothDevice>: Linux devices which have the same pairing_key as
                their Windows counterpart for the same (device_mac, adapter_mac) pair
        """

        index = self._index_devices()

        return [
            entry["linux"]
            for entry in index.values()
            if entry["linux"] is not None
            and entry["windows"] is not None
            and entry["linux"].pairing_key == entry["windows"].pairing_key
        ]

    def devices_needs_sync(self):
        """
        !uses cached

        Returns:
            list<BluetoothDevice>: Linux devices which exist both in Linux and Windows
                for the same (device_mac, adapter_mac) pair, but have different pairing keys
        """
        index = self._index_devices()

        return [
            entry["linux"]
            for entry in index.values()
            if entry["linux"] is not None
            and entry["windows"] is not None
            and entry["linux"].pairing_key != entry["windows"].pairing_key
        ]

    def devices_absent_windows(self):
        """
        !uses cached

        Returns:
            list<BluetoothDevice>: Linux devices which have no Windows counterpart
                for the same (device_mac, adapter_mac) pair
        """

        index = self._index_devices()
        return [
            entry["linux"]
            for entry in index.values()
            if entry["linux"] is not None and entry["windows"] is None
        ]

    def _param_get_macs_list(self, device_or_mac_or_list):
        """Align plural argument to list of devices MACs

        Args:
            device_or_mac_or_list (str|BluetoothDevice|list<str>|list<BluetoothDevice>)

        Returns:
            list<str>: list of devices MACs like ["B6:C2:D3:E5:F2:0D", ...]
        """
        # handling: type|list<type> pluralism
        target_items_dirty = device_or_mac_or_list
        if not isinstance(target_items_dirty, list):
            target_items_dirty = [target_items_dirty]

        # handling: list<str>|list<BluetoothDevice> pluralism
        target_items_macs = []
        for item in target_items_dirty:
            if isinstance(item, BluetoothDevice):
                target_items_macs.append(item.mac)
            else:
                target_items_macs.append(item)

        return target_items_macs

    def _update_windows_registry(self, devices):
        """Performs Windows registry import for given devices

        !updates Windows Hive file

        Args:
            devices (list<BluetoothDevice>): list of BluetoothDevice for import
        """
        for_import = {}
        for device in devices:
            section_key = self._get_reg_adapter_section_key(device)
            device_key = f'"{mac_to_reg_key(device.mac)}"'
            pairing_key = hex_string_to_reg_value(device.pairing_key)
            for_import.setdefault(section_key, {})[device_key] = pairing_key

        self.windows_registry.import_dict(for_import)

    def push(self, device_or_mac_or_list, dry_run=False):
        """Copy pairing keys from Linux to Windows, import updates into Windows registry

        A MAC applies to all (device_mac, adapter_mac) pairs of that MAC which need
        sync (present in both sources with divergent pairing keys). Each pairing key is
        written into the registry section of the corresponding adapter. Pairs which are
        absent on Windows are not written and keep being reported by
        devices_absent_windows().

        !updates Windows Hive file

        Args:
            device_or_mac_or_list (str|BluetoothDevice|list<str>|list<BluetoothDevice>)

        Raises:
            DeviceNotFoundError
        """
        target_macs = [mac.upper() for mac in self._param_get_macs_list(device_or_mac_or_list)]
        target_macs_set = set(target_macs)

        with self.no_cache():
            index = self._index_devices()

            needs_sync_macs = {device.mac for device in self.devices_needs_sync()}
            absent_in_needs_sync = target_macs_set - needs_sync_macs
            if len(absent_in_needs_sync) > 0:
                macs_msg = ", ".join(sorted(absent_in_needs_sync))
                raise DeviceNotFoundError(f"Can't push {macs_msg}! Not found or already in sync!")

            devices_for_update = []
            for (device_mac, _adapter_mac), entry in index.items():
                if device_mac not in target_macs_set:
                    continue

                device_linux = entry["linux"]
                device_windows = entry["windows"]
                if device_linux is None or device_windows is None:
                    continue
                if device_linux.pairing_key == device_windows.pairing_key:
                    continue

                device_windows.pairing_key = device_linux.pairing_key
                devices_for_update.append(device_windows)

            if dry_run is not True:
                self._update_windows_registry(devices_for_update)
            else:
                print(
                    f"> DRY RUN: push devices {', '.join([device.mac for device in devices_for_update])}"
                )
