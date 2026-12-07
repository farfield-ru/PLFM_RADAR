// Antenna mount (ESP32 stepper rotator on WiFi): link, motor power, status, jog / zero.
import QtQuick
import QtQuick.Layouts

Panel {
    id: root
    title: qsTr("ANTENNA MOUNT"); code: "10-H"
    accent: mount.linked ? theme.green : theme.cyan
    hazard: mount.state === "lost"

    signal zeroRequested()

    readonly property bool canJog: mount.linked && mount.motorOn && !radar.running
    readonly property var stateLabels: ({
        "off": qsTr("OFF"), "searching": qsTr("SEARCHING"), "connecting": qsTr("CONNECTING"),
        "linked": qsTr("LINKED"), "lost": qsTr("NO RESPONSE")
    })
    readonly property var mountStateLabels: ({
        "IDLE": qsTr("IDLE"), "TRACK": qsTr("FOLLOWING BEAM"), "HOLD": qsTr("HOLDING"),
        "LOST": qsTr("STOPPED (NO LINK)"), "BUSY": qsTr("CONTROLLED BY ANOTHER CONSOLE")
    })
    function deg(v) { return isNaN(v) ? "--" : qsTr("%1°").arg(v.toFixed(1)); }

    component Stat: Column {
        property string k: ""
        property string v: ""
        property color vc: theme.textBright
        Layout.fillWidth: true
        spacing: 1
        Text { text: parent.k; color: theme.textDim; font.family: theme.mono; font.pixelSize: 10; font.letterSpacing: 1 }
        Text { text: parent.v; color: parent.vc; font.family: theme.mono; font.pixelSize: 13; font.bold: true }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 8

        FieldRow {
            label: qsTr("Follow the beam")
            hint: qsTr("drive the mount from this console")
            AToggle { checked: prefs.mountEnabled; onToggled: prefs.mountEnabled = checked }
        }
        FieldRow {
            label: qsTr("Mount address")
            hint: mount.discoveredHost !== ""
                  ? qsTr("found %1 at %2").arg(mount.name).arg(mount.discoveredHost)
                  : qsTr("empty = find automatically")
            AField {
                Layout.fillWidth: true
                text: prefs.mountHost
                placeholderText: qsTr("auto")
                onEditingFinished: prefs.mountHost = text.trim()
            }
        }
        FieldRow {
            label: qsTr("Motor power")
            hint: qsTr("off = driver released, antenna turns freely")
            AToggle { checked: prefs.mountMotor; onToggled: prefs.mountMotor = checked }
        }

        Rectangle { Layout.fillWidth: true; height: 1; color: theme.grid }

        GridLayout {
            Layout.fillWidth: true
            columns: 3; columnSpacing: 10; rowSpacing: 6
            Stat {
                k: qsTr("LINK"); v: root.stateLabels[mount.state] || mount.state
                vc: mount.linked ? theme.green : mount.state === "lost" ? theme.red : theme.amber
            }
            Stat {
                k: qsTr("MOUNT"); v: mount.linked ? (root.mountStateLabels[mount.mountState] || mount.mountState) : "--"
                vc: mount.mountState === "BUSY" ? theme.amber : theme.textBright
            }
            Stat { k: qsTr("MOTOR"); v: mount.linked ? (mount.motorOn ? qsTr("ON") : qsTr("RELEASED")) : "--" }
            Stat { k: qsTr("ANGLE"); v: mount.linked ? root.deg(mount.angle) : "--" }
            Stat { k: qsTr("AZIMUTH"); v: mount.linked ? root.deg((radar.site.heading + mount.angle) % 360) : "--" }
            Stat {
                k: qsTr("ERROR"); v: mount.linked && mount.mountState === "TRACK" ? qsTr("%1°").arg(mount.error.toFixed(2)) : "--"
                vc: Math.abs(mount.error) > 2 ? theme.amber : theme.textBright
            }
            Stat { k: qsTr("SPEED"); v: mount.linked ? qsTr("%1°/s").arg(mount.speed.toFixed(1)) : "--" }
            Stat { k: qsTr("ROUND TRIP"); v: mount.linked ? qsTr("%1 ms").arg(mount.rttMs.toFixed(0)) : "--" }
            Stat { k: qsTr("WIFI"); v: mount.linked ? qsTr("%1 dBm").arg(mount.rssi) : "--" }
        }

        Rectangle { Layout.fillWidth: true; height: 1; color: theme.grid }

        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            enabled: root.canJog
            Repeater {
                model: [-10, -1, 1, 10]
                AButton {
                    required property var modelData
                    compact: true
                    text: (modelData > 0 ? "+" : "−") + Math.abs(modelData) + "°"
                    tip: qsTr("Turn the antenna by this angle")
                    onClicked: mount.jog(modelData)
                }
            }
            Item { Layout.fillWidth: true }
            AButton {
                compact: true; accent: theme.amber
                text: qsTr("ZERO")
                tip: qsTr("The antenna now points at the site heading")
                onClicked: root.zeroRequested()
            }
        }
        Text {
            Layout.fillWidth: true
            Layout.fillHeight: true
            wrapMode: Text.Wrap
            elide: Text.ElideRight
            text: qsTr("While the radar runs, the mount follows the PPI beam: it turns at the rotation period in ROTATE and points at the site heading in FIXED. STOP holds it in place. To align, stop the radar, jog until the antenna points at the site heading, then press ZERO.")
            color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
        }
    }
}
