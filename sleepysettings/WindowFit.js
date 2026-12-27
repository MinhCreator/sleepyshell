.pragma library

// The settings window's height on its screen: what the pages want, never more than fits. All in logical
// pixels. An unknown screen (0: the window has none yet) leaves the wanted height.
function height(wanted, screenHeight, reserve) {
    return screenHeight > 0 ? Math.min(wanted, screenHeight - reserve) : wanted;
}
