// Polar antenna-pattern plot (upper half-plane, boresight up), dB radial scale.
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property var seriesA: []        // normalised (dB - floor) / -floor, theta -90..+90
    property var seriesB: []
    property color colorA: theme.cyan
    property color colorB: theme.amber
    property real floorDb: -40
    property real steerDeg: 0

    readonly property real r: Math.max(10, Math.min(width / 2 - 40, height - 70))
    readonly property real cx: width / 2
    readonly property real cy: Math.min(height - 40, (height + r) / 2 + 10)

    function polar(vals) {
        var out = [];
        var n = vals.length;
        for (var i = 0; i < n; ++i) {
            var th = (-90 + 180 * i / (n - 1)) * Math.PI / 180;
            var rr = Math.max(0, Math.min(1, vals[i])) * root.r;
            out.push(Qt.point(root.cx + rr * Math.sin(th), root.cy - rr * Math.cos(th)));
        }
        return out;
    }

    // dB rings + radials
    Shape {
        preferredRendererType: Shape.CurveRenderer
        anchors.fill: parent
        ShapePath {
            strokeColor: theme.grid; strokeWidth: 1; fillColor: "transparent"
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.r * 0.25; radiusY: radiusX; startAngle: 180; sweepAngle: 180; moveToStart: true }
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.r * 0.50; radiusY: radiusX; startAngle: 180; sweepAngle: 180; moveToStart: true }
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.r * 0.75; radiusY: radiusX; startAngle: 180; sweepAngle: 180; moveToStart: true }
        }
        ShapePath {
            strokeColor: theme.gridHi; strokeWidth: 1.5; fillColor: "transparent"
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.r; radiusY: radiusX; startAngle: 180; sweepAngle: 180 }
            PathLine { x: root.cx - root.r; y: root.cy }
        }
    }
    Repeater {
        model: 13
        Item {
            x: root.cx; y: root.cy
            rotation: -90 + index * 15
            Rectangle { x: -0.5; y: -root.r; width: 1; height: root.r; antialiasing: true; color: index % 2 === 0 ? theme.grid : Qt.rgba(0.07, 0.19, 0.23, 0.5) }
        }
    }
    Repeater {
        model: 7
        Text {
            property real a: (-90 + index * 30) * Math.PI / 180
            x: root.cx + (root.r + 22) * Math.sin(a) - width / 2
            y: root.cy - (root.r + 22) * Math.cos(a) - height / 2
            text: (-90 + index * 30) + "°"
            color: theme.textDim; font.family: theme.mono; font.pixelSize: 12
        }
    }
    Repeater {
        model: 4
        Text {
            x: root.cx + 4
            y: root.cy - root.r * (index + 1) / 4 - 16
            text: qsTr("%1 dB").arg((root.floorDb * (1 - (index + 1) / 4)).toFixed(0))
            color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
        }
    }

    // steering direction
    Item {
        x: root.cx; y: root.cy
        rotation: root.steerDeg
        Rectangle {
            x: -0.75; y: -root.r - 6; width: 1.5; height: root.r + 6
            antialiasing: true
            gradient: Gradient {
                GradientStop { position: 0.0; color: theme.green }
                GradientStop { position: 1.0; color: "transparent" }
            }
        }
    }

    Shape {
        preferredRendererType: Shape.CurveRenderer
        anchors.fill: parent
        ShapePath {
            strokeColor: Qt.rgba(root.colorB.r, root.colorB.g, root.colorB.b, 0.9); strokeWidth: 1.6
            fillColor: Qt.rgba(root.colorB.r, root.colorB.g, root.colorB.b, 0.06)
            PathPolyline { path: root.polar(root.seriesB) }
        }
        ShapePath {
            strokeColor: Qt.rgba(root.colorA.r, root.colorA.g, root.colorA.b, 0.18); strokeWidth: 8
            fillColor: "transparent"; joinStyle: ShapePath.RoundJoin
            PathPolyline { path: root.polar(root.seriesA) }
        }
        ShapePath {
            strokeColor: root.colorA; strokeWidth: 2
            fillColor: Qt.rgba(root.colorA.r, root.colorA.g, root.colorA.b, 0.10)
            joinStyle: ShapePath.RoundJoin
            PathPolyline { path: root.polar(root.seriesA) }
        }
    }
}
