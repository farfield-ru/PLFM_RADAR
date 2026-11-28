// Range-Doppler magnitude heatmap (64 x 32 texture, GPU-scaled) with CFAR overlay.
// Hover for a cell readout; click to pin the cell that feeds the cuts; right-click unpins.
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property bool interactive: true
    property bool showColorBar: true
    property bool smoothTexture: false
    property bool showDetections: prefs.rdShowDetections
    property int hoverR: -1
    property int hoverD: -1
    property var hoverInfo: ({})

    function velOf(d) { return (d - radar.dopplerBins / 2) * radar.velPerBin; }

    Chart {
        id: chart
        anchors.fill: parent
        anchors.rightMargin: root.showColorBar ? 74 : 0
        yTitle: qsTr("RANGE (m)")
        xTitle: qsTr("DOPPLER BIN   ◂ LONG PRI 0-15 │ SHORT PRI 16-31 ▸")
        yTicks: ticks(4, 0, radar.maxRange, 0, "")
        xTicks: {
            var out = [];
            for (var i = 0; i <= 32; i += 8)
                out.push({ pos: i / 32, label: i.toString() });
            return out;
        }
        readonly property real cw: plot.width / radar.dopplerBins
        readonly property real ch: plot.height / radar.rangeBins

        Image {
            anchors.fill: parent
            source: "image://live/rd/" + video.rdRev
            cache: false
            smooth: root.smoothTexture
            fillMode: Image.Stretch
        }
        Rectangle {   // sub-frame divider
            x: parent.width / 2 - 1; width: 2; height: parent.height
            color: Qt.rgba(1, 0.70, 0.25, 0.55)
        }
        Text {
            visible: !video.hasFrame
            anchors.centerIn: parent
            text: radar.running ? qsTr("WAITING FOR FRAMES…") : qsTr("NO SOURCE — PRESS START")
            color: theme.textDim; font.family: theme.mono; font.pixelSize: 14; font.letterSpacing: 2
        }
        // CFAR / threshold detections as vector markers (one multi-segment path)
        Shape {
            preferredRendererType: Shape.CurveRenderer
            anchors.fill: parent
            visible: root.showDetections
            ShapePath {
                strokeColor: theme.green; strokeWidth: 1.6; fillColor: "transparent"
                PathMultiline {
                    paths: {
                        var out = [];
                        var det = video.detections;
                        var cw = chart.cw, ch = chart.ch, h = chart.plot.height;
                        var s = Math.min(5, Math.max(2.5, Math.min(cw, ch) * 0.38));
                        for (var i = 0; i < det.length; ++i) {
                            var x = (det[i].d + 0.5) * cw, y = h - (det[i].r + 0.5) * ch;
                            out.push([Qt.point(x - s, y - s), Qt.point(x + s, y + s)]);
                            out.push([Qt.point(x + s, y - s), Qt.point(x - s, y + s)]);
                        }
                        return out;
                    }
                }
            }
        }
        // cut-cell reticle (pinned = amber, peak = dim)
        Item {
            x: (video.cutDopplerBin + 0.5) * chart.cw
            y: chart.plot.height - (video.cutRangeBin + 0.5) * chart.ch
            Behavior on x { enabled: !video.pinned; NumberAnimation { duration: 140 } }
            Behavior on y { enabled: !video.pinned; NumberAnimation { duration: 140 } }
            Shape {
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: video.pinned ? theme.amber : Qt.rgba(1, 0.7, 0.25, 0.6)
                    strokeWidth: 1.5; fillColor: "transparent"
                    startX: -14; startY: -7
                    PathLine { x: -14; y: -14 }
                    PathLine { x: -7; y: -14 }
                    PathMove { x: 7; y: -14 }
                    PathLine { x: 14; y: -14 }
                    PathLine { x: 14; y: -7 }
                    PathMove { x: 14; y: 7 }
                    PathLine { x: 14; y: 14 }
                    PathLine { x: 7; y: 14 }
                    PathMove { x: -7; y: 14 }
                    PathLine { x: -14; y: 14 }
                    PathLine { x: -14; y: 7 }
                }
            }
            Text {
                x: 18; y: -22
                text: (video.pinned ? qsTr("PIN") : qsTr("PK")) + " R" + video.cutRangeBin + " D" + video.cutDopplerBin
                color: theme.amber; font.family: theme.mono; font.pixelSize: 11; font.bold: true
            }
        }
        // hover cell outline
        Rectangle {
            visible: root.hoverR >= 0
            x: root.hoverD * chart.cw; y: chart.plot.height - (root.hoverR + 1) * chart.ch
            width: chart.cw; height: chart.ch
            color: "transparent"; border.color: theme.textBright; border.width: 1
        }
        MouseArea {
            anchors.fill: parent
            enabled: root.interactive
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            cursorShape: Qt.CrossCursor
            function cellAt(mx, my) {
                return { d: Math.floor(mx / chart.cw), r: Math.floor((chart.plot.height - my) / chart.ch) };
            }
            onPositionChanged: function(ev) {
                var c = cellAt(ev.x, ev.y);
                if (c.r < 0 || c.r >= radar.rangeBins || c.d < 0 || c.d >= radar.dopplerBins) { root.hoverR = -1; return; }
                root.hoverR = c.r; root.hoverD = c.d;
                root.hoverInfo = video.cellInfo(c.r, c.d);
            }
            onExited: root.hoverR = -1
            onClicked: function(ev) {
                if (ev.button === Qt.RightButton) { video.unpin(); return; }
                var c = cellAt(ev.x, ev.y);
                video.pin(c.r, c.d);
            }
        }
        // hover readout
        Rectangle {
            visible: root.hoverR >= 0
            x: Math.min(chart.plot.width - width - 4, (root.hoverD + 1) * chart.cw + 8)
            y: Math.max(4, chart.plot.height - (root.hoverR + 1) * chart.ch - height - 6)
            width: ro.implicitWidth + 16; height: ro.implicitHeight + 10
            color: "#0b151bE8"; border.color: theme.cyanDim
            Column {
                id: ro
                x: 8; y: 5
                Text { text: "R " + root.hoverR + "  " + qsTr("%1 m").arg((root.hoverR * radar.rangePerBin).toFixed(0)); color: theme.textBright; font.family: theme.mono; font.pixelSize: 11 }
                Text { text: "D " + root.hoverD + "  " + qsTr("%1 m/s").arg(root.velOf(root.hoverD).toFixed(1)); color: theme.textBright; font.family: theme.mono; font.pixelSize: 11 }
                Text { text: qsTr("%1 dB").arg(root.hoverInfo.db !== undefined ? root.hoverInfo.db.toFixed(1) : "--") + (root.hoverInfo.det ? "  ◆ " + qsTr("DET") : ""); color: root.hoverInfo.det ? theme.green : theme.cyan; font.family: theme.mono; font.pixelSize: 11; font.bold: true }
            }
        }
    }
    ColorBar {
        visible: root.showColorBar
        anchors.right: parent.right
        y: 0; height: parent.height - 30
        lut: prefs.rdColormap
        topLabel: video.rdHiDb.toFixed(0)
        bottomLabel: video.rdLoDb.toFixed(0)
    }
}
