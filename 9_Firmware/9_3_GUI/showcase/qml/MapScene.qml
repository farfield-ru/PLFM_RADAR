// Scene 05: geo-referenced tactical map (offline vector replacement for the Leaflet view).
import QtQuick

Item {
    id: root
    property var trackModel

    Panel {
        x: 0; y: 0; width: 1180; height: 920
        title: "TACTICAL MAP // WGS-84"; code: "05-A"
        source: radar.trackTag + "  ·  geo: v7.processing.polar_to_geographic"
        TacticalMap { anchors.fill: parent; trackModel: root.trackModel }
    }

    Panel {
        x: 1196; y: 0; width: 676; height: 360
        title: "TARGET DETAIL"; code: "05-B"
        accent: theme.amber
        Column {
            anchors.fill: parent
            spacing: 6
            property var s: radar.selected
            Text {
                text: parent.s.id !== undefined ? "TRACK T" + parent.s.id.toString().padStart(2, "0") + "  ·  " + parent.s.cls.toUpperCase() : "NO TRACK"
                color: theme.amber; font.family: theme.mono; font.pixelSize: 22; font.bold: true
            }
            Rectangle { width: parent.width; height: 1; color: theme.grid }
            Repeater {
                model: [
                    ["LATITUDE", "lat", 6, "°"], ["LONGITUDE", "lon", 6, "°"],
                    ["RANGE", "range", 1, " m"], ["AZIMUTH", "azimuth", 1, "°"],
                    ["ELEVATION", "elevation", 1, "°"], ["VELOCITY", "velocity", 1, " m/s"],
                    ["SNR", "snr", 1, " dB"]
                ]
                Row {
                    spacing: 0
                    Text { width: 220; text: modelData[0]; color: theme.textDim; font.family: theme.mono; font.pixelSize: 15 }
                    Text {
                        property var v: radar.selected[modelData[1]]
                        text: v !== undefined ? v.toFixed(modelData[2]) + modelData[3] : "--"
                        color: theme.textBright; font.family: theme.mono; font.pixelSize: 15; font.bold: true
                    }
                }
            }
            Text {
                text: {
                    var v = radar.selected.velocity;
                    if (v === undefined) return "";
                    return v > 1 ? "▼ APPROACHING" : (v < -1 ? "▲ RECEDING" : "◆ STATIONARY");
                }
                color: radar.selected.color !== undefined ? radar.selected.color : theme.text
                font.family: theme.mono; font.pixelSize: 16; font.bold: true
            }
        }
    }

    Panel {
        x: 1196; y: 372; width: 676; height: 200
        title: "LEGEND // VELOCITY CODE"; code: "05-C"
        Grid {
            anchors.fill: parent
            columns: 2; rowSpacing: 10; columnSpacing: 30
            Repeater {
                model: [
                    ["#FF1744", "APPROACH > 50 m/s"], ["#1565C0", "RECEDE > 50 m/s"],
                    ["#FF5252", "APPROACH > 10 m/s"], ["#2196F3", "RECEDE > 10 m/s"],
                    ["#FF8A65", "APPROACH > 1 m/s"], ["#64B5F6", "RECEDE > 1 m/s"],
                    ["#9E9E9E", "STATIONARY"], ["#FF5252", "RADAR / COVERAGE"]
                ]
                Row {
                    spacing: 10
                    Rectangle { width: 14; height: 14; radius: 7; color: modelData[0]; border.color: "white"; border.width: 1 }
                    Text { text: modelData[1]; color: theme.text; font.family: theme.mono; font.pixelSize: 13 }
                }
            }
        }
    }

    Panel {
        x: 1196; y: 584; width: 676; height: 336
        title: "SITE"; code: "05-D"
        Grid {
            anchors.fill: parent
            columns: 2; spacing: 12
            StatTile { width: 312; label: "SITE LAT"; value: radar.radarPosition.lat.toFixed(4); unit: "°N" }
            StatTile { width: 312; label: "SITE LON"; value: radar.radarPosition.lon.toFixed(4); unit: "°E" }
            StatTile { width: 312; label: "COVERAGE"; value: radar.coverage.toFixed(0); unit: "m" }
            StatTile { width: 312; label: "TRACKS"; value: root.trackModel ? root.trackModel.count : 0 }
            StatTile { width: 312; label: "TRAIL"; value: "30"; unit: "pts" }
            StatTile { width: 312; label: "UPDATE"; value: "500"; unit: "ms" }
        }
    }
}
