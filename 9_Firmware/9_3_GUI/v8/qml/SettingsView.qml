// 10 Settings: site, display, map, recording, host DSP, startup, antenna mount, about.  All persisted.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Item {
    id: root
    property var shell

    component NumField: AField {
        property string key: ""
        property int decimals: 6
        property real minimum: -1e9
        property real maximum: 1e9
        Layout.preferredWidth: 150
        text: Number(prefs[key]).toFixed(decimals)
        validator: DoubleValidator { bottom: minimum; top: maximum; decimals: 8; notation: DoubleValidator.StandardNotation }
        onEditingFinished: {
            var v = parseFloat(text);
            if (!isNaN(v)) prefs[key] = Math.max(minimum, Math.min(maximum, v));
            text = Qt.binding(function() { return Number(prefs[key]).toFixed(decimals); });
        }
        color: acceptableInput ? theme.textBright : theme.red
    }

    RowLayout {
        anchors.fill: parent
        spacing: 12

        // ---- column 1 -----------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredWidth: 1
            spacing: 12

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 250
                title: qsTr("RADAR SITE"); code: "10-A"
                hazard: radar.gpsConnected
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    enabled: !radar.gpsConnected
                    FieldRow { label: qsTr("Latitude"); hint: qsTr("degrees, +N"); NumField { key: "siteLat"; minimum: -90; maximum: 90 } }
                    FieldRow { label: qsTr("Longitude"); hint: qsTr("degrees, +E"); NumField { key: "siteLon"; minimum: -180; maximum: 180 } }
                    FieldRow { label: qsTr("Altitude"); hint: qsTr("metres"); NumField { key: "siteAlt"; decimals: 1; minimum: -500; maximum: 9000 } }
                    FieldRow { label: qsTr("Heading"); hint: qsTr("boresight, ° from N"); NumField { key: "siteHeading"; decimals: 1; minimum: 0; maximum: 359.9 } }
                    Text {
                        Layout.fillWidth: true
                        text: radar.gpsConnected ? qsTr("STM32 GPS connected: the site follows the GPS fix.") : qsTr("Used for geo-referencing targets and as the fixed-beam azimuth.")
                        color: radar.gpsConnected ? theme.amber : theme.textDim
                        wrapMode: Text.Wrap
                        font.family: theme.mono; font.pixelSize: 11
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 170
                title: qsTr("RECORDING"); code: "10-B"
                hazard: !radar.recordingAvailable
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    FieldRow {
                        label: qsTr("Folder")
                        labelWidth: 90
                        AField { Layout.fillWidth: true; text: prefs.recordDir; onEditingFinished: prefs.recordDir = text }
                        AButton { compact: true; text: qsTr("BROWSE"); onClicked: root.shell.pickFolder(qsTr("Recording folder"), function(p) { prefs.recordDir = p; }) }
                    }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: radar.recordingAvailable
                              ? qsTr("Frames are written to aeris10_YYYYMMDD_HHMMSS.h5 (v7 DataRecorder format) and can be replayed in REPLAY mode.")
                              : qsTr("Recording is disabled: install h5py (sfw uv pip install h5py).")
                        color: radar.recordingAvailable ? theme.textDim : theme.amber
                        font.family: theme.mono; font.pixelSize: 11
                    }
                    Item { Layout.fillHeight: true }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: qsTr("HOST DSP (POST-FPGA)"); code: "10-C"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: qsTr("Runs on the host after the FPGA chain (v7.processing). FPGA MTI, CFAR and DC notch are set in FPGA Control.")
                        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
                    }
                    FieldRow {
                        label: qsTr("DBSCAN clustering")
                        hint: radar.clusteringAvailable ? "" : qsTr("needs scikit-learn")
                        AToggle { checked: prefs.dspClustering; enabled: radar.clusteringAvailable; onToggled: prefs.dspClustering = checked }
                    }
                    FieldRow {
                        label: qsTr("Cluster eps")
                        hint: qsTr("range/velocity units")
                        ASpin { from: 1; to: 5000; value: prefs.dspEps; enabled: radar.clusteringAvailable; onValueModified: prefs.dspEps = value }
                    }
                    FieldRow {
                        label: qsTr("Min samples")
                        ASpin { from: 1; to: 20; value: prefs.dspMinSamples; enabled: radar.clusteringAvailable; onValueModified: prefs.dspMinSamples = value }
                    }
                    FieldRow {
                        label: qsTr("Track association")
                        hint: radar.trackingAvailable ? qsTr("Kalman (filterpy)") : qsTr("nearest-neighbour only (no filterpy)")
                        AToggle { checked: prefs.dspTracking; onToggled: prefs.dspTracking = checked }
                    }
                    FieldRow {
                        label: qsTr("Target coast")
                        hint: qsTr("drop targets not seen for")
                        ASlider { Layout.fillWidth: true; from: 0.5; to: 15; stepSize: 0.5; value: prefs.trackCoast; onMoved: prefs.trackCoast = value }
                        Text { text: qsTr("%1 s").arg(prefs.trackCoast.toFixed(1)); color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 52 }
                    }
                    Item { Layout.fillHeight: true }
                }
            }
        }

        // ---- column 2 -----------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredWidth: 1
            spacing: 12

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 300
                title: qsTr("DISPLAY"); code: "10-D"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    FieldRow {
                        label: qsTr("R-D colour map")
                        ACombo { Layout.preferredWidth: 150; model: radar.colormapLabels; currentIndex: Math.max(0, video.colormaps.indexOf(prefs.rdColormap)); onActivated: function(i) { prefs.rdColormap = video.colormaps[i]; } }
                    }
                    FieldRow {
                        label: qsTr("Waterfall map")
                        ACombo { Layout.preferredWidth: 150; model: radar.colormapLabels; currentIndex: Math.max(0, video.colormaps.indexOf(prefs.wfColormap)); onActivated: function(i) { prefs.wfColormap = video.colormaps[i]; } }
                    }
                    FieldRow {
                        label: qsTr("Display span")
                        ASlider { Layout.fillWidth: true; from: 10; to: 90; stepSize: 1; value: prefs.rdSpanDb; onMoved: prefs.rdSpanDb = value }
                        Text { text: qsTr("%1 dB").arg(prefs.rdSpanDb.toFixed(0)); color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 52 }
                    }
                    FieldRow {
                        label: qsTr("PPI persistence")
                        ASlider { Layout.fillWidth: true; from: 0.2; to: 20; stepSize: 0.2; value: prefs.ppiPersistence; onMoved: prefs.ppiPersistence = value }
                        Text { text: qsTr("%1 s").arg(prefs.ppiPersistence.toFixed(1)); color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 52 }
                    }
                    FieldRow {
                        label: qsTr("CRT effects")
                        hint: qsTr("scanlines + vignette")
                        AToggle { checked: prefs.crtEffects; onToggled: prefs.crtEffects = checked }
                    }
                    Item { Layout.fillHeight: true }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 170
                title: qsTr("MAP"); code: "10-E"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    FieldRow {
                        label: qsTr("Basemap")
                        ASegment {
                            current: prefs.basemap
                            options: [{ value: "osm", label: qsTr("STREET") }, { value: "esri", label: qsTr("SATELLITE") }, { value: "none", label: qsTr("OFFLINE GRID") }]
                            onActivated: function(v) { prefs.basemap = v; }
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: qsTr("Online basemaps download tiles (and so reveal the viewed area) to the tile server; tiles are cached on disk for offline use. Choose OFFLINE GRID for air-gapped sites.")
                        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
                    }
                    Item { Layout.fillHeight: true }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: qsTr("LANGUAGE & STARTUP"); code: "10-F"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    FieldRow {
                        label: qsTr("Language")
                        hint: qsTr("Auto = system language")
                        ASegment {
                            current: prefs.language
                            // language names stay in their own language so they can always be found
                            options: radar.languages.map(function(l) { return { value: l.code, label: l.code === "auto" ? qsTr("AUTO") : l.name.toUpperCase() }; })
                            onActivated: function(v) { radar.setLanguage(v); }
                        }
                    }
                    FieldRow {
                        label: qsTr("Auto-start")
                        hint: qsTr("start the last source at launch")
                        AToggle { checked: prefs.autoStart; onToggled: prefs.autoStart = checked }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Item { Layout.fillWidth: true }
                        AButton {
                            text: qsTr("RESTORE DEFAULTS"); accent: theme.amber
                            onClicked: root.shell.confirm.ask(qsTr("RESTORE DEFAULT PREFERENCES"),
                                qsTr("Reset every console preference (site, display, map, DSP, paths) to its default?"),
                                function() { radar.resetPreferences(); }, qsTr("RESET"), true)
                        }
                    }
                    Item { Layout.fillHeight: true }
                }
            }

        }

        // ---- column 3 -----------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredWidth: 1
            spacing: 12

            MountPanel {
                Layout.fillWidth: true
                Layout.preferredHeight: 470
                onZeroRequested: root.shell.confirm.ask(qsTr("SET MOUNT ZERO"),
                    qsTr("Does the antenna point at the site heading (%1°) now? Its current position becomes the mount zero.").arg(prefs.siteHeading.toFixed(1)),
                    function() { mount.zero(); }, qsTr("SET ZERO"), false)
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clipContent: true
                title: qsTr("ABOUT"); code: "10-G"
                accent: theme.violet
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 4
                    Text { text: qsTr("AERIS-10 RADAR CONSOLE V8"); color: theme.textBright; font.family: theme.mono; font.pixelSize: 15; font.bold: true; font.letterSpacing: 2 }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: qsTr("Qt Quick front end on the V7 backend (radar_protocol, v7.workers, v7.replay, v7.software_fpga). All views are GPU-rendered.")
                        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: theme.grid }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2; columnSpacing: 16; rowSpacing: 2
                        Repeater {
                            model: radar.waveform
                            Row {
                                required property var modelData
                                Text { width: 120; text: parent.modelData.k; color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
                                Text { text: parent.modelData.v; color: theme.textBright; font.family: theme.mono; font.pixelSize: 11 }
                            }
                        }
                    }
                    Item { Layout.fillHeight: true }
                }
            }
        }
    }
}
