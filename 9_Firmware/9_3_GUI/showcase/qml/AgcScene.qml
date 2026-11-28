// Scene 06: AGC inner loop: strip charts (gain / peak / saturation / RMS) + gauges.
import QtQuick

Item {
    id: root
    readonly property string agcSrc: "v7.agc_sim.process_agc_frame ◂ " + radar.sourceName + " frame I/Q"
    readonly property var now: radar.agcNow

    component Strip: Panel {
        id: strip
        property alias chart: ch
        property var values: []
        property color traceColor: theme.cyan
        property bool stepped: false
        property bool filled: false
        property var refLines: []          // [{pos, color, label}]
        property string readout: ""
        property var yTicksIn: []
        height: 220; width: 1300
        Chart {
            id: ch
            anchors.fill: parent
            bottomPad: 22
            yTicks: strip.yTicksIn
            xTicks: ch.ticks(8, -radar.agcHistory, 0, 0, "")
            Repeater {
                model: strip.refLines
                Item {
                    width: ch.plot.width; height: ch.plot.height
                    Rectangle {
                        y: ch.plot.height - modelData.pos * ch.plot.height
                        width: parent.width; height: 1.5
                        color: modelData.color; opacity: 0.8
                    }
                    Text {
                        x: parent.width - width - 6
                        y: ch.plot.height - modelData.pos * ch.plot.height - height - 1
                        text: modelData.label; color: modelData.color
                        font.family: theme.mono; font.pixelSize: 11
                    }
                }
            }
            LineTrace {
                anchors.fill: parent
                values: strip.values
                capacity: radar.agcHistory
                color: strip.traceColor
                stepped: strip.stepped
                filled: strip.filled
                lineWidth: 1.8
            }
        }
        Text {
            anchors.right: parent.right; anchors.rightMargin: 120
            y: 8
            text: strip.readout
            color: strip.traceColor; font.family: theme.mono; font.pixelSize: 15; font.bold: true
        }
    }

    Strip {
        x: 0; y: 0
        title: "FPGA AGC GAIN (INNER LOOP)"; code: "06-A"
        source: root.agcSrc
        values: radar.agcGain
        stepped: true
        traceColor: theme.cyan
        yTicksIn: [{ pos: 0, label: "-7" }, { pos: 0.5, label: "0" }, { pos: 1, label: "+7" }]
        refLines: [{ pos: 0.0, color: theme.red, label: "MAX ATTEN" }, { pos: 1.0, color: theme.red, label: "MAX AMP" }]
        readout: "GAIN " + (root.now.gain > 0 ? "+" : "") + root.now.gain
    }
    Strip {
        x: 0; y: 233
        title: "PEAK MAGNITUDE (PRE-GAIN, 8-BIT)"; code: "06-B"
        source: root.agcSrc
        values: radar.agcPeak
        traceColor: theme.amber
        yTicksIn: [{ pos: 0, label: "0" }, { pos: 0.5, label: "128" }, { pos: 1, label: "255" }]
        refLines: [{ pos: radar.agcTarget / 255, color: theme.green, label: "TARGET " + radar.agcTarget }]
        readout: "PEAK " + root.now.peak
    }
    Strip {
        x: 0; y: 466
        title: "SATURATION COUNT (POST-GAIN)"; code: "06-C"
        source: root.agcSrc
        values: radar.agcSat
        filled: true
        traceColor: theme.red
        yTicksIn: [{ pos: 0, label: "0" }, { pos: 0.5, label: (radar.agcSatScale / 2).toFixed(0) }, { pos: 1, label: radar.agcSatScale.toFixed(0) }]
        readout: "SAT " + root.now.sat
        hazard: root.now.sat > 0
    }
    Strip {
        x: 0; y: 699; height: 221
        title: "POST-GAIN RMS LEVEL"; code: "06-D"
        source: root.agcSrc
        values: radar.agcRms
        filled: true
        traceColor: theme.violet
        yTicksIn: [{ pos: 0, label: "0" }, { pos: 0.5, label: (radar.agcRmsScale / 2).toFixed(0) }, { pos: 1, label: radar.agcRmsScale.toFixed(0) }]
        readout: "RMS " + root.now.rms
    }

    Panel {
        x: 1316; y: 0; width: 556; height: 440
        title: "LOOP STATE"; code: "06-E"
        accent: theme.amber
        Gauge {
            x: 0; y: 0; width: parent.width / 2; height: 250
            minValue: -7; maxValue: 7; segments: 14
            value: root.now.gain
            valueText: (root.now.gain > 0 ? "+" : "") + root.now.gain
            label: "GAIN SHIFT"
        }
        Gauge {
            x: parent.width / 2; y: 0; width: parent.width / 2; height: 250
            minValue: 0; maxValue: 255; segments: 16
            value: root.now.peak
            warnAbove: 254
            color: theme.amber
            label: "PEAK / " + radar.agcTarget
        }
        Grid {
            x: 0; y: 268; width: parent.width
            columns: 2; spacing: 12
            StatTile { width: 258; label: "MODE"; value: root.now.enabled ? "AUTO" : "MANUAL"; level: root.now.enabled ? "ok" : "idle" }
            StatTile {
                width: 258; label: "TOTAL SATURATIONS"; value: root.now.satTotal
                level: root.now.satTotal > 10 ? "bad" : (root.now.satTotal > 0 ? "warn" : "ok")
            }
        }
    }
    Panel {
        x: 1316; y: 452; width: 556; height: 468
        title: "AGC REGISTERS (0x28-0x2C)"; code: "06-F"
        source: "v7.agc_sim.AGCConfig defaults"
        Grid {
            anchors.fill: parent
            columns: 2; spacing: 12
            StatTile { width: 258; label: "0x29 TARGET"; value: radar.agcConfig.target }
            StatTile { width: 258; label: "0x2A ATTACK"; value: radar.agcConfig.attack; unit: "step" }
            StatTile { width: 258; label: "0x2B DECAY"; value: radar.agcConfig.decay; unit: "step" }
            StatTile { width: 258; label: "0x2C HOLDOFF"; value: radar.agcConfig.holdoff; unit: "frames" }
            StatTile { width: 258; label: "HOLDOFF CTR"; value: root.now.holdoff }
            StatTile { width: 258; label: "HISTORY"; value: radar.agcHistory; unit: "samples" }
        }
    }
}
