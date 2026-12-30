.pragma library

// Why scripts/theme.py failed, in plain words: its exit codes (EXIT_* there), for the Theme tab and the Bar (ThemeRun.qml).
function text(code) {
    switch (code) {
    case 3:
        return "There are no pictures in your wallpaper folder. Add some, or choose another folder in the Theme tab.";
    case 4:
        return "There is no wallpaper on screen to take the colours from. Pick a wallpaper first.";
    case 5:
        return "The wallpaper picture is gone or can't be read. Pick another one.";
    case 6:
        return "An animated WebP can't be the wallpaper. Pick a still picture.";
    case 7:
        return "The colours weren't made: matugen ended with an error. A mistake in your matugen settings is a likely cause.";
    case 9:
        return "The wallpaper and theme weren't changed: your settings file has a mistake. Fix the file, then try again.";
    case 10:
        return "The theme's colours weren't written: a file they go through can't be used, such as a template of your matugen settings or the colours file in Config.";
    case 11:
        return "The colours were changed, but the wallpaper wasn't: the wallpaper program gave an error or no answer. Check that it is running.";
    case 124:
        return "The colours weren't made: matugen didn't answer in time.";
    }
    return "Changing the wallpaper or theme ended with an error (exit " + code + ").";
}
