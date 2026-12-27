.pragma library

// The glyph of a Bluetooth device from its BlueZ icon name (headset, mouse, phone ...), the plain
// Bluetooth glyph when the kind is unknown. One copy for the control centre's list and the bar's menu.
function of(device) {
    const i = (device && device.icon) || "";
    if (i.includes("headset") || i.includes("headphone"))
        return 0xF02CB;
    if (i.includes("mouse"))
        return 0xF037D;
    if (i.includes("keyboard"))
        return 0xF030C;
    if (i.includes("phone"))
        return 0xF011C;
    if (i.includes("audio") || i.includes("speaker"))
        return 0xF04C3;
    if (i.includes("gaming") || i.includes("joystick"))
        return 0xF0297;
    return 0xF00AF;
}
