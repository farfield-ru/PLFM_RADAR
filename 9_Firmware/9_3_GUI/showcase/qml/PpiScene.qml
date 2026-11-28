// Scene 02: the classic circular PPI radar scope, full size.
import QtQuick

Item {
    id: root
    property var trackModel

    Panel {
        x: 0; y: 0; width: 1180; height: 920
        title: "PLAN POSITION INDICATOR"; code: "02-A"
        source: radar.trackTag + "  ·  video: ppi.py phosphor raster"
        accent: theme.green
        PPIScope { anchors.fill: parent; trackModel: root.trackModel }
    }

    Panel {
        x: 1196; y: 0; width: 676; height: 300
        title: "SELECTED CONTACT"; code: "02-B"
        accent: theme.amber
        Grid {
            anchors.fill: parent
            columns: 3; spacing: 10
            property var s: radar.selected
            StatTile { width: 205; label: "TRACK"; value: parent.s.id !== undefined ? "T" + parent.s.id.toString().padStart(2, "0") : "--"; level: "warn" }
            StatTile { width: 205; label: "RANGE"; value: parent.s.range !== undefined ? parent.s.range.toFixed(0) : "--"; unit: "m" }
            StatTile { width: 205; label: "BEARING"; value: parent.s.azimuth !== undefined ? parent.s.azimuth.toFixed(1) : "--"; unit: "°" }
            StatTile { width: 205; label: "RADIAL VEL"; value: parent.s.velocity !== undefined ? parent.s.velocity.toFixed(1) : "--"; unit: "m/s" }
            StatTile { width: 205; label: "ELEVATION"; value: parent.s.elevation !== undefined ? parent.s.elevation.toFixed(1) : "--"; unit: "°" }
            StatTile { width: 205; label: "CLASS"; value: parent.s.cls !== undefined ? parent.s.cls.toUpperCase() : "--"; big: true }
        }
    }

    Panel {
        x: 1196; y: 312; width: 676; height: 250
        title: "CLASSIFICATION MIX"; code: "02-C"
        source: radar.trackTag
        Column {
            anchors.fill: parent
            spacing: 12
            Repeater {
                model: radar.classCounts
                Item {
                    width: parent.width; height: 32
                    property real maxCount: {
                        var m = 1;
                        for (var i = 0; i < radar.classCounts.length; ++i) m = Math.max(m, radar.classCounts[i].count);
                        return m;
                    }
                    Text { width: 120; height: 32; verticalAlignment: Text.AlignVCenter; text: modelData.name.toUpperCase(); color: theme.text; font.family: theme.mono; font.pixelSize: 14 }
                    Rectangle {
                        x: 130; y: 6; height: 20; width: (parent.width - 190); color: Qt.rgba(1, 1, 1, 0.03); border.color: theme.grid
                    }
                    Rectangle {
                        x: 130; y: 6; height: 20
                        width: (parent.width - 190) * modelData.count / parent.maxCount
                        Behavior on width { NumberAnimation { duration: 300 } }
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: theme.cyanDim }
                            GradientStop { position: 1; color: theme.cyan }
                        }
                    }
                    Text { x: parent.width - 48; height: 32; verticalAlignment: Text.AlignVCenter; text: modelData.count; color: theme.textBright; font.family: theme.mono; font.pixelSize: 16; font.bold: true }
                }
            }
        }
    }

    Panel {
        x: 1196; y: 574; width: 676; height: 346
        title: "CONTACTS"; code: "02-D"
        source: radar.trackTag
        TrackTable { anchors.fill: parent }
    }
}
