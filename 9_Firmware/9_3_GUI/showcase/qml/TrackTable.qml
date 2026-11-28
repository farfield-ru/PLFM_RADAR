// Detected-targets table (columns as in the V65 treeview / V7 QTableWidget).
import QtQuick

Item {
    id: root
    property var rows: radar.tracks
    property int selectedId: radar.selectedId
    property var columns: [
        { key: "id", title: "ID", w: 0.08 },
        { key: "range", title: "RANGE m", w: 0.15 },
        { key: "velocity", title: "VEL m/s", w: 0.15 },
        { key: "azimuth", title: "AZ °", w: 0.13 },
        { key: "elevation", title: "EL °", w: 0.12 },
        { key: "snr", title: "SNR dB", w: 0.14 },
        { key: "cls", title: "CLASS", w: 0.23 }
    ]

    function fmt(row, key) {
        var v = row[key];
        if (key === "id") return "T" + v.toString().padStart(2, "0");
        if (key === "cls") return v.toUpperCase();
        if (key === "velocity") return (v >= 0 ? "+" : "") + v.toFixed(1);
        return typeof v === "number" ? v.toFixed(1) : v;
    }

    Rectangle {
        id: header
        width: parent.width; height: 26
        color: Qt.rgba(0.22, 0.91, 1.0, 0.08)
        Row {
            anchors.fill: parent
            Repeater {
                model: root.columns
                Text {
                    width: root.width * modelData.w
                    height: header.height
                    leftPadding: 8
                    verticalAlignment: Text.AlignVCenter
                    text: modelData.title
                    color: theme.cyan; font.family: theme.mono; font.pixelSize: 12; font.bold: true; font.letterSpacing: 1
                }
            }
        }
    }
    ListView {
        anchors.top: header.bottom; anchors.topMargin: 2
        width: parent.width; anchors.bottom: parent.bottom
        clip: true
        model: root.rows
        interactive: true
        delegate: Rectangle {
            width: ListView.view.width; height: 24
            property bool sel: modelData.id === root.selectedId
            color: sel ? Qt.rgba(1, 0.70, 0.25, 0.16) : (index % 2 ? Qt.rgba(1, 1, 1, 0.025) : "transparent")
            Rectangle { visible: parent.sel; width: 3; height: parent.height; color: theme.amber }
            Row {
                anchors.fill: parent
                Repeater {
                    model: root.columns
                    Text {
                        width: root.width * modelData.w
                        height: 24
                        leftPadding: 8
                        verticalAlignment: Text.AlignVCenter
                        text: root.fmt(parent.parent.rowData, modelData.key)
                        color: modelData.key === "velocity" ? parent.parent.rowData.color
                             : (parent.parent.sel ? theme.textBright : theme.text)
                        font.family: theme.mono; font.pixelSize: 12
                    }
                }
            }
            property var rowData: modelData
            MouseArea { anchors.fill: parent; onClicked: radar.selectTrack(parent.rowData.id) }
        }
    }
}
