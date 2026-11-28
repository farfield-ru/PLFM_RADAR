// 240-degree arc gauge with segmented scale and needle (vector).
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property real value: 0         // in [minValue, maxValue]
    property real minValue: 0
    property real maxValue: 1
    property string label: ""
    property string valueText: value.toFixed(0)
    property color color: theme.cyan
    property int segments: 15
    property real warnAbove: 1e9

    readonly property real frac: Math.max(0, Math.min(1, (value - minValue) / (maxValue - minValue)))
    readonly property real r: Math.min(width, height * 1.15) / 2 - 10
    readonly property real cx: width / 2
    readonly property real cy: height * 0.56

    Behavior on value { NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }

    Shape {
        preferredRendererType: Shape.CurveRenderer
        anchors.fill: parent
        ShapePath {
            strokeColor: theme.grid; strokeWidth: 12; fillColor: "transparent"; capStyle: ShapePath.FlatCap
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.r; radiusY: root.r; startAngle: 150; sweepAngle: 240 }
        }
        ShapePath {
            strokeColor: root.value > root.warnAbove ? theme.red : root.color
            strokeWidth: 12; fillColor: "transparent"; capStyle: ShapePath.FlatCap
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.r; radiusY: root.r; startAngle: 150; sweepAngle: 240 * root.frac }
        }
        ShapePath {
            strokeColor: Qt.rgba(root.color.r, root.color.g, root.color.b, 0.35); strokeWidth: 1; fillColor: "transparent"
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.r - 16; radiusY: radiusX; startAngle: 150; sweepAngle: 240 }
        }
    }
    // segment separators
    Repeater {
        model: root.segments + 1
        Item {
            x: root.cx; y: root.cy
            rotation: -120 + index * 240 / root.segments
            Rectangle { x: -1; y: -root.r - 8; width: 2; height: 16; color: theme.bg; antialiasing: true }
            Rectangle { x: -0.5; y: -root.r + 10; width: 1; height: 5; color: theme.steel; antialiasing: true }
        }
    }
    // needle
    Item {
        x: root.cx; y: root.cy
        rotation: -120 + 240 * root.frac
        Rectangle { x: -1.5; y: -root.r + 18; width: 3; height: root.r - 18; color: theme.textBright; antialiasing: true }
    }
    Rectangle { x: root.cx - 7; y: root.cy - 7; width: 14; height: 14; radius: 7; color: theme.bg; border.color: root.color; border.width: 2 }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: root.cy + 14
        text: root.valueText
        color: theme.textBright; font.family: theme.mono; font.pixelSize: Math.max(18, root.r * 0.32); font.bold: true
    }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: root.cy + 14 + Math.max(18, root.r * 0.32) + 8
        text: root.label
        color: theme.textDim; font.family: theme.mono; font.pixelSize: 12; font.letterSpacing: 2
    }
    Text { x: root.cx - root.r * 0.87 - 4; y: root.cy + root.r * 0.5 + 6; text: root.minValue.toFixed(0); color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
    Text { x: root.cx + root.r * 0.87 - width + 4; y: root.cy + root.r * 0.5 + 6; text: root.maxValue.toFixed(0); color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
}
