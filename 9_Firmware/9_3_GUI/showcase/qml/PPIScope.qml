// Classic rotating-sweep PPI scope.
//   * raster video (phosphor persistence) = texture rendered by showcase/ppi.py
//   * bezel, range rings, bearing ticks, sweep wedge, track symbols = GPU vector
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property var trackModel            // ListModel synced in Main.qml (stable delegates)
    property var trails: radar.tracks  // plain list (trails only)
    property int selectedId: radar.selectedId
    property bool labels: true
    property real sweep: 0

    readonly property real side: Math.min(width, height)
    readonly property real bezel: 40
    readonly property real radius: side / 2 - bezel
    readonly property real cx: width / 2
    readonly property real cy: height / 2

    FrameAnimation {
        running: root.visible
        onTriggered: root.sweep = radar.sweepNow()
    }

    // ---- bezel ---------------------------------------------------------
    Shape {
        anchors.fill: parent
        ShapePath {
            strokeColor: theme.gridHi; strokeWidth: 1.5
            fillGradient: RadialGradient {
                centerX: root.cx; centerY: root.cy; centerRadius: root.radius + root.bezel
                focalX: root.cx; focalY: root.cy
                GradientStop { position: 0.0; color: "#03100a" }
                GradientStop { position: 0.93; color: "#020a07" }
                GradientStop { position: 1.0; color: "#0c1a1e" }
            }
            PathAngleArc {
                centerX: root.cx; centerY: root.cy
                radiusX: root.radius + root.bezel - 4; radiusY: radiusX
                startAngle: 0; sweepAngle: 360
            }
        }
        ShapePath {
            strokeColor: theme.cyanDim; strokeWidth: 2; fillColor: "transparent"
            PathAngleArc {
                centerX: root.cx; centerY: root.cy
                radiusX: root.radius + 2; radiusY: radiusX
                startAngle: 0; sweepAngle: 360
            }
        }
    }

    // ---- raster radar video ------------------------------------------
    Image {
        x: root.cx - root.radius; y: root.cy - root.radius
        width: 2 * root.radius; height: width
        source: "image://live/ppi/" + radar.ppiRev
        cache: false
        smooth: true
        mipmap: false
    }

    // ---- range rings + crosshair -------------------------------------
    Shape {
        anchors.fill: parent
        ShapePath {
            strokeColor: Qt.rgba(0.30, 1.0, 0.6, 0.22); strokeWidth: 1; fillColor: "transparent"
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.radius * 0.25; radiusY: radiusX; startAngle: 0; sweepAngle: 360; moveToStart: true }
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.radius * 0.50; radiusY: radiusX; startAngle: 0; sweepAngle: 360; moveToStart: true }
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.radius * 0.75; radiusY: radiusX; startAngle: 0; sweepAngle: 360; moveToStart: true }
            PathMove { x: root.cx - root.radius; y: root.cy }
            PathLine { x: root.cx + root.radius; y: root.cy }
            PathMove { x: root.cx; y: root.cy - root.radius }
            PathLine { x: root.cx; y: root.cy + root.radius }
        }
        ShapePath {
            strokeColor: Qt.rgba(0.30, 1.0, 0.6, 0.10); strokeWidth: 1; fillColor: "transparent"
            strokeStyle: ShapePath.DashLine; dashPattern: [2, 6]
            PathMove { x: root.cx - root.radius * 0.7071; y: root.cy - root.radius * 0.7071 }
            PathLine { x: root.cx + root.radius * 0.7071; y: root.cy + root.radius * 0.7071 }
            PathMove { x: root.cx + root.radius * 0.7071; y: root.cy - root.radius * 0.7071 }
            PathLine { x: root.cx - root.radius * 0.7071; y: root.cy + root.radius * 0.7071 }
        }
    }
    Repeater {
        model: 4
        Text {
            x: root.cx + 6
            y: root.cy - root.radius * (index + 1) / 4 + 2
            text: Math.round(radar.maxRange * (index + 1) / 4) + " m"
            color: Qt.rgba(0.30, 1.0, 0.6, 0.55)
            font.family: theme.mono; font.pixelSize: 12
        }
    }

    // ---- bearing ticks + labels --------------------------------------
    Repeater {
        model: 72
        Item {
            x: root.cx; y: root.cy
            rotation: index * 5
            Rectangle {
                x: -width / 2
                y: -root.radius - height - 3
                width: index % 6 === 0 ? 2 : 1
                height: index % 6 === 0 ? 14 : (index % 2 === 0 ? 8 : 5)
                color: index % 6 === 0 ? theme.cyan : theme.cyanDim
            }
        }
    }
    Repeater {
        model: 12
        Text {
            property real a: index * 30 * Math.PI / 180
            property real rr: root.radius + 28
            x: root.cx + rr * Math.sin(a) - width / 2
            y: root.cy - rr * Math.cos(a) - height / 2
            text: index === 0 ? "N" : (index * 30).toString().padStart(3, "0")
            color: index === 0 ? theme.amber : theme.text
            font.family: theme.mono; font.pixelSize: 13; font.bold: index === 0
        }
    }

    // ---- sweep: conical-gradient wedge + beam line (pure transform) -----
    Item {
        x: root.cx; y: root.cy
        width: 0; height: 0
        rotation: root.sweep
        Shape {
            x: -root.radius; y: -root.radius
            width: 2 * root.radius; height: width
            ShapePath {
                strokeColor: "transparent"
                // Qt conical gradients run counter-clockwise from 'angle' (0 = east).
                // 90 = north = beam direction; the fading tail trails anticlockwise.
                fillGradient: ConicalGradient {
                    centerX: root.radius; centerY: root.radius
                    angle: 90
                    GradientStop { position: 0.000; color: Qt.rgba(0.30, 1.0, 0.6, 0.42) }
                    GradientStop { position: 0.035; color: Qt.rgba(0.30, 1.0, 0.6, 0.16) }
                    GradientStop { position: 0.120; color: Qt.rgba(0.30, 1.0, 0.6, 0.0) }
                    GradientStop { position: 1.000; color: Qt.rgba(0.30, 1.0, 0.6, 0.0) }
                }
                PathAngleArc {
                    centerX: root.radius; centerY: root.radius
                    radiusX: root.radius; radiusY: root.radius
                    startAngle: 0; sweepAngle: 360
                }
            }
        }
        Rectangle {
            x: -1.5; y: -root.radius
            width: 3; height: root.radius
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#e8fff0" }
                GradientStop { position: 1.0; color: Qt.rgba(0.30, 1.0, 0.6, 0.2) }
            }
        }
    }

    // ---- track trails (vector polylines) -----------------------------
    Repeater {
        model: root.trails
        Shape {
            anchors.fill: parent
            property var pts: {
                var out = [];
                var tr = modelData.ptrail;
                for (var i = 0; i < tr.length; ++i)
                    out.push(Qt.point(root.cx + (tr[i].x - 0.5) * 2 * root.radius,
                                      root.cy + (tr[i].y - 0.5) * 2 * root.radius));
                return out;
            }
            ShapePath {
                strokeColor: Qt.rgba(1, 0.70, 0.25, 0.45); strokeWidth: 1.4; fillColor: "transparent"
                strokeStyle: ShapePath.DashLine; dashPattern: [1, 3]
                PathPolyline { path: pts }
            }
        }
    }

    // ---- track symbols (stable delegates -> animated motion) ---------
    Repeater {
        model: root.trackModel
        Item {
            id: sym
            property bool sel: model.tid === root.selectedId
            x: root.cx + (model.px - 0.5) * 2 * root.radius
            y: root.cy + (model.py - 0.5) * 2 * root.radius
            Behavior on x { NumberAnimation { duration: 480 } }
            Behavior on y { NumberAnimation { duration: 480 } }

            // velocity leader: radial, length proportional to |v|, toward radar if approaching
            Rectangle {
                width: 1.5
                height: Math.min(48, Math.abs(model.velocity) * 0.5)
                x: -0.75; y: 0
                color: model.color
                transformOrigin: Item.Top
                rotation: model.azimuth + (model.velocity > 0 ? 0 : 180)
            }
            Rectangle {
                x: -7; y: -7; width: 14; height: 14
                color: "transparent"
                border.color: sym.sel ? theme.amber : theme.textBright
                border.width: sym.sel ? 2 : 1.2
                rotation: 45
            }
            Rectangle {
                visible: sym.sel
                x: -16; y: -16; width: 32; height: 32; radius: 16
                color: "transparent"; border.color: theme.amber; border.width: 1
                SequentialAnimation on opacity {
                    loops: Animation.Infinite; running: sym.sel
                    NumberAnimation { from: 1; to: 0.2; duration: 700 }
                    NumberAnimation { from: 0.2; to: 1; duration: 700 }
                }
            }
            Text {
                visible: root.labels
                x: 12; y: -20
                text: "T" + model.tid.toString().padStart(2, "0")
                color: sym.sel ? theme.amber : theme.textBright
                font.family: theme.mono; font.pixelSize: 12; font.bold: true
            }
            Text {
                visible: root.labels
                x: 12; y: -6
                text: Math.round(model.range) + "m " + (model.velocity >= 0 ? "+" : "") + model.velocity.toFixed(0)
                color: theme.textDim
                font.family: theme.mono; font.pixelSize: 10
            }
            MouseArea {
                x: -14; y: -14; width: 28; height: 28
                onClicked: radar.selectTrack(model.tid)
            }
        }
    }

    // own-ship marker
    Rectangle {
        x: root.cx - 4; y: root.cy - 4; width: 8; height: 8; radius: 4
        color: theme.amber
    }

    // readout
    Text {
        x: root.cx - root.side / 2 + 8; y: root.cy - root.side / 2 + 4
        text: "BRG " + root.sweep.toFixed(1).padStart(5, "0") + "°"
        color: theme.green; font.family: theme.mono; font.pixelSize: 14; font.bold: true
    }
    Text {
        x: root.cx + root.side / 2 - width - 8; y: root.cy - root.side / 2 + 4
        text: "RNG " + Math.round(radar.maxRange) + " m"
        color: theme.green; font.family: theme.mono; font.pixelSize: 14; font.bold: true
    }
    Text {
        x: root.cx - root.side / 2 + 8; y: root.cy + root.side / 2 - height - 4
        text: "TRK " + (root.trackModel ? root.trackModel.count : 0)
        color: theme.text; font.family: theme.mono; font.pixelSize: 13
    }
    Text {
        x: root.cx + root.side / 2 - width - 8; y: root.cy + root.side / 2 - height - 4
        text: "ROT " + radar.sweepPeriod.toFixed(1) + " s"
        color: theme.text; font.family: theme.mono; font.pixelSize: 13
    }
}
