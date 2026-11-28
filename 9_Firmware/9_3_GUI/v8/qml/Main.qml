// AERIS-10 radar console: application shell.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import QtQuick.Shapes

ApplicationWindow {
    id: win
    width: 1600; height: 940
    minimumWidth: 1280; minimumHeight: 760
    visible: true
    color: theme.bg
    title: qsTr("AERIS-10 Radar Console") + (radar.running ? " — " + radar.modeLabel(radar.mode) : "")

    property int viewIndex: Math.max(0, Math.min(views.length - 1, prefs.lastView))
    onViewIndexChanged: prefs.lastView = viewIndex
    readonly property var views: [
        { key: "overview", title: qsTr("Overview"), short: qsTr("OVERVIEW"), icon: "overview", file: "OverviewView.qml" },
        { key: "ppi", title: qsTr("PPI Scope"), short: qsTr("PPI"), icon: "ppi", file: "PpiView.qml" },
        { key: "rd", title: qsTr("Range-Doppler"), short: qsTr("R-D MAP"), icon: "signal", file: "SignalView.qml" },
        { key: "wf", title: qsTr("Waterfall / A-scope"), short: qsTr("WATERFALL"), icon: "time", file: "WaterfallView.qml" },
        { key: "map", title: qsTr("Map"), short: qsTr("MAP"), icon: "map", file: "MapView.qml" },
        { key: "agc", title: qsTr("AGC Monitor"), short: qsTr("AGC"), icon: "agc", file: "AgcView.qml" },
        { key: "control", title: qsTr("FPGA Control"), short: qsTr("CONTROL"), icon: "control", file: "ControlView.qml" },
        { key: "antenna", title: qsTr("Antenna Pattern"), short: qsTr("ANTENNA"), icon: "antenna", file: "AntennaView.qml" },
        { key: "diag", title: qsTr("Diagnostics & Log"), short: qsTr("DIAG"), icon: "diag", file: "DiagnosticsView.qml" },
        { key: "settings", title: qsTr("Settings"), short: qsTr("SETTINGS"), icon: "settings", file: "SettingsView.qml" }
    ]
    function go(i) { viewIndex = (i + views.length) % views.length; }
    function viewNamed(key) { for (var i = 0; i < views.length; ++i) if (views[i].key === key) return i; return 0; }

    Component.onCompleted: if (startFullscreen) win.visibility = Window.FullScreen

    // ---- shared dialogs (views call through 'shell') -----------------------
    property alias confirm: confirmDlg
    ConfirmDialog { id: confirmDlg }

    property var _fileCallback: null
    function pickFile(title, filters, save, callback) {
        fileDlg.title = title;
        fileDlg.nameFilters = filters;
        fileDlg.fileMode = save ? FileDialog.SaveFile : FileDialog.OpenFile;
        _fileCallback = callback;
        fileDlg.open();
    }
    function pickFolder(title, callback) {
        folderDlg.title = title;
        _fileCallback = callback;
        folderDlg.open();
    }
    FileDialog {
        id: fileDlg
        onAccepted: if (win._fileCallback) win._fileCallback(radar.toLocalPath(selectedFile))
    }
    FolderDialog {
        id: folderDlg
        onAccepted: if (win._fileCallback) win._fileCallback(radar.toLocalPath(selectedFolder))
    }

    // ---- header / footer -------------------------------------------------
    header: TopBar {
        onBrowseReplayFile: win.pickFile(qsTr("Select replay file"),
                                         [qsTr("Replay data (*.h5 *.npy)"), qsTr("HDF5 recordings (*.h5)"), qsTr("Raw IQ (*.npy)"), qsTr("All files (*)")],
                                         false, function(p) { prefs.replayPath = p; })
        onBrowseReplayFolder: win.pickFolder(qsTr("Select co-sim replay directory"), function(p) { prefs.replayPath = p; })
        onOpenDiagnostics: win.go(win.viewNamed("diag"))
    }
    footer: Column {
        ReplayBar { width: win.width; visible: prefs.mode === "REPLAY" || radar.mode === "REPLAY" }
        StatusStrip { width: win.width }
    }

    // ---- backdrop grid -----------------------------------------------------
    Shape {
        preferredRendererType: Shape.CurveRenderer
        anchors.fill: parent
        ShapePath {
            strokeColor: Qt.rgba(0.11, 0.33, 0.40, 0.14); strokeWidth: 1; fillColor: "transparent"
            PathMultiline {
                paths: {
                    var out = [];
                    for (var x = 0; x <= win.width; x += 48) out.push([Qt.point(x, 0), Qt.point(x, win.height)]);
                    for (var y = 0; y <= win.height; y += 48) out.push([Qt.point(0, y), Qt.point(win.width, y)]);
                    return out;
                }
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        NavRail {
            Layout.fillHeight: true
            views: win.views
            current: win.viewIndex
            onPicked: function(i) { win.go(i); }
        }
        Item {
            id: viewArea
            Layout.fillWidth: true
            Layout.fillHeight: true
            Repeater {
                model: win.views
                Loader {
                    required property var modelData
                    required property int index
                    readonly property bool current: index === win.viewIndex
                    property bool visited: false
                    onCurrentChanged: if (current) visited = true
                    Component.onCompleted: if (current) visited = true
                    anchors.fill: parent
                    anchors.margins: 12
                    // the map keeps its pan/zoom state once opened; other views load on demand
                    active: current || (visited && modelData.key === "map")
                    visible: current
                    source: modelData.file
                    onLoaded: item.shell = win
                }
            }
        }
    }

    // ---- notifications -------------------------------------------------------
    Toasts {
        id: toasts
        z: 50
        anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.margins: 14
    }
    Connections {
        target: radar
        function onNotice(level, text) { toasts.push(level, text); }
    }

    // ---- keyboard ------------------------------------------------------------
    readonly property bool typing: activeFocusItem !== null && activeFocusItem.hasOwnProperty("cursorPosition")
    Repeater {
        model: 10
        Item {
            required property int index
            Shortcut { sequence: "Ctrl+" + ((index + 1) % 10); onActivated: win.go(index) }
        }
    }
    Shortcut { sequence: "F5"; onActivated: radar.toggleRun() }
    Shortcut { sequence: "Ctrl+R"; onActivated: radar.toggleRecording() }
    Shortcut { sequence: "Space"; enabled: radar.mode === "REPLAY" && !win.typing; onActivated: radar.replayToggle() }
    Shortcut { sequence: "Left"; enabled: radar.mode === "REPLAY" && !win.typing; onActivated: radar.replayStep(-1) }
    Shortcut { sequence: "Right"; enabled: radar.mode === "REPLAY" && !win.typing; onActivated: radar.replayStep(1) }
    Shortcut { sequence: "]"; enabled: !win.typing; onActivated: tracks.selectRelative(1) }
    Shortcut { sequence: "["; enabled: !win.typing; onActivated: tracks.selectRelative(-1) }
    Shortcut { sequence: "Escape"; onActivated: { tracks.select(-1); video.unpin(); if (win.visibility === Window.FullScreen) win.visibility = Window.Windowed; } }
    Shortcut { sequence: "F11"; onActivated: win.visibility = win.visibility === Window.FullScreen ? Window.Windowed : Window.FullScreen }
    Shortcut { sequence: StandardKey.Quit; onActivated: Qt.quit() }
    Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }

    // ---- CRT overlay (window pixels, so no moire on scaled content) ---------
    Item {
        anchors.fill: parent
        z: 100
        visible: prefs.crtEffects
        enabled: false
        Image {
            anchors.fill: parent
            source: "image://live/scanlines/0"
            fillMode: Image.Tile
            smooth: false
            opacity: 0.22
        }
        Shape {
            preferredRendererType: Shape.CurveRenderer
            anchors.fill: parent
            ShapePath {
                strokeColor: "transparent"
                fillGradient: RadialGradient {
                    centerX: win.width / 2; centerY: win.height / 2
                    centerRadius: Math.hypot(win.width, win.height) * 0.6
                    focalX: centerX; focalY: centerY
                    GradientStop { position: 0.6; color: "transparent" }
                    GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.45) }
                }
                startX: 0; startY: 0
                PathLine { x: win.width; y: 0 }
                PathLine { x: win.width; y: win.height }
                PathLine { x: 0; y: win.height }
                PathLine { x: 0; y: 0 }
            }
        }
    }
}
