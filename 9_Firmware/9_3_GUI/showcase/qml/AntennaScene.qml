// Scene 07: 16 x 32 phased-array pattern: live electronic beam steering.
import QtQuick

Item {
    id: root
    readonly property var st: radar.antennaStats

    Panel {
        x: 0; y: 0; width: 1100; height: 920
        title: "ARRAY PATTERN // POLAR CUTS"; code: "07-A"
        source: "showcase.antenna (model of 5_Simulations/array_pattern_Kaiser25dB_like.py)"
        accent: theme.violet
        PolarPattern {
            anchors.fill: parent
            anchors.topMargin: 40
            seriesA: radar.patternE
            seriesB: radar.patternH
            steerDeg: radar.steerDeg
            floorDb: root.st.floorDb
        }
        Column {
            x: 8; y: 0; spacing: 6
            Row { spacing: 8; Rectangle { width: 18; height: 3; color: theme.cyan; anchors.verticalCenter: parent.verticalCenter }
                  Text { text: "E-PLANE (φ=0°), STEERED θ₀ = " + radar.steerDeg.toFixed(1) + "°"; color: theme.text; font.family: theme.mono; font.pixelSize: 13 } }
            Row { spacing: 8; Rectangle { width: 18; height: 3; color: theme.amber; anchors.verticalCenter: parent.verticalCenter }
                  Text { text: "H-PLANE (φ=90°), BORESIGHT"; color: theme.text; font.family: theme.mono; font.pixelSize: 13 } }
        }
    }

    Panel {
        x: 1116; y: 0; width: 756; height: 560
        title: "GAIN HEATMAP // θ x φ"; code: "07-B"
        accent: theme.violet
        Chart {
            anchors.fill: parent
            anchors.rightMargin: 78
            xTitle: "THETA (deg)"
            yTitle: "PHI (deg)"
            xTicks: ticks(6, 0, 90, 0, "")
            yTicks: ticks(6, -90, 90, 0, "")
            Image {
                anchors.fill: parent
                source: "image://live/antenna/" + radar.antennaRev
                cache: false
                smooth: true
            }
        }
        ColorBar {
            anchors.right: parent.right
            height: parent.height - 30
            lut: "spectral"
            topLabel: "0"
            bottomLabel: root.st.floorDb.toFixed(0)
        }
    }

    Panel {
        x: 1116; y: 572; width: 756; height: 348
        title: "BEAM PARAMETERS"; code: "07-C"
        accent: theme.amber
        Grid {
            anchors.fill: parent
            columns: 3; spacing: 12
            StatTile { width: 230; label: "STEER θ₀"; value: radar.steerDeg.toFixed(1); unit: "°"; level: "warn" }
            StatTile { width: 230; label: "HPBW E-PLANE"; value: root.st.hpbwE.toFixed(2); unit: "°" }
            StatTile { width: 230; label: "HPBW H-PLANE"; value: root.st.hpbwH.toFixed(2); unit: "°" }
            StatTile { width: 230; label: "PEAK SIDELOBE"; value: root.st.pslE.toFixed(1); unit: "dB" }
            StatTile { width: 230; label: "ELEMENTS"; value: root.st.rows + "x" + root.st.cols }
            StatTile { width: 230; label: "CARRIER"; value: root.st.freqGHz.toFixed(1); unit: "GHz" }
            StatTile { width: 230; label: "TAPER"; value: "KAISER"; unit: "β=" + root.st.beta; big: true }
            StatTile { width: 230; label: "BEAMFORMER"; value: "ADAR1000"; big: true }
            StatTile { width: 230; label: "FLOOR"; value: root.st.floorDb.toFixed(0); unit: "dB" }
        }
    }
}
