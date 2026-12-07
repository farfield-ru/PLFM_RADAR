// Footer status bar.
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: strip
    implicitHeight: 26
    color: Qt.rgba(0.03, 0.05, 0.07, 0.96)
    Rectangle { width: parent.width; height: 1; color: theme.line }

    component Cell: Row {
        property string k: ""
        property string v: ""
        property color vc: theme.text
        spacing: 5
        Text { text: parent.k; color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
        Text { text: parent.v; color: parent.vc; font.family: theme.mono; font.pixelSize: 11; font.bold: true }
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 12; anchors.rightMargin: 12
        spacing: 18
        Cell { k: qsTr("STATE"); v: radar.running ? radar.modeLabel(radar.mode) : qsTr("IDLE"); vc: radar.running ? theme.green : theme.steel }
        Text {
            Layout.maximumWidth: 380
            text: radar.sourceLabel
            elide: Text.ElideRight
            color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
        }
        Cell { k: qsTr("FPS"); v: radar.fps.toFixed(1) }
        Cell { k: qsTr("FRAMES"); v: radar.frames }
        Cell { k: qsTr("DET"); v: radar.detections; vc: radar.detections > 0 ? theme.green : theme.text }
        Cell { k: qsTr("TGT"); v: tracks.count }
        Cell { k: qsTr("ERR"); v: radar.errors; vc: radar.errors > 0 ? theme.red : theme.text }
        Cell { k: qsTr("STATUS"); v: radar.hasStatus ? qsTr("%1 pkt").arg(radar.statusPackets) : qsTr("none"); vc: radar.hasStatus ? theme.text : theme.textDim }
        Cell {
            visible: mount.enabled
            k: qsTr("MOUNT")
            v: mount.linked ? qsTr("%1°  Δ%2°").arg(mount.angle.toFixed(1)).arg(mount.error.toFixed(1)) : qsTr("no link")
            vc: mount.linked ? theme.green : theme.red
        }
        Item { Layout.fillWidth: true }
        Cell {
            k: radar.site.source === "GPS" ? qsTr("GPS") : qsTr("SITE")
            v: radar.site.lat.toFixed(5) + ", " + radar.site.lon.toFixed(5) + "  " + qsTr("HDG %1°").arg(radar.site.heading.toFixed(1))
            vc: radar.site.source === "GPS" ? theme.green : theme.text
        }
        Cell { visible: radar.recording; k: qsTr("REC"); v: qsTr("%1 fr").arg(radar.recordFrames); vc: theme.red }
    }
}
