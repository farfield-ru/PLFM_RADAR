// Offline vector tactical map: lat/lon graticule, coverage circle, velocity-coloured
// tracks with trails (same colour code and trail length as v7/map_widget.py).
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property var trackModel
    property var trails: radar.tracks
    property int selectedId: radar.selectedId
    readonly property real side: Math.min(width, height)
    readonly property real ox: (width - side) / 2
    readonly property real oy: (height - side) / 2
    readonly property real covR: radar.coverage / (2 * radar.mapHalfWidth) * side

    function mx(u) { return ox + u * side; }
    function my(v) { return oy + v * side; }

    Rectangle {
        x: root.ox; y: root.oy; width: root.side; height: root.side
        color: "#050c10"
        border.color: theme.gridHi; border.width: 1
    }

    // terrain-ish contour rings (pure decoration, dashed)
    Shape {
        anchors.fill: parent
        ShapePath {
            strokeColor: Qt.rgba(0.22, 0.91, 1.0, 0.05); strokeWidth: 1; fillColor: "transparent"
            strokeStyle: ShapePath.DashLine; dashPattern: [4, 6]
            PathAngleArc { centerX: root.mx(0.5); centerY: root.my(0.5); radiusX: root.covR * 0.33; radiusY: radiusX; startAngle: 0; sweepAngle: 360; moveToStart: true }
            PathAngleArc { centerX: root.mx(0.5); centerY: root.my(0.5); radiusX: root.covR * 0.66; radiusY: radiusX; startAngle: 0; sweepAngle: 360; moveToStart: true }
        }
    }

    // graticule
    Repeater {
        model: radar.graticule
        Item {
            Rectangle {
                x: modelData.v ? root.mx(modelData.pos) : root.ox
                y: modelData.v ? root.oy : root.my(modelData.pos)
                width: modelData.v ? 1 : root.side
                height: modelData.v ? root.side : 1
                color: theme.grid
            }
            Text {
                x: modelData.v ? root.mx(modelData.pos) + 4 : root.ox + 4
                y: modelData.v ? root.oy + root.side - 18 : root.my(modelData.pos) - 16
                text: modelData.label
                color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
            }
        }
    }

    // coverage circle
    Shape {
        anchors.fill: parent
        ShapePath {
            strokeColor: "#FF5252"; strokeWidth: 1.6
            fillColor: Qt.rgba(1, 0.32, 0.32, 0.06)
            PathAngleArc { centerX: root.mx(0.5); centerY: root.my(0.5); radiusX: root.covR; radiusY: radiusX; startAngle: 0; sweepAngle: 360 }
        }
    }
    Text {
        x: root.mx(0.5) + root.covR * 0.7071 + 6; y: root.my(0.5) - root.covR * 0.7071 - 18
        text: "COVERAGE " + (radar.coverage / 1000).toFixed(2) + " km"
        color: "#FF8A80"; font.family: theme.mono; font.pixelSize: 12
    }

    // trails
    Repeater {
        model: root.trails
        Shape {
            anchors.fill: parent
            property var pts: {
                var out = [];
                var tr = modelData.mtrail;
                for (var i = 0; i < tr.length; ++i)
                    out.push(Qt.point(root.mx(tr[i].x), root.my(tr[i].y)));
                return out;
            }
            ShapePath {
                strokeColor: modelData.color; strokeWidth: 2; fillColor: "transparent"
                joinStyle: ShapePath.RoundJoin; capStyle: ShapePath.RoundCap
                PathPolyline { path: pts }
            }
        }
    }

    // radar site
    Item {
        x: root.mx(0.5); y: root.my(0.5)
        Rectangle { x: -12; y: -12; width: 24; height: 24; radius: 12; color: "#FF5252"; border.color: "white"; border.width: 2 }
        Rectangle {
            x: -24; y: -24; width: 48; height: 48; radius: 24
            color: "transparent"; border.color: "#FF5252"; border.width: 1
            SequentialAnimation on scale {
                loops: Animation.Infinite
                NumberAnimation { from: 0.6; to: 1.6; duration: 1800; easing.type: Easing.OutCubic }
            }
            SequentialAnimation on opacity {
                loops: Animation.Infinite
                NumberAnimation { from: 0.9; to: 0.0; duration: 1800 }
            }
        }
        Text { x: 16; y: 8; text: "AERIS-10"; color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; font.bold: true }
    }

    // targets
    Repeater {
        model: root.trackModel
        Item {
            id: tgt
            property bool sel: model.tid === root.selectedId
            x: root.mx(model.mx); y: root.my(model.my)
            Behavior on x { NumberAnimation { duration: 480 } }
            Behavior on y { NumberAnimation { duration: 480 } }
            property real rad: Math.max(5, Math.min(12, 5 + model.snr / 5))
            Rectangle {
                x: -tgt.rad; y: -tgt.rad; width: 2 * tgt.rad; height: width; radius: tgt.rad
                color: model.color; opacity: 0.85
                border.color: tgt.sel ? theme.amber : "white"; border.width: tgt.sel ? 3 : 1
            }
            Text {
                x: tgt.rad + 4; y: -tgt.rad - 4
                text: "#" + model.tid + " " + model.cls.toUpperCase()
                color: tgt.sel ? theme.amber : theme.text
                font.family: theme.mono; font.pixelSize: 11; font.bold: tgt.sel
            }
            MouseArea {
                x: -16; y: -16; width: 32; height: 32
                onClicked: radar.selectTrack(model.tid)
            }
        }
    }

    // north arrow + scale bar
    Item {
        x: root.ox + root.side - 54; y: root.oy + 18
        Shape {
            ShapePath {
                strokeColor: theme.amber; fillColor: theme.amber; strokeWidth: 1
                startX: 16; startY: 0
                PathLine { x: 26; y: 30 }
                PathLine { x: 16; y: 24 }
                PathLine { x: 6; y: 30 }
                PathLine { x: 16; y: 0 }
            }
        }
        Text { x: 11; y: 32; text: "N"; color: theme.amber; font.family: theme.mono; font.pixelSize: 14; font.bold: true }
    }
    Item {
        readonly property real px500: 500 / (2 * radar.mapHalfWidth) * root.side
        x: root.ox + 20; y: root.oy + root.side - 44
        Rectangle { width: parent.px500; height: 4; color: theme.textBright }
        Rectangle { width: parent.px500 / 2; height: 4; color: theme.bg; border.color: theme.textBright; border.width: 1 }
        Text { y: 8; text: "0"; color: theme.text; font.family: theme.mono; font.pixelSize: 11 }
        Text { x: parent.px500 - width; y: 8; text: "500 m"; color: theme.text; font.family: theme.mono; font.pixelSize: 11 }
    }
}
