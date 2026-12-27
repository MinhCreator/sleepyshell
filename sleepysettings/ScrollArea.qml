import QtQuick

// A part of the window that scrolls only when it gets less height than its content asks for: the tabs
// column and the page area in a short window. With room enough it is a plain Item: no clip, no mark.
Item {
    id: area
    default property alias content: flick.flickableData
    property alias contentHeight: flick.contentHeight
    property alias contentY: flick.contentY
    property color markColor: "transparent"
    readonly property bool scrolls: flick.contentHeight > flick.height

    // bring `item`, something inside, into view
    function show(item) {
        if (!item)
            return;
        const y = item.mapToItem(flick.contentItem, 0, 0).y;
        const lowest = Math.min(y, Math.max(flick.contentY, y + item.height - flick.height));
        flick.contentY = Math.max(0, Math.min(lowest, flick.contentHeight - flick.height));
    }

    Flickable {
        id: flick
        anchors.fill: parent
        contentWidth: width
        // only while scrolling: a clip would cut the cards' shadows
        clip: area.scrolls
        interactive: area.scrolls
        // wheel and touch scroll; a mouse drag stays with the sliders and the reorder grips
        acceptedButtons: Qt.NoButton
        boundsBehavior: Flickable.StopAtBounds
    }

    // scroll position, shown only when the content is taller than the view
    Rectangle {
        objectName: "scrollMark"
        visible: area.scrolls
        anchors.right: parent.right
        y: flick.visibleArea.yPosition * flick.height
        width: 3
        height: Math.max(20, flick.visibleArea.heightRatio * flick.height)
        radius: width / 2
        color: area.markColor
    }
}
