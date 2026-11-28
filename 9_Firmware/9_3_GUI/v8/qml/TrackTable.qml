// Target table: click a header to sort, click a row to select (selection is shared by all views).
import QtQuick
import QtQuick.Controls.Basic

Item {
    id: root
    property string sortKey: "range"
    property bool ascending: true
    property bool compact: false
    readonly property var columns: compact ? [
        { key: "label", title: qsTr("ID"), w: 0.14 },
        { key: "range", title: qsTr("RANGE m"), w: 0.20 },
        { key: "velocity", title: qsTr("VEL m/s"), w: 0.20 },
        { key: "azimuth", title: qsTr("AZ °"), w: 0.15 },
        { key: "snr", title: qsTr("SNR dB"), w: 0.15 },
        { key: "cls", title: qsTr("CLASS"), w: 0.16 }
    ] : [
        { key: "label", title: qsTr("ID"), w: 0.10 },
        { key: "range", title: qsTr("RANGE m"), w: 0.15 },
        { key: "velocity", title: qsTr("VEL m/s"), w: 0.15 },
        { key: "azimuth", title: qsTr("AZ °"), w: 0.12 },
        { key: "elevation", title: qsTr("EL °"), w: 0.11 },
        { key: "snr", title: qsTr("SNR dB"), w: 0.13 },
        { key: "cls", title: qsTr("CLASS"), w: 0.24 }
    ]
    readonly property var sorted: {
        var rows = tracks.rows.slice();
        var k = root.sortKey, dir = root.ascending ? 1 : -1;
        rows.sort(function(a, b) {
            var x = a[k], y = b[k];
            if (k === "label") { x = a.key; y = b.key; }
            return (x < y ? -1 : x > y ? 1 : 0) * dir;
        });
        return rows;
    }

    function fmt(row, key) {
        var v = row[key];
        if (key === "cls") return row.clsLabel.toUpperCase();
        if (key === "velocity") return (v >= 0 ? "+" : "") + v.toFixed(1);
        if (key === "label") return v;
        return typeof v === "number" ? v.toFixed(1) : v;
    }

    Rectangle {
        id: header
        width: parent.width; height: 24
        color: Qt.rgba(0.22, 0.91, 1.0, 0.08)
        Row {
            anchors.fill: parent
            Repeater {
                model: root.columns
                Item {
                    required property var modelData
                    width: root.width * modelData.w
                    height: header.height
                    Text {
                        anchors.fill: parent
                        leftPadding: 8
                        verticalAlignment: Text.AlignVCenter
                        text: parent.modelData.title + (root.sortKey === parent.modelData.key ? (root.ascending ? " ▴" : " ▾") : "")
                        color: root.sortKey === parent.modelData.key ? theme.textBright : theme.cyan
                        font.family: theme.mono; font.pixelSize: 11; font.bold: true; font.letterSpacing: 1
                        elide: Text.ElideRight
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (root.sortKey === parent.modelData.key) root.ascending = !root.ascending;
                            else { root.sortKey = parent.modelData.key; root.ascending = true; }
                        }
                    }
                }
            }
        }
    }
    ListView {
        id: list
        anchors.top: header.bottom; anchors.topMargin: 2
        width: parent.width; anchors.bottom: parent.bottom
        clip: true
        model: root.sorted
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        delegate: Rectangle {
            id: rowItem
            required property var modelData
            required property int index
            readonly property bool sel: modelData.key === tracks.selectedKey
            width: ListView.view.width; height: 22
            color: sel ? Qt.rgba(1, 0.70, 0.25, 0.16) : (index % 2 ? Qt.rgba(1, 1, 1, 0.025) : "transparent")
            Rectangle { visible: rowItem.sel; width: 3; height: parent.height; color: theme.amber }
            Row {
                anchors.fill: parent
                Repeater {
                    model: root.columns
                    Text {
                        required property var modelData
                        width: root.width * modelData.w
                        height: 22
                        leftPadding: 8
                        verticalAlignment: Text.AlignVCenter
                        text: root.fmt(rowItem.modelData, modelData.key)
                        color: modelData.key === "velocity" ? rowItem.modelData.color
                             : (rowItem.sel ? theme.textBright : theme.text)
                        font.family: theme.mono; font.pixelSize: 12
                        elide: Text.ElideRight
                    }
                }
            }
            MouseArea { anchors.fill: parent; onClicked: tracks.select(rowItem.sel ? -1 : rowItem.modelData.key) }
        }
    }
    Text {
        visible: tracks.count === 0
        anchors.centerIn: list
        text: radar.running ? qsTr("NO TARGETS") : qsTr("IDLE")
        color: theme.textDim; font.family: theme.mono; font.pixelSize: 13; font.letterSpacing: 2
    }
}
