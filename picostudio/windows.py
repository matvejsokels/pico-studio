"""Finds the Pico on Windows. On Linux, device.py does this through udisks."""
import ctypes
import uuid
from ctypes import wintypes

REMOVABLE = 2
NO_POPUPS = 0x8001                      # don't ask for a disk when a card reader is empty
PRESENT_IN = 0x101                      # devices that are plugged in, of one kind
CIRCUITPYTHON = "USB\\VID_239A&PID_"    # what CircuitPython calls itself on USB


class _PropertyKey(ctypes.Structure):
    _fields_ = [("group", ctypes.c_ubyte * 16), ("number", wintypes.ULONG)]


# DEVPKEY_Device_LastArrivalDate
LAST_ARRIVAL = _PropertyKey(
    (ctypes.c_ubyte * 16)(*uuid.UUID("83da6326-97a6-4088-9453-a1923f573b29").bytes_le), 102)


def drive(label):
    """The drive with this name, such as "E:\\\\", or None."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.SetThreadErrorMode(NO_POPUPS, None)
    letters = kernel32.GetLogicalDrives()
    for i in range(2, 26):              # A and B are for floppy disks
        root = f"{chr(65 + i)}:\\"
        if letters >> i & 1 and kernel32.GetDriveTypeW(root) == REMOVABLE:
            name = ctypes.create_unicode_buffer(261)
            if kernel32.GetVolumeInformationW(root, name, len(name), None, None, None, None, 0) \
                    and name.value.upper() == label:
                return root
    return None


def _arrival(cfgmgr32, ident):
    node, kind, when = wintypes.DWORD(), wintypes.ULONG(), ctypes.c_ulonglong()
    size = wintypes.ULONG(ctypes.sizeof(when))
    failed = cfgmgr32.CM_Locate_DevNodeW(ctypes.byref(node), ident, 0) or \
        cfgmgr32.CM_Get_DevNode_PropertyW(node, ctypes.byref(LAST_ARRIVAL), ctypes.byref(kind),
                                          ctypes.byref(when), ctypes.byref(size), 0)
    return 0 if failed else when.value


def plugged_in(kind="USB", name=CIRCUITPYTHON):
    """When the newest CircuitPython board was plugged in, in Windows' own count; 0 if unknown."""
    cfgmgr32, size = ctypes.WinDLL("cfgmgr32"), wintypes.ULONG()
    if cfgmgr32.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), kind, PRESENT_IN):
        return 0
    idents = ctypes.create_unicode_buffer(size.value + 1)
    if cfgmgr32.CM_Get_Device_ID_ListW(kind, idents, size, PRESENT_IN):
        return 0
    return max((_arrival(cfgmgr32, ident) for ident in idents[:].split("\0")
                if ident.upper().startswith(name)), default=0)
