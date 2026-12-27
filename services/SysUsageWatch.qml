import QtQuick

// Declared by whatever shows SysUsage's figures: while `active`, SysUsage reads. It counts itself out when it is
// destroyed (a monitor unplugged, a reload), so no viewer has to.
QtObject {
    id: watch

    property bool active: false
    property bool counted: false

    function count(on) {
        if (on === counted)
            return;
        counted = on;
        // the linter does not see that the file next to this one is a singleton
        SysUsage.watchers += on ? 1 : -1; // qmllint disable missing-property
    }

    onActiveChanged: count(active)
    Component.onCompleted: count(active)
    Component.onDestruction: count(false)
}
