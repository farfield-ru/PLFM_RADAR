// AERIS-10 visualization showcase: presentation shell.
// Design canvas is 1920x1080 and is uniformly scaled to the window, so the
// vector scene stays crisp at any resolution (projectors, 4K, laptops).
import QtQuick
import QtQuick.Window
import QtQuick.Shapes

Window {
    id: win
    width: 1600; height: 900
    minimumWidth: 960; minimumHeight: 540
    visible: true
    color: theme.bg
    title: "AERIS-10 Visualization Showcase"

    property int sceneIndex: 0
    property bool touring: tourSeconds > 0
    property real tourSecs: tourSeconds > 0 ? tourSeconds : 15
    property real tourProgress: 0
    property bool smoothTextures: false
    property bool introDone: skipIntro

    readonly property var scenes: [
        { key: "ops", title: "OPERATIONS" },
        { key: "ppi", title: "PPI SCOPE" },
        { key: "rd", title: "RANGE-DOPPLER" },
        { key: "wf", title: "WATERFALL" },
        { key: "map", title: "TACTICAL MAP" },
        { key: "agc", title: "AGC LOOP" },
        { key: "antenna", title: "ANTENNA" },
        { key: "sys", title: "SYSTEMS" }
    ]

    function go(i) {
        sceneIndex = (i + scenes.length) % scenes.length;
        tourProgress = 0;
    }
    onSceneIndexChanged: radar.activeScene = scenes[sceneIndex].key
    Component.onCompleted: {
        radar.activeScene = scenes[sceneIndex].key;
        if (startFullscreen) win.visibility = Window.FullScreen;
        keys.forceActiveFocus();
    }

    component Slot: Item {
        property bool current: false
        opacity: current ? 1 : 0
        visible: opacity > 0.01
        Behavior on opacity { NumberAnimation { duration: 380; easing.type: Easing.InOutQuad } }
        transform: Translate {
            x: current ? 0 : 40
            Behavior on x { NumberAnimation { duration: 380; easing.type: Easing.OutCubic } }
        }
    }

    // ---------------------------------------------------------------- tracks
    // Stable ListModel so delegates persist and Behaviors animate motion.
    ListModel { id: tracksLM }
    function syncTracks() {
        var list = radar.tracks;
        var seen = {};
        for (var i = 0; i < list.length; ++i) {
            var t = list[i];
            seen[t.id] = true;
            var row = { tid: t.id, px: t.px, py: t.py, mx: t.mx, my: t.my, range: t.range,
                        velocity: t.velocity, azimuth: t.azimuth, snr: t.snr,
                        cls: t.cls, color: t.color };
            var idx = -1;
            for (var j = 0; j < tracksLM.count; ++j)
                if (tracksLM.get(j).tid === t.id) { idx = j; break; }
            if (idx < 0) tracksLM.append(row); else tracksLM.set(idx, row);
        }
        for (var k = tracksLM.count - 1; k >= 0; --k)
            if (!seen[tracksLM.get(k).tid]) tracksLM.remove(k);
    }
    Connections { target: radar; function onTracksChanged() { win.syncTracks(); } }

    // ---------------------------------------------------------------- tour
    Timer {
        interval: 50; repeat: true
        running: win.touring && win.introDone
        onTriggered: {
            win.tourProgress += interval / (win.tourSecs * 1000);
            if (win.tourProgress >= 1) win.go(win.sceneIndex + 1);
        }
    }

    // ---------------------------------------------------------------- keys
    Item {
        id: keys
        anchors.fill: parent
        focus: true
        Keys.onPressed: function(ev) {
            switch (ev.key) {
            case Qt.Key_Right: case Qt.Key_PageDown: case Qt.Key_Down: win.go(win.sceneIndex + 1); break;
            case Qt.Key_Left: case Qt.Key_PageUp: case Qt.Key_Up: win.go(win.sceneIndex - 1); break;
            case Qt.Key_Home: win.go(0); break;
            case Qt.Key_Space: win.touring = !win.touring; break;
            case Qt.Key_F: case Qt.Key_F11:
                win.visibility = win.visibility === Window.FullScreen ? Window.Windowed : Window.FullScreen; break;
            case Qt.Key_Escape:
                if (win.visibility === Window.FullScreen) win.visibility = Window.Windowed; break;
            case Qt.Key_M: radar.setSource("MOCK"); break;
            case Qt.Key_D: radar.setSource("DEMO"); break;
            case Qt.Key_R: radar.setSource("REPLAY"); break;
            case Qt.Key_I: win.smoothTextures = !win.smoothTextures; break;
            case Qt.Key_T: radar.addTarget(); break;
            case Qt.Key_Q: Qt.quit(); break;
            default:
                if (ev.key >= Qt.Key_1 && ev.key <= Qt.Key_8) win.go(ev.key - Qt.Key_1);
                else return;
            }
            ev.accepted = true;
        }
    }

    // ================================================================ stage
    Item {
        id: stage
        width: 1920; height: 1080
        anchors.centerIn: parent
        scale: Math.min(win.width / 1920, win.height / 1080)

        // ---- backdrop: vector grid + vignette ----
        Shape {
            anchors.fill: parent
            ShapePath {
                strokeColor: Qt.rgba(0.11, 0.33, 0.40, 0.18); strokeWidth: 1; fillColor: "transparent"
                PathMultiline {
                    paths: {
                        var out = [];
                        for (var x = 0; x <= 1920; x += 48) out.push([Qt.point(x, 0), Qt.point(x, 1080)]);
                        for (var y = 0; y <= 1080; y += 48) out.push([Qt.point(0, y), Qt.point(1920, y)]);
                        return out;
                    }
                }
            }
        }

        // ---- header ----
        Item {
            id: header
            x: 24; y: 14; width: 1872; height: 66

            Shape {
                anchors.fill: parent
                ShapePath {
                    strokeColor: theme.line; strokeWidth: 1
                    fillColor: Qt.rgba(0.04, 0.07, 0.09, 0.92)
                    startX: 0; startY: 0
                    PathLine { x: 1872; y: 0 }
                    PathLine { x: 1872; y: 50 }
                    PathLine { x: 1856; y: 66 }
                    PathLine { x: 16; y: 66 }
                    PathLine { x: 0; y: 50 }
                    PathLine { x: 0; y: 0 }
                }
            }
            // brand
            Column {
                x: 22; anchors.verticalCenter: parent.verticalCenter
                spacing: 2
                Row {
                    spacing: 10
                    Shape {
                        width: 26; height: 26
                        ShapePath {
                            strokeColor: theme.cyan; strokeWidth: 2; fillColor: Qt.rgba(0.22, 0.91, 1, 0.15)
                            startX: 13; startY: 1
                            PathLine { x: 25; y: 25 }
                            PathLine { x: 1; y: 25 }
                            PathLine { x: 13; y: 1 }
                        }
                    }
                    Text {
                        text: "AERIS-10"
                        color: theme.textBright; font.family: theme.mono; font.pixelSize: 26; font.bold: true; font.letterSpacing: 4
                    }
                }
                Text {
                    text: "10.5 GHz PULSE-LFM PHASED ARRAY // SHOWCASE"
                    color: theme.textDim; font.family: theme.mono; font.pixelSize: 11; font.letterSpacing: 2
                }
            }
            // scene tabs
            Row {
                x: 470; anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                Repeater {
                    model: win.scenes
                    Item {
                        width: 118; height: 42
                        property bool active: index === win.sceneIndex
                        Shape {
                            anchors.fill: parent
                            ShapePath {
                                strokeColor: parent.parent.active ? theme.cyan : theme.grid
                                strokeWidth: 1
                                fillColor: parent.parent.active ? Qt.rgba(0.22, 0.91, 1, 0.14) : Qt.rgba(1, 1, 1, 0.02)
                                startX: 8; startY: 0
                                PathLine { x: 118; y: 0 }
                                PathLine { x: 110; y: 42 }
                                PathLine { x: 0; y: 42 }
                                PathLine { x: 8; y: 0 }
                            }
                        }
                        Text {
                            anchors.centerIn: parent
                            text: (index + 1) + " " + modelData.title
                            color: parent.active ? theme.textBright : theme.textDim
                            font.family: theme.mono; font.pixelSize: 11; font.bold: parent.active; font.letterSpacing: 0.5
                        }
                        Rectangle {
                            visible: parent.active
                            anchors.bottom: parent.bottom; x: 6
                            width: (parent.width - 14) * (win.touring ? win.tourProgress : 1); height: 3
                            color: theme.cyan
                        }
                        MouseArea { anchors.fill: parent; onClicked: win.go(index) }
                    }
                }
            }
            // source selector + clock
            Row {
                anchors.right: parent.right; anchors.rightMargin: 22
                anchors.verticalCenter: parent.verticalCenter
                spacing: 14
                Row {
                    spacing: 4
                    anchors.verticalCenter: parent.verticalCenter
                    Repeater {
                        model: radar.sourceList
                        Rectangle {
                            width: 70; height: 26
                            property bool on: radar.sourceName === modelData
                            color: on ? Qt.rgba(1, 0.70, 0.25, 0.20) : "transparent"
                            border.color: on ? theme.amber : theme.grid; border.width: 1
                            Text {
                                anchors.centerIn: parent
                                text: modelData
                                color: parent.on ? theme.amber : theme.textDim
                                font.family: theme.mono; font.pixelSize: 11; font.bold: parent.on
                            }
                            MouseArea { anchors.fill: parent; onClicked: radar.setSource(modelData) }
                        }
                    }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    Text {
                        id: clock
                        color: theme.cyan; font.family: theme.mono; font.pixelSize: 18; font.bold: true
                        Timer {
                            interval: 250; running: true; repeat: true; triggeredOnStart: true
                            onTriggered: clock.text = new Date().toISOString().substr(11, 8) + "Z"
                        }
                    }
                    Text {
                        text: radar.fps.toFixed(1) + " FPS · F" + radar.frameNumber
                        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
                    }
                }
            }
        }

        // ---- scenes ----
        Item {
            id: sceneArea
            x: 24; y: 92; width: 1872; height: 920

            Slot { anchors.fill: parent; current: win.sceneIndex === 0; OpsScene { anchors.fill: parent; trackModel: tracksLM } }
            Slot { anchors.fill: parent; current: win.sceneIndex === 1; PpiScene { anchors.fill: parent; trackModel: tracksLM } }
            Slot { anchors.fill: parent; current: win.sceneIndex === 2; RdScene { anchors.fill: parent; smoothTexture: win.smoothTextures } }
            Slot { anchors.fill: parent; current: win.sceneIndex === 3; WaterfallScene { anchors.fill: parent; smoothTexture: win.smoothTextures } }
            Slot { anchors.fill: parent; current: win.sceneIndex === 4; MapScene { anchors.fill: parent; trackModel: tracksLM } }
            Slot { anchors.fill: parent; current: win.sceneIndex === 5; AgcScene { anchors.fill: parent } }
            Slot { anchors.fill: parent; current: win.sceneIndex === 6; AntennaScene { anchors.fill: parent } }
            Slot { anchors.fill: parent; current: win.sceneIndex === 7; SystemsScene { anchors.fill: parent } }
        }

        // ---- footer ----
        Item {
            x: 24; y: 1024; width: 1872; height: 44
            Rectangle { width: parent.width; height: 1; color: theme.line }
            Row {
                y: 12; spacing: 26
                Repeater {
                    model: [["◂ ▸", "SCENE"], ["1-8", "JUMP"], ["SPACE", win.touring ? "TOUR ON" : "TOUR OFF"],
                            ["M D R", "SOURCE"], ["T", "ADD TARGET"], ["I", win.smoothTextures ? "SMOOTH" : "RAW BINS"],
                            ["F", "FULLSCREEN"], ["Q", "QUIT"]]
                    Row {
                        spacing: 6
                        Rectangle {
                            width: keyTxt.width + 12; height: 20
                            color: "transparent"; border.color: theme.gridHi; border.width: 1
                            Text { id: keyTxt; anchors.centerIn: parent; text: modelData[0]; color: theme.cyan; font.family: theme.mono; font.pixelSize: 11; font.bold: true }
                        }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: modelData[1]; color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
                    }
                }
            }
            Text {
                anchors.right: parent.right; y: 14
                text: "FRAMES ▸ " + radar.sourceTag + "   ·   TRACKS ▸ " + radar.trackTag
                color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
            }
        }

        // ---- intro ----
        Rectangle {
            id: intro
            anchors.fill: parent
            color: theme.bg
            visible: opacity > 0
            opacity: win.introDone ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: 600 } }
            Column {
                anchors.centerIn: parent
                spacing: 18
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "AERIS-10"
                    color: theme.textBright; font.family: theme.mono; font.pixelSize: 96; font.bold: true; font.letterSpacing: 18
                }
                Text {
                    id: bootLine
                    anchors.horizontalCenter: parent.horizontalCenter
                    property string full: "> INITIALIZING SIGNAL CHAIN . . . DDC . MATCHED FILTER . DOPPLER . CFAR . ONLINE"
                    property int n: 0
                    text: full.substring(0, n) + (n < full.length ? "█" : "")
                    color: theme.green; font.family: theme.mono; font.pixelSize: 20
                    NumberAnimation on n { from: 0; to: bootLine.full.length; duration: 2200; running: !win.introDone }
                }
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: 900; height: 4; color: theme.grid
                    Rectangle {
                        height: parent.height; color: theme.cyan
                        NumberAnimation on width { from: 0; to: 900; duration: 2400; running: !win.introDone }
                    }
                }
            }
            Timer { interval: 2800; running: !win.introDone; onTriggered: win.introDone = true }
            MouseArea { anchors.fill: parent; enabled: !win.introDone; onClicked: win.introDone = true }
        }
    }

    // ---- CRT overlay in window pixels (not scaled with the stage -> no moire) ----
    Image {
        anchors.fill: parent
        z: 10
        source: "image://live/scanlines/0"
        fillMode: Image.Tile
        smooth: false
        opacity: 0.30
    }
    Shape {
        anchors.fill: parent
        z: 10
        ShapePath {
            strokeColor: "transparent"
            fillGradient: RadialGradient {
                centerX: win.width / 2; centerY: win.height / 2
                centerRadius: Math.hypot(win.width, win.height) * 0.6
                focalX: centerX; focalY: centerY
                GradientStop { position: 0.55; color: "transparent" }
                GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.55) }
            }
            startX: 0; startY: 0
            PathLine { x: win.width; y: 0 }
            PathLine { x: win.width; y: win.height }
            PathLine { x: 0; y: win.height }
            PathLine { x: 0; y: 0 }
        }
    }
}
