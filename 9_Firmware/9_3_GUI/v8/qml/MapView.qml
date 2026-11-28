// 05 Geo map: targets with trails, coverage, site position, basemap control.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Item {
    id: root
    property var shell
    readonly property var s: tracks.selected

    RowLayout {
        anchors.fill: parent
        spacing: 12

        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: "MAP // WGS-84"; code: "05-A"
            source: "drag: pan · wheel: zoom · right-click: set site / centre"
            tools: [
                ASegment {
                    current: prefs.basemap
                    options: [
                        { value: "osm", label: "STREET", tip: "OpenStreetMap tiles (online, cached on disk)" },
                        { value: "esri", label: "SAT", tip: "Esri World Imagery (online, cached on disk)" },
                        { value: "none", label: "GRID", tip: "Offline: lat/lon grid only" }
                    ]
                    onActivated: function(v) { prefs.basemap = v; }
                },
                AButton { compact: true; text: "−"; tip: "Zoom out"; onClicked: canvas.zoomAt(canvas.zoom - 1, canvas.width / 2, canvas.height / 2) },
                AButton { compact: true; text: "+"; tip: "Zoom in"; onClicked: canvas.zoomAt(canvas.zoom + 1, canvas.width / 2, canvas.height / 2) },
                AButton { compact: true; text: "SITE"; tip: "Centre on the radar"; onClicked: canvas.centerOnSite() },
                AButton { compact: true; checkable: true; checked: canvas.follow; text: "FOLLOW"; accent: theme.amber; tip: "Keep the selected target centred"; onToggled: canvas.follow = checked }
            ]
            MapCanvas {
                id: canvas
                anchors.fill: parent
                onContextRequested: function(lat, lon, x, y) {
                    ctx.lat = lat; ctx.lon = lon;
                    ctx.x = Math.min(x, canvas.width - ctx.width);
                    ctx.y = Math.min(y, canvas.height - ctx.height);
                    ctx.open();
                }
                Popup {
                    id: ctx
                    property real lat: 0
                    property real lon: 0
                    padding: 8
                    background: Rectangle { color: "#0b151b"; border.color: theme.cyan }
                    contentItem: Column {
                        spacing: 6
                        Text { text: ctx.lat.toFixed(6) + "°, " + ctx.lon.toFixed(6) + "°"; color: theme.textBright; font.family: theme.mono; font.pixelSize: 12 }
                        AButton {
                            width: 220; compact: true; text: "SET RADAR SITE HERE"; accent: theme.amber
                            enabled: !radar.gpsConnected
                            onClicked: {
                                ctx.close();
                                root.shell.confirm.ask("MOVE RADAR SITE",
                                    "Set the radar site to " + ctx.lat.toFixed(6) + "°, " + ctx.lon.toFixed(6) + "°?\nTarget positions are geo-referenced from the site.",
                                    function() { radar.setSite(ctx.lat, ctx.lon); }, "MOVE SITE", true);
                            }
                        }
                        AButton { width: 220; compact: true; text: "CENTRE HERE"; onClicked: { canvas.follow = false; canvas.centerOn(ctx.lat, ctx.lon); ctx.close(); } }
                    }
                }
            }
        }

        ColumnLayout {
            Layout.preferredWidth: 400
            Layout.maximumWidth: 440
            Layout.fillHeight: true
            spacing: 12

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 300
                title: "TARGET DETAIL"; code: "05-B"
                accent: theme.amber
                Column {
                    anchors.fill: parent
                    spacing: 5
                    Text {
                        text: root.s.label !== undefined ? root.s.label + "  ·  " + root.s.cls.toUpperCase() : "NO TARGET SELECTED"
                        color: root.s.label !== undefined ? theme.amber : theme.textDim
                        font.family: theme.mono; font.pixelSize: 18; font.bold: true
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
                            required property var modelData
                            Text { width: 150; text: parent.modelData[0]; color: theme.textDim; font.family: theme.mono; font.pixelSize: 13 }
                            Text {
                                readonly property var v: root.s[parent.modelData[1]]
                                text: v !== undefined ? v.toFixed(parent.modelData[2]) + parent.modelData[3] : "--"
                                color: theme.textBright; font.family: theme.mono; font.pixelSize: 13; font.bold: true
                            }
                        }
                    }
                    Text {
                        text: {
                            var v = root.s.velocity;
                            if (v === undefined) return "click a target on the map, PPI or table";
                            return v > 1 ? "▼ APPROACHING" : (v < -1 ? "▲ RECEDING" : "◆ STATIONARY");
                        }
                        color: root.s.color !== undefined ? root.s.color : theme.textDim
                        font.family: theme.mono; font.pixelSize: 13; font.bold: root.s.color !== undefined
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "SITE & COVERAGE"; code: "05-C"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    Text {
                        Layout.fillWidth: true
                        text: radar.gpsConnected ? "Position from STM32 GPS (" + radar.gpsDevice + ")" : "Manual position (edit in Settings, or right-click the map)"
                        color: radar.gpsConnected ? theme.green : theme.textDim
                        wrapMode: Text.Wrap
                        font.family: theme.mono; font.pixelSize: 11
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2; rowSpacing: 8; columnSpacing: 8
                        StatTile { Layout.fillWidth: true; big: false; label: "LAT"; value: radar.site.lat.toFixed(5); unit: "°" }
                        StatTile { Layout.fillWidth: true; big: false; label: "LON"; value: radar.site.lon.toFixed(5); unit: "°" }
                        StatTile { Layout.fillWidth: true; big: false; label: "HEADING"; value: radar.site.heading.toFixed(1); unit: "°" }
                        StatTile { Layout.fillWidth: true; big: false; label: "ALT"; value: radar.site.alt.toFixed(0); unit: "m" }
                    }
                    FieldRow {
                        label: "Coverage"
                        labelWidth: 90
                        ASlider { Layout.fillWidth: true; from: 0.2; to: 20; stepSize: 0.1; value: prefs.coverageKm; onMoved: prefs.coverageKm = value }
                        Text { text: prefs.coverageKm.toFixed(1) + " km"; color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 60 }
                    }
                    FieldRow {
                        label: "Tile dimming"
                        labelWidth: 90
                        enabled: prefs.basemap !== "none"
                        ASlider { Layout.fillWidth: true; from: 0; to: 1; stepSize: 0.05; value: prefs.mapDim; onMoved: prefs.mapDim = value }
                        Text { text: Math.round(prefs.mapDim * 100) + " %"; color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 60 }
                    }
                    Item { Layout.fillHeight: true }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 160
                title: "LEGEND"; code: "05-D"
                Grid {
                    anchors.fill: parent
                    columns: 2; rowSpacing: 7; columnSpacing: 18
                    Repeater {
                        model: [
                            ["#FF1744", "APPROACH > 50 m/s"], ["#1565C0", "RECEDE > 50 m/s"],
                            ["#FF5252", "APPROACH > 10 m/s"], ["#2196F3", "RECEDE > 10 m/s"],
                            ["#FF8A65", "APPROACH > 1 m/s"], ["#64B5F6", "RECEDE > 1 m/s"],
                            ["#9E9E9E", "STATIONARY"], ["#4dff9a", "BORESIGHT"]
                        ]
                        Row {
                            required property var modelData
                            spacing: 8
                            Rectangle { width: 12; height: 12; radius: 6; color: parent.modelData[0]; border.color: "white"; border.width: 1 }
                            Text { text: parent.modelData[1]; color: theme.text; font.family: theme.mono; font.pixelSize: 11 }
                        }
                    }
                }
            }
        }
    }
}
