"""Read Windows GPU Process Memory counters for the selected NVIDIA adapter."""

import ctypes
import os
import re
import uuid
from ctypes import wintypes


class Luid(ctypes.Structure):
    _fields_ = [('LowPart', wintypes.DWORD), ('HighPart', wintypes.LONG)]


class AdapterDescription(ctypes.Structure):
    _fields_ = [
        ('Description', wintypes.WCHAR * 128),
        ('VendorId', wintypes.UINT), ('DeviceId', wintypes.UINT),
        ('SubSysId', wintypes.UINT), ('Revision', wintypes.UINT),
        ('DedicatedVideoMemory', ctypes.c_size_t),
        ('DedicatedSystemMemory', ctypes.c_size_t),
        ('SharedSystemMemory', ctypes.c_size_t),
        ('AdapterLuid', Luid), ('Flags', wintypes.UINT),
    ]


class CounterValueUnion(ctypes.Union):
    _fields_ = [('longValue', wintypes.LONG), ('doubleValue', ctypes.c_double),
                ('largeValue', ctypes.c_longlong), ('ansiStringValue', ctypes.c_char_p),
                ('wideStringValue', wintypes.LPWSTR)]


class CounterValue(ctypes.Structure):
    _anonymous_ = ('value',)
    _fields_ = [('CStatus', wintypes.DWORD), ('value', CounterValueUnion)]


class CounterItem(ctypes.Structure):
    _fields_ = [('name', wintypes.LPWSTR), ('value', CounterValue)]


def _com_method(obj, index, return_type, *argument_types):
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(return_type, ctypes.c_void_p, *argument_types)(vtable[index])


def nvidia_adapters():
    """Return DXGI adapter names and locally unique identifiers."""
    dxgi = ctypes.WinDLL('dxgi', use_last_error=True)
    factory_id = (ctypes.c_ubyte * 16).from_buffer_copy(
        uuid.UUID('770aae78-f26f-4dba-a829-253c83d1b387').bytes_le)
    factory = ctypes.c_void_p()
    create = dxgi.CreateDXGIFactory1
    create.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    create.restype = ctypes.c_long
    if create(ctypes.byref(factory_id), ctypes.byref(factory)) != 0:
        return []
    adapters = []
    try:
        enum = _com_method(factory, 12, ctypes.c_long, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p))
        for index in range(64):
            adapter = ctypes.c_void_p()
            if enum(factory, index, ctypes.byref(adapter)) != 0:
                break
            try:
                desc = AdapterDescription()
                get_desc = _com_method(adapter, 10, ctypes.c_long, ctypes.POINTER(AdapterDescription))
                if get_desc(adapter, ctypes.byref(desc)) == 0 and desc.VendorId == 0x10DE:
                    adapters.append((desc.Description, (desc.AdapterLuid.HighPart & 0xFFFFFFFF, desc.AdapterLuid.LowPart)))
            finally:
                _com_method(adapter, 2, wintypes.ULONG)(adapter)
    finally:
        _com_method(factory, 2, wintypes.ULONG)(factory)
    return adapters


def select_adapter(adapters, gpu_name):
    """Avoid attributing memory to the wrong GPU if adapter names are ambiguous."""
    name = gpu_name.casefold().strip()
    matches = [luid for description, luid in adapters if name and name in description.casefold()]
    if len(matches) == 1:
        return matches[0]
    if not name and len(adapters) == 1:
        return adapters[0][1]
    return None


def _configure_pdh():
    pdh = ctypes.WinDLL('pdh', use_last_error=True)
    pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(ctypes.c_void_p)]
    pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(ctypes.c_void_p)]
    pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
    pdh.PdhGetFormattedCounterArrayW.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
    for function in (pdh.PdhOpenQueryW, pdh.PdhAddEnglishCounterW, pdh.PdhCollectQueryData,
                     pdh.PdhGetFormattedCounterArrayW, pdh.PdhCloseQuery):
        function.restype = wintypes.DWORD
    return pdh


def process_counters():
    """Return (PID, adapter LUID, dedicated bytes) records, or None on error."""
    pdh = _configure_pdh()
    query = ctypes.c_void_p()
    counter = ctypes.c_void_p()
    if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)):
        return None
    try:
        if pdh.PdhAddEnglishCounterW(query, r'\GPU Process Memory(*)\Dedicated Usage', 0, ctypes.byref(counter)):
            return None
        if pdh.PdhCollectQueryData(query):
            return None
        size = wintypes.DWORD()
        count = wintypes.DWORD()
        status = pdh.PdhGetFormattedCounterArrayW(counter, 0x00000400, ctypes.byref(size), ctypes.byref(count), None)
        if status != 0x800007D2 or not size.value:
            return None
        for _ in range(3):
            buf = ctypes.create_string_buffer(size.value)
            status = pdh.PdhGetFormattedCounterArrayW(counter, 0x00000400, ctypes.byref(size), ctypes.byref(count), buf)
            if status != 0x800007D2:
                break
        if status:
            return None
        items = ctypes.cast(buf, ctypes.POINTER(CounterItem))
        rows = []
        for i in range(count.value):
            item = items[i]
            match = re.match(r'^pid_(\d+)_luid_0x([0-9a-f]+)_0x([0-9a-f]+)_phys_\d+(?:#\d+)?$', item.name or '', re.I)
            if match and item.value.CStatus in (0, 1) and item.value.largeValue > 0:
                rows.append((int(match[1]), (int(match[2], 16), int(match[3], 16)), item.value.largeValue))
        return rows
    finally:
        pdh.PdhCloseQuery(query)


def process_name(pid):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return f'PID {pid}'
    try:
        size = wintypes.DWORD(32768)
        path = ctypes.create_unicode_buffer(size.value)
        if kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)):
            return os.path.basename(path.value)
        return f'PID {pid}'
    finally:
        kernel.CloseHandle(handle)


def get_process_memory(gpu_name):
    """Return rows for one identifiable NVIDIA adapter, or None if unavailable."""
    try:
        adapter = select_adapter(nvidia_adapters(), gpu_name)
        if adapter is None:
            return None
        counters = process_counters()
        if counters is None:
            return None
        processes = {}
        for pid, luid, dedicated in counters:
            if luid == adapter:
                processes[pid] = processes.get(pid, 0) + dedicated
        return [(pid, process_name(pid), used) for pid, used in
                sorted(processes.items(), key=lambda item: (-item[1], item[0]))]
    except (OSError, AttributeError, ValueError):
        return None
