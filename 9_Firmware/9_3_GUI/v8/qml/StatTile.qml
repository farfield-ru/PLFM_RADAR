// Compact KPI / status tile.  level: "ok" | "warn" | "bad" | "idle"
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property string label: ""
    property string value: ""
    property string unit: ""
    property string level: "ok"
    property bool big: true
    readonly property color tint: level === "bad" ? theme.red
                                 : level === "warn" ? theme.amber
                                 : level === "idle" ? theme.steel : theme.cyan
    implicitWidth: 180; implicitHeight: big ? 78 : 52

    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(root.tint.r, root.tint.g, root.tint.b, 0.06)
        border.color: Qt.rgba(root.tint.r, root.tint.g, root.tint.b, 0.45); border.width: 1
    }
    Rectangle { width: 3; height: parent.height; color: root.tint }

    // hazard stripes for idle / no-hardware states
    Item {
        anchors.fill: parent
        clip: true
        visible: root.level === "idle" || root.level === "bad"
        opacity: 0.10
        Repeater {
            model: Math.ceil(root.width / 14) + 6
            Rectangle {
                x: index * 14 - root.height; y: -10
                width: 6; height: root.height * 2
                rotation: 35
                antialiasing: true
                color: root.level === "bad" ? theme.red : theme.hazard
            }
        }
    }

    Text {
        x: 12; y: 6
        text: root.label
        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11; font.letterSpacing: 1.5
    }
    Row {
        x: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: root.big ? 8 : 5
        spacing: 6
        Text {
            text: root.value
            color: root.level === "ok" ? theme.textBright : root.tint
            font.family: theme.mono; font.pixelSize: root.big ? 30 : 18; font.bold: true
        }
        Text {
            text: root.unit
            anchors.baseline: parent.children[0].baseline
            color: theme.steel; font.family: theme.mono; font.pixelSize: 13
        }
    }
}
