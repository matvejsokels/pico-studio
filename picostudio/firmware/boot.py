# pico-studio boot 1
# Adds a mouse that can go straight to a place on the screen. Only needed by scripts with a
# "move the mouse" step. The usual keyboard, mouse and media keys stay as they are.
import usb_hid

DESCRIPTOR = bytes((
    0x05, 0x01, 0x09, 0x02, 0xA1, 0x01,     # Generic Desktop, Mouse, application
    0x85, 0x04, 0x09, 0x01, 0xA1, 0x00,     # report id 4, Pointer
    0x05, 0x09, 0x19, 0x01, 0x29, 0x03,     # three buttons
    0x15, 0x00, 0x25, 0x01, 0x95, 0x03, 0x75, 0x01, 0x81, 0x02,
    0x95, 0x01, 0x75, 0x05, 0x81, 0x03,     # padding
    0x05, 0x01, 0x09, 0x30, 0x09, 0x31,     # X and Y, 0 to 32767, absolute
    0x16, 0x00, 0x00, 0x26, 0xFF, 0x7F, 0x75, 0x10, 0x95, 0x02, 0x81, 0x02,
    0xC0, 0xC0,
))
# "Pointer" rather than "Mouse", so code.py can tell it from the ordinary mouse.
POINTER = usb_hid.Device(report_descriptor=DESCRIPTOR, usage_page=0x01, usage=0x01,
                         report_ids=(4,), in_report_lengths=(5,), out_report_lengths=(0,))
usb_hid.enable((usb_hid.Device.KEYBOARD, usb_hid.Device.MOUSE,
                usb_hid.Device.CONSUMER_CONTROL, POINTER))
print("pico-studio boot 1")
