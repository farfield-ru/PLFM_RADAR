// Classic PPI scope.
//   * raster video (phosphor persistence) = texture rendered by v8/ppi.py
//   * bezel, range rings, bearing ticks, beam, target symbols and trails = GPU vector
// Wheel = range scale, click a symbol = select, hover = range/bearing readout.
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property bool labels: prefs.ppiLabels
    property bool trails: prefs.ppiTrails
    property real zoom: prefs.ppiZoom
    property real beamAz: 0
    property real mountAz: NaN   // mechanical mount angle, extrapolated per frame
    property bool compact: false
    readonly property bool rotating: radar.scanMode === "rotate"
    readonly property real side: Math.min(width, height)
    readonly property real bezel: compact ? 30 : 40
    readonly property real radius: Math.max(10, side / 2 - bezel)
    readonly property real cx: width / 2
    readonly property real cy: height / 2
    readonly property real rangeShown: radar.maxRange / zoom
    readonly property real pxPerM: radius / rangeShown
    property real hoverR: -1
    property real hoverAz: 0

    function px(r, az) { return root.cx + r * root.pxPerM * Math.sin(az * Math.PI / 180); }
    function py(r, az) { return root.cy - r * root.pxPerM * Math.cos(az * Math.PI / 180); }
    function niceRing(range) {
        var steps = [50, 100, 200, 250, 500, 1000];
        for (var i = 0; i < steps.length; ++i)
            if (range / steps[i] <= 5) return steps[i];
        return 1000;
    }
    readonly property real ringStep: niceRing(rangeShown)

    Component.onCompleted: radar.setPpiActive(true)
    Component.onDestruction: radar.setPpiActive(false)

    FrameAnimation {
        running: root.visible
        onTriggered: {
            root.beamAz = radar.beamNow();
            root.mountAz = mount.enabled ? mount.angleNow() : NaN;
        }
    }

    // ---- bezel ---------------------------------------------------------
    Shape {
        preferredRendererType: Shape.CurveRenderer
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
        source: "image://live/ppi/" + video.ppiRev
        cache: false
        smooth: true
    }

    // ---- range rings + crosshair -------------------------------------
    Shape {
        preferredRendererType: Shape.CurveRenderer
        anchors.fill: parent
        ShapePath {
            strokeColor: Qt.rgba(0.30, 1.0, 0.6, 0.22); strokeWidth: 1; fillColor: "transparent"
            PathMultiline {
                paths: {
                    var out = [];
                    var n = Math.floor(root.rangeShown / root.ringStep);
                    for (var k = 1; k <= n; ++k) {
                        var rr = k * root.ringStep * root.pxPerM, ring = [];
                        for (var a = 0; a <= 360; a += 4)
                            ring.push(Qt.point(root.cx + rr * Math.sin(a * Math.PI / 180), root.cy - rr * Math.cos(a * Math.PI / 180)));
                        out.push(ring);
                    }
                    out.push([Qt.point(root.cx - root.radius, root.cy), Qt.point(root.cx + root.radius, root.cy)]);
                    out.push([Qt.point(root.cx, root.cy - root.radius), Qt.point(root.cx, root.cy + root.radius)]);
                    return out;
                }
            }
        }
    }
    Repeater {
        model: Math.floor(root.rangeShown / root.ringStep)
        Text {
            required property int index
            x: root.cx + 5
            y: root.cy - (index + 1) * root.ringStep * root.pxPerM + 2
            text: qsTr("%1 m").arg((index + 1) * root.ringStep)
            color: Qt.rgba(0.30, 1.0, 0.6, 0.55)
            font.family: theme.mono; font.pixelSize: 11
        }
    }

    // ---- bearing ticks + labels --------------------------------------
    Shape {
        preferredRendererType: Shape.CurveRenderer
        anchors.fill: parent
        ShapePath {
            strokeColor: theme.cyanDim; strokeWidth: 1; fillColor: "transparent"
            PathMultiline {
                paths: {
                    var out = [];
                    for (var i = 0; i < 72; ++i) {
                        if (i % 6 === 0) continue;
                        var a = i * 5 * Math.PI / 180, len = i % 2 === 0 ? 8 : 5;
                        var r0 = root.radius + 3, r1 = r0 + len;
                        out.push([Qt.point(root.cx + r0 * Math.sin(a), root.cy - r0 * Math.cos(a)),
                                  Qt.point(root.cx + r1 * Math.sin(a), root.cy - r1 * Math.cos(a))]);
                    }
                    return out;
                }
            }
        }
        ShapePath {
            strokeColor: theme.cyan; strokeWidth: 2; fillColor: "transparent"
            PathMultiline {
                paths: {
                    var out = [];
                    for (var i = 0; i < 12; ++i) {
                        var a = i * 30 * Math.PI / 180, r0 = root.radius + 3, r1 = r0 + 13;
                        out.push([Qt.point(root.cx + r0 * Math.sin(a), root.cy - r0 * Math.cos(a)),
                                  Qt.point(root.cx + r1 * Math.sin(a), root.cy - r1 * Math.cos(a))]);
                    }
                    return out;
                }
            }
        }
    }
    Repeater {
        model: 12
        Text {
            required property int index
            readonly property real a: index * 30 * Math.PI / 180
            readonly property real rr: root.radius + (root.compact ? 22 : 28)
            x: root.cx + rr * Math.sin(a) - width / 2
            y: root.cy - rr * Math.cos(a) - height / 2
            text: index === 0 ? qsTr("N") : (index * 30).toString().padStart(3, "0")
            color: index === 0 ? theme.amber : theme.text
            font.family: theme.mono; font.pixelSize: root.compact ? 11 : 13; font.bold: index === 0
        }
    }

    // ---- beam: rotating sweep wedge, or fixed boresight sector -------
    Item {
        x: root.cx; y: root.cy
        width: 0; height: 0
        rotation: root.beamAz
        Shape {
            preferredRendererType: Shape.CurveRenderer
            visible: root.rotating
            x: -root.radius; y: -root.radius
            width: 2 * root.radius; height: width
            ShapePath {
                strokeColor: "transparent"
                // Qt conical gradients run counter-clockwise from 'angle' (0 = east).
                fillGradient: ConicalGradient {
                    centerX: root.radius; centerY: root.radius
                    angle: 90
                    GradientStop { position: 0.000; color: Qt.rgba(0.30, 1.0, 0.6, 0.40) }
                    GradientStop { position: 0.035; color: Qt.rgba(0.30, 1.0, 0.6, 0.14) }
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
        Shape {
            preferredRendererType: Shape.CurveRenderer
            visible: !root.rotating
            ShapePath {
                readonly property real hw: radar.beamwidth / 2 * Math.PI / 180
                strokeColor: Qt.rgba(0.30, 1.0, 0.6, 0.35); strokeWidth: 1
                fillColor: Qt.rgba(0.30, 1.0, 0.6, 0.07)
                startX: 0; startY: 0
                PathLine { x: root.radius * Math.sin(-parent.hw); y: -root.radius * Math.cos(parent.hw) }
                PathLine { x: root.radius * Math.sin(parent.hw); y: -root.radius * Math.cos(parent.hw) }
                PathLine { x: 0; y: 0 }
            }
        }
        Rectangle {
            x: -1.25; y: -root.radius
            width: 2.5; height: root.radius
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#e8fff0" }
                GradientStop { position: 1.0; color: Qt.rgba(0.30, 1.0, 0.6, 0.2) }
            }
        }
    }

    // ---- trails (vector polylines, one Shape per target) --------------
    Repeater {
        model: root.trails ? tracks : null
        Shape {
            preferredRendererType: Shape.CurveRenderer
            required property var trail
            anchors.fill: parent
            ShapePath {
                strokeColor: Qt.rgba(1, 0.70, 0.25, 0.45); strokeWidth: 1.4; fillColor: "transparent"
                strokeStyle: ShapePath.DashLine; dashPattern: [1, 3]
                PathPolyline {
                    path: {
                        var out = [];
                        for (var i = 0; i < trail.length; ++i)
                            if (trail[i].r <= root.rangeShown)
                                out.push(Qt.point(root.px(trail[i].r, trail[i].az), root.py(trail[i].r, trail[i].az)));
                        return out;
                    }
                }
            }
        }
    }

    // ---- target symbols (stable delegates -> animated motion) --------
    Repeater {
        model: tracks
        Item {
            id: sym
            required property int key
            required property string label
            required property bool tracked
            required property real range
            required property real azimuth
            required property real velocity
            required property string color
            readonly property bool sel: key === tracks.selectedKey
            visible: range <= root.rangeShown
            x: root.px(range, azimuth)
            y: root.py(range, azimuth)
            z: sel ? 2 : 1
            Behavior on x { NumberAnimation { duration: 450 } }
            Behavior on y { NumberAnimation { duration: 450 } }

            Rectangle {   // velocity leader: radial, toward the radar if approaching
                visible: sym.tracked || sym.sel
                width: 1.5
                height: Math.min(48, Math.abs(sym.velocity) * 0.5)
                x: -0.75; y: 0
                color: sym.color
                transformOrigin: Item.Top
                antialiasing: true
                rotation: sym.azimuth + (sym.velocity > 0 ? 0 : 180)
            }
            Rectangle {   // tracked: open diamond; raw detection: small dot
                x: sym.tracked || sym.sel ? -6 : -3; y: x
                width: -2 * x; height: width
                color: sym.tracked || sym.sel ? "transparent" : theme.green
                border.color: sym.sel ? theme.amber : (sym.tracked ? theme.textBright : theme.green)
                border.width: sym.sel ? 2 : 1.2
                rotation: sym.tracked ? 45 : 0
                antialiasing: true
                radius: sym.tracked ? 0 : width / 2
            }
            Rectangle {
                visible: sym.sel
                x: -15; y: -15; width: 30; height: 30; radius: 15
                color: "transparent"; border.color: theme.amber; border.width: 1
                SequentialAnimation on opacity {
                    loops: Animation.Infinite; running: sym.sel
                    NumberAnimation { from: 1; to: 0.2; duration: 700 }
                    NumberAnimation { from: 0.2; to: 1; duration: 700 }
                }
            }
            Text {
                visible: root.labels && (sym.tracked || sym.sel)
                x: 11; y: -19
                text: sym.label
                color: sym.sel ? theme.amber : theme.textBright
                font.family: theme.mono; font.pixelSize: 11; font.bold: true
            }
            Text {
                visible: root.labels && !root.compact && (sym.tracked || sym.sel)
                x: 11; y: -6
                text: qsTr("%1 m").arg(Math.round(sym.range)) + " " + (sym.velocity >= 0 ? "+" : "") + sym.velocity.toFixed(0)
                color: theme.textDim
                font.family: theme.mono; font.pixelSize: 10
            }
        }
    }

    // own-site marker
    Rectangle { x: root.cx - 4; y: root.cy - 4; width: 8; height: 8; radius: 4; color: theme.amber }

    // ---- interaction -------------------------------------------------
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        function polarAt(mx, my) {
            var dx = mx - root.cx, dy = root.cy - my;
            return { r: Math.hypot(dx, dy) / root.pxPerM, az: (Math.atan2(dx, dy) * 180 / Math.PI + 360) % 360 };
        }
        onPositionChanged: function(ev) {
            var p = polarAt(ev.x, ev.y);
            if (p.r > root.rangeShown) { root.hoverR = -1; return; }
            root.hoverR = p.r; root.hoverAz = p.az;
        }
        onExited: root.hoverR = -1
        onClicked: function(ev) {
            // nearest symbol within 16 px
            var best = -1, bestD = 16;
            for (var i = 0; i < symbolsProbe.count; ++i) {
                var row = symbolsProbe.itemAt(i);
                if (!row) continue;
                var d = Math.hypot(root.px(row.range, row.azimuth) - ev.x, root.py(row.range, row.azimuth) - ev.y);
                if (d < bestD && row.range <= root.rangeShown) { bestD = d; best = row.key; }
            }
            tracks.select(best);
        }
        onWheel: function(ev) {
            var z = prefs.ppiZoom * (ev.angleDelta.y > 0 ? 2 : 0.5);
            prefs.ppiZoom = Math.max(1, Math.min(8, z));
        }
    }
    // ---- antenna mount: where the real antenna points (when linked) ----
    Item {
        visible: !isNaN(root.mountAz)
        x: root.cx; y: root.cy
        width: 0; height: 0
        rotation: radar.site.heading + root.mountAz
        Rectangle {
            x: -0.5; y: -root.radius
            width: 1; height: root.radius
            antialiasing: true
            color: Qt.rgba(1.0, 0.70, 0.25, 0.45)
        }
        Shape {   // pointer on the bezel, tip on the scope edge
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: theme.amber; strokeWidth: 1
                fillColor: Qt.rgba(1.0, 0.70, 0.25, 0.85)
                startX: 0; startY: -root.radius - 1
                PathLine { x: -6; y: -root.radius - 13 }
                PathLine { x: 6; y: -root.radius - 13 }
                PathLine { x: 0; y: -root.radius - 1 }
            }
        }
    }

    Repeater {   // invisible mirror of the model for hit-testing
        id: symbolsProbe
        model: tracks
        Item { required property int key; required property real range; required property real azimuth; visible: false }
    }

    // ---- readouts ----------------------------------------------------
    Text {
        x: root.cx - root.side / 2 + 6; y: root.cy - root.side / 2 + 2
        text: (root.rotating ? qsTr("BRG %1°") : qsTr("BORESIGHT %1°")).arg(root.beamAz.toFixed(1).padStart(5, "0"))
        color: theme.green; font.family: theme.mono; font.pixelSize: root.compact ? 12 : 14; font.bold: true
    }
    Text {
        visible: mount.enabled
        x: root.cx - root.side / 2 + 6; y: root.cy - root.side / 2 + (root.compact ? 18 : 22)
        text: !isNaN(root.mountAz) ? qsTr("MOUNT %1°  Δ%2°").arg(((radar.site.heading + root.mountAz) % 360).toFixed(1).padStart(5, "0"))
                                                   .arg(mount.error.toFixed(1))
                           : qsTr("MOUNT: NO LINK")
        color: mount.linked ? theme.amber : theme.red
        font.family: theme.mono; font.pixelSize: root.compact ? 11 : 12; font.bold: true
    }
    Text {
        x: root.cx + root.side / 2 - width - 6; y: root.cy - root.side / 2 + 2
        text: qsTr("RNG %1 m").arg(Math.round(root.rangeShown)) + (root.zoom > 1 ? "  ×" + root.zoom : "")
        color: theme.green; font.family: theme.mono; font.pixelSize: root.compact ? 12 : 14; font.bold: true
    }
    Text {
        x: root.cx - root.side / 2 + 6; y: root.cy + root.side / 2 - height - 2
        text: qsTr("TGT %1").arg(tracks.count)
        color: theme.text; font.family: theme.mono; font.pixelSize: 12
    }
    Text {
        x: root.cx + root.side / 2 - width - 6; y: root.cy + root.side / 2 - height - 2
        text: root.hoverR >= 0 ? qsTr("%1 m / %2°").arg(Math.round(root.hoverR)).arg(root.hoverAz.toFixed(1))
                               : (root.rotating ? qsTr("ASSUMED %1 s/rev").arg(prefs.ppiPeriod.toFixed(1)) : qsTr("FIXED BEAM"))
        color: root.hoverR >= 0 ? theme.cyan : theme.textDim
        font.family: theme.mono; font.pixelSize: 12
    }
}
