// Chamfered industrial panel: title tab, bracket accents, optional header tools and source tag.
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property string title: ""
    property string code: ""
    property string source: ""
    property color accent: theme.cyan
    property int cut: 14
    property bool hazard: false
    property int padding: 12
    property bool clipContent: false
    default property alias content: inner.data
    property alias tools: toolRow.data
    property alias inner: inner
    implicitWidth: 300
    implicitHeight: 200

    Shape {
        preferredRendererType: Shape.CurveRenderer
        anchors.fill: parent
        ShapePath {
            strokeColor: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.35)
            strokeWidth: 1
            fillGradient: LinearGradient {
                x1: 0; y1: 0; x2: 0; y2: root.height
                GradientStop { position: 0.0; color: Qt.rgba(0.05, 0.09, 0.115, 0.94) }
                GradientStop { position: 1.0; color: Qt.rgba(0.03, 0.055, 0.07, 0.94) }
            }
            startX: root.cut; startY: 0
            PathLine { x: root.width; y: 0 }
            PathLine { x: root.width; y: root.height - root.cut }
            PathLine { x: root.width - root.cut; y: root.height }
            PathLine { x: 0; y: root.height }
            PathLine { x: 0; y: root.cut }
            PathLine { x: root.cut; y: 0 }
        }
        ShapePath {
            strokeColor: root.hazard ? theme.hazard : root.accent
            strokeWidth: 2
            fillColor: "transparent"
            joinStyle: ShapePath.MiterJoin
            startX: 0; startY: root.cut + 26
            PathLine { x: 0; y: root.cut }
            PathLine { x: root.cut; y: 0 }
            PathLine { x: root.cut + 56; y: 0 }
        }
        ShapePath {
            strokeColor: root.accent
            strokeWidth: 2
            fillColor: "transparent"
            joinStyle: ShapePath.MiterJoin
            startX: root.width; startY: root.height - root.cut - 26
            PathLine { x: root.width; y: root.height - root.cut }
            PathLine { x: root.width - root.cut; y: root.height }
            PathLine { x: root.width - root.cut - 56; y: root.height }
        }
    }

    // header underline + tick marks
    Rectangle {
        x: root.cut + 4; y: 34
        width: root.width - root.cut - 12; height: 1
        color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.22)
    }
    Repeater {
        model: 4
        Rectangle {
            x: root.width - 14 - index * 6; y: 12
            width: 2; height: 10
            color: index < 2 ? root.accent : Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.3)
        }
    }

    Row {
        id: titleRow
        x: root.cut + 6; y: 0; height: 34
        spacing: 9
        Rectangle {
            width: 7; height: 7; rotation: 45; antialiasing: true
            anchors.verticalCenter: parent.verticalCenter
            color: root.hazard ? theme.hazard : root.accent
        }
        Text {
            visible: root.code !== ""
            text: root.code
            color: theme.textDim
            font.family: theme.mono; font.pixelSize: 11
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            id: titleText
            text: root.title
            color: theme.textBright
            font.family: theme.mono; font.pixelSize: 13; font.bold: true; font.letterSpacing: 2
            anchors.verticalCenter: parent.verticalCenter
            elide: Text.ElideRight
            // leave room for the header tools (translated titles can be much longer)
            width: Math.max(40, Math.min(implicitWidth, toolRow.x - titleRow.x - x - 12))
        }
    }

    Row {
        id: toolRow
        anchors.right: parent.right; anchors.rightMargin: 40
        y: 4; height: 26
        spacing: 6
    }

    Text {
        visible: root.source !== ""
        anchors.right: parent.right; anchors.rightMargin: root.cut + 64
        anchors.left: parent.left; anchors.leftMargin: root.cut + 6
        horizontalAlignment: Text.AlignRight
        anchors.bottom: parent.bottom; anchors.bottomMargin: 3
        text: qsTr("SRC ▸ %1").arg(root.source)
        elide: Text.ElideLeft
        color: theme.textDim
        font.family: theme.mono; font.pixelSize: 10; font.letterSpacing: 1
    }

    Item {
        id: inner
        clip: root.clipContent
        anchors.fill: parent
        anchors.leftMargin: root.padding; anchors.rightMargin: root.padding
        anchors.topMargin: 42
        anchors.bottomMargin: root.source !== "" ? 18 : root.padding
    }
}
