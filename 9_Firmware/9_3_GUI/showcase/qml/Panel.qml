// Chamfered industrial panel frame with title tab, bracket accents and source tag.
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property string title: ""
    property string code: ""
    property string source: ""
    property color accent: theme.cyan
    property int cut: 18
    property bool hazard: false
    default property alias content: inner.data
    property alias inner: inner

    Shape {
        anchors.fill: parent
        ShapePath {
            strokeColor: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.35)
            strokeWidth: 1.2
            fillGradient: LinearGradient {
                x1: 0; y1: 0; x2: 0; y2: root.height
                GradientStop { position: 0.0; color: Qt.rgba(0.05, 0.09, 0.115, 0.92) }
                GradientStop { position: 1.0; color: Qt.rgba(0.03, 0.055, 0.07, 0.92) }
            }
            startX: root.cut; startY: 0
            PathLine { x: root.width; y: 0 }
            PathLine { x: root.width; y: root.height - root.cut }
            PathLine { x: root.width - root.cut; y: root.height }
            PathLine { x: 0; y: root.height }
            PathLine { x: 0; y: root.cut }
            PathLine { x: root.cut; y: 0 }
        }
        // top-left bracket
        ShapePath {
            strokeColor: root.accent
            strokeWidth: 2.5
            fillColor: "transparent"
            joinStyle: ShapePath.MiterJoin
            startX: 0; startY: root.cut + 34
            PathLine { x: 0; y: root.cut }
            PathLine { x: root.cut; y: 0 }
            PathLine { x: root.cut + 70; y: 0 }
        }
        // bottom-right bracket
        ShapePath {
            strokeColor: root.accent
            strokeWidth: 2.5
            fillColor: "transparent"
            joinStyle: ShapePath.MiterJoin
            startX: root.width; startY: root.height - root.cut - 34
            PathLine { x: root.width; y: root.height - root.cut }
            PathLine { x: root.width - root.cut; y: root.height }
            PathLine { x: root.width - root.cut - 70; y: root.height }
        }
    }

    // title bar underline with tick marks
    Rectangle {
        x: root.cut + 4; y: 30
        width: root.width - root.cut - 18; height: 1
        color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.22)
    }
    Repeater {
        model: 6
        Rectangle {
            x: root.width - 20 - index * 7; y: 12
            width: 3; height: 10
            color: index < 2 ? root.accent : Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.3)
        }
    }

    Row {
        x: root.cut + 8; y: 7
        spacing: 10
        Rectangle {
            width: 7; height: 7; rotation: 45
            anchors.verticalCenter: parent.verticalCenter
            color: root.hazard ? theme.hazard : root.accent
        }
        Text {
            visible: root.code !== ""
            text: root.code
            color: theme.textDim
            font.family: theme.mono; font.pixelSize: 13
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            text: root.title
            color: theme.textBright
            font.family: theme.mono; font.pixelSize: 15; font.bold: true; font.letterSpacing: 2.5
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    Text {
        visible: root.source !== ""
        anchors.right: parent.right; anchors.rightMargin: root.cut + 78
        anchors.bottom: parent.bottom; anchors.bottomMargin: 4
        text: "SRC ▸ " + root.source
        color: theme.textDim
        font.family: theme.mono; font.pixelSize: 11; font.letterSpacing: 1
    }

    Item {
        id: inner
        anchors.fill: parent
        anchors.leftMargin: 14; anchors.rightMargin: 14
        anchors.topMargin: 40
        anchors.bottomMargin: root.source !== "" ? 24 : 14
    }
}
