// Interactive geo map: web-mercator tiles (image://tiles, cached, optional) + vector overlay.
// Drag = pan, wheel / double-click = zoom, right-click = context menu, click a target = select.
import QtQuick
import QtQuick.Shapes
import QtQuick.Effects

Item {
    id: map
    clip: true
    property real centerLat: 0
    property real centerLon: 0
    property real zoom: prefs.mapZoom
    property string basemap: prefs.basemap
    property bool follow: false
    property real hoverLat: NaN
    property real hoverLon: NaN
    signal contextRequested(real lat, real lon, real x, real y)

    readonly property var site: radar.site
    readonly property int maxZoom: 19
    readonly property int tz: Math.max(0, Math.min(maxZoom, Math.floor(zoom)))
    readonly property real tscale: Math.pow(2, zoom - tz)
    readonly property real world: 256 * Math.pow(2, zoom)
    readonly property real cxw: lonToX(centerLon)
    readonly property real cyw: latToY(centerLat)
    readonly property real mpp: 156543.03392 * Math.cos(centerLat * Math.PI / 180) / Math.pow(2, zoom)

    function lonToX(lon) { return (lon + 180) / 360 * world; }
    function latToY(lat) {
        var s = Math.sin(Math.max(-85.05, Math.min(85.05, lat)) * Math.PI / 180);
        return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * world;
    }
    function xToLon(x) { return x / world * 360 - 180; }
    function yToLat(y) { var n = Math.PI - 2 * Math.PI * y / world; return 180 / Math.PI * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n))); }
    function sx(lon) { return lonToX(lon) - cxw + width / 2; }
    function sy(lat) { return latToY(lat) - cyw + height / 2; }
    function geoAt(px, py) { return { lat: yToLat(py - height / 2 + cyw), lon: xToLon(px - width / 2 + cxw) }; }

    function centerOn(lat, lon) { centerLat = lat; centerLon = lon; }
    function centerOnSite() { follow = false; centerOn(site.lat, site.lon); }
    function zoomAt(newZoom, px, py) {
        newZoom = Math.max(3, Math.min(maxZoom, newZoom));
        var g = geoAt(px, py);
        prefs.mapZoom = newZoom;   // updates world/cxw via bindings
        var w = 256 * Math.pow(2, newZoom);
        var gx = (g.lon + 180) / 360 * w;
        var s = Math.sin(g.lat * Math.PI / 180);
        var gy = (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * w;
        centerLon = (gx - (px - width / 2)) / w * 360 - 180;
        var n = Math.PI - 2 * Math.PI * (gy - (py - height / 2)) / w;
        centerLat = 180 / Math.PI * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
    }
    function distBearing(lat, lon) {
        var R = 6371000, p1 = site.lat * Math.PI / 180, p2 = lat * Math.PI / 180;
        var dp = p2 - p1, dl = (lon - site.lon) * Math.PI / 180;
        var a = Math.sin(dp / 2) * Math.sin(dp / 2) + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
        var d = 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
        var y = Math.sin(dl) * Math.cos(p2), x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
        return { d: d, b: (Math.atan2(y, x) * 180 / Math.PI + 360) % 360 };
    }

    Component.onCompleted: centerOn(site.lat, site.lon)
    Connections {
        target: tracks
        function onSelectionChanged() {
            if (map.follow && tracks.selected.lat !== undefined && tracks.selected.lat !== 0)
                map.centerOn(tracks.selected.lat, tracks.selected.lon);
        }
    }

    Rectangle { anchors.fill: parent; color: "#050c10" }

    // ---- basemap tiles --------------------------------------------------
    Item {
        id: tileLayer
        anchors.fill: parent
        visible: map.basemap !== "none"
        // MultiEffect is a shader effect: unavailable on the software scene graph
        layer.enabled: visible && GraphicsInfo.api !== GraphicsInfo.Software
        layer.effect: MultiEffect {
            saturation: -0.65
            brightness: -prefs.mapDim * 0.6
            contrast: 0.1
            colorization: 0.18
            colorizationColor: theme.cyan
        }
        Repeater {
            model: {
                if (map.basemap === "none" || map.width <= 0) return [];
                var z = map.tz, n = 1 << z, size = 256 * map.tscale;
                var left = map.cxw - map.width / 2, top = map.cyw - map.height / 2;
                var x0 = Math.floor(left / size), x1 = Math.floor((left + map.width) / size);
                var y0 = Math.max(0, Math.floor(top / size)), y1 = Math.min(n - 1, Math.floor((top + map.height) / size));
                var out = [];
                for (var x = x0; x <= x1; ++x)
                    for (var y = y0; y <= y1; ++y)
                        out.push({ id: map.basemap + "/" + z + "/" + (((x % n) + n) % n) + "/" + y,
                                   px: x * size - left, py: y * size - top, size: size });
                return out;
            }
            Image {
                required property var modelData
                x: Math.floor(modelData.px); y: Math.floor(modelData.py)
                width: Math.ceil(modelData.size) + 1; height: width
                // '#1' once the tile is in memory: only this tile reloads when it arrives
                source: "image://tiles/" + modelData.id + "#" + ((tileStore.rev, tileStore.ready(modelData.id)) ? 1 : 0)
                cache: true
                smooth: true
            }
        }
    }
    Rectangle {   // keep the overlay readable on bright imagery
        anchors.fill: parent
        visible: map.basemap !== "none"
        color: theme.bg
        opacity: prefs.mapDim * 0.5
    }

    // ---- graticule (always; denser when offline) ------------------------
    Shape {
        preferredRendererType: Shape.CurveRenderer
        anchors.fill: parent
        ShapePath {
            strokeColor: map.basemap === "none" ? theme.grid : Qt.rgba(0.11, 0.33, 0.40, 0.35)
            strokeWidth: 1; fillColor: "transparent"
            PathMultiline {
                paths: {
                    var out = [];
                    var g0 = map.geoAt(0, map.height), g1 = map.geoAt(map.width, 0);
                    var span = Math.max(g1.lon - g0.lon, 1e-6);
                    var steps = [0.0005, 0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10];
                    var st = steps[steps.length - 1];
                    for (var i = 0; i < steps.length; ++i) if (span / steps[i] <= 8) { st = steps[i]; break; }
                    for (var lon = Math.ceil(g0.lon / st) * st; lon <= g1.lon; lon += st)
                        out.push([Qt.point(map.sx(lon), 0), Qt.point(map.sx(lon), map.height)]);
                    for (var lat = Math.ceil(g0.lat / st) * st; lat <= g1.lat; lat += st)
                        out.push([Qt.point(0, map.sy(lat)), Qt.point(map.width, map.sy(lat))]);
                    return out;
                }
            }
        }
    }

    // ---- coverage + range rings ----------------------------------------
    readonly property real siteX: sx(site.lon)
    readonly property real siteY: sy(site.lat)
    readonly property real covPx: prefs.coverageKm * 1000 / mpp
    Shape {
        preferredRendererType: Shape.CurveRenderer
        anchors.fill: parent
        ShapePath {
            strokeColor: Qt.rgba(1, 0.32, 0.32, 0.25); strokeWidth: 1; fillColor: "transparent"
            strokeStyle: ShapePath.DashLine; dashPattern: [4, 6]
            PathMultiline {
                paths: {
                    var out = [], step = 500, n = Math.floor(prefs.coverageKm * 1000 / step);
                    for (var k = 1; k <= n; ++k) {
                        var rr = k * step / map.mpp, ring = [];
                        if (k * step >= prefs.coverageKm * 1000) break;
                        for (var a = 0; a <= 360; a += 4)
                            ring.push(Qt.point(map.siteX + rr * Math.sin(a * Math.PI / 180), map.siteY - rr * Math.cos(a * Math.PI / 180)));
                        out.push(ring);
                    }
                    return out;
                }
            }
        }
        ShapePath {
            strokeColor: "#FF5252"; strokeWidth: 1.6
            fillColor: Qt.rgba(1, 0.32, 0.32, 0.05)
            PathAngleArc { centerX: map.siteX; centerY: map.siteY; radiusX: map.covPx; radiusY: radiusX; startAngle: 0; sweepAngle: 360 }
        }
        ShapePath {   // boresight
            strokeColor: Qt.rgba(0.30, 1.0, 0.6, 0.6); strokeWidth: 1.2; fillColor: "transparent"
            strokeStyle: ShapePath.DashLine; dashPattern: [6, 4]
            startX: map.siteX; startY: map.siteY
            PathLine {
                x: map.siteX + map.covPx * Math.sin(map.site.heading * Math.PI / 180)
                y: map.siteY - map.covPx * Math.cos(map.site.heading * Math.PI / 180)
            }
        }
    }
    Text {
        x: map.siteX + map.covPx * 0.7071 + 6; y: map.siteY - map.covPx * 0.7071 - 18
        text: qsTr("COVERAGE %1 km").arg(prefs.coverageKm.toFixed(2))
        color: "#FF8A80"; font.family: theme.mono; font.pixelSize: 11
    }

    // ---- trails ----------------------------------------------------------
    Repeater {
        model: tracks
        Shape {
            preferredRendererType: Shape.CurveRenderer
            id: trailShape
            required property var trail
            required property string color
            anchors.fill: parent
            ShapePath {
                strokeColor: trailShape.color; strokeWidth: 2; fillColor: "transparent"
                joinStyle: ShapePath.RoundJoin; capStyle: ShapePath.RoundCap
                PathPolyline {
                    path: {
                        var out = [];
                        for (var i = 0; i < trail.length; ++i)
                            out.push(Qt.point(map.sx(trail[i].lon), map.sy(trail[i].lat)));
                        return out;
                    }
                }
            }
        }
    }

    // ---- radar site ------------------------------------------------------
    Item {
        x: map.siteX; y: map.siteY
        Rectangle { x: -9; y: -9; width: 18; height: 18; radius: 9; color: "#FF5252"; border.color: "white"; border.width: 2 }
        Rectangle {
            x: -20; y: -20; width: 40; height: 40; radius: 20
            color: "transparent"; border.color: "#FF5252"; border.width: 1
            SequentialAnimation on scale {
                loops: Animation.Infinite
                NumberAnimation { from: 0.6; to: 1.6; duration: 1800; easing.type: Easing.OutCubic }
            }
            SequentialAnimation on opacity {
                loops: Animation.Infinite
                NumberAnimation { from: 0.9; to: 0.0; duration: 1800 }
            }
        }
        Text { x: 14; y: 6; text: "AERIS-10 · " + (map.site.source === "GPS" ? qsTr("GPS") : qsTr("MANUAL")); color: theme.textBright; font.family: theme.mono; font.pixelSize: 11; font.bold: true }
    }

    // ---- targets ---------------------------------------------------------
    Repeater {
        model: tracks
        Item {
            id: tgt
            required property int key
            required property string label
            required property string clsLabel
            required property real lat
            required property real lon
            required property real snr
            required property string color
            readonly property bool sel: key === tracks.selectedKey
            x: map.sx(lon); y: map.sy(lat)
            z: sel ? 3 : 2
            Behavior on x { NumberAnimation { duration: 450 } }
            Behavior on y { NumberAnimation { duration: 450 } }
            readonly property real rad: Math.max(5, Math.min(11, 5 + snr / 5))
            Rectangle {
                x: -tgt.rad; y: -tgt.rad; width: 2 * tgt.rad; height: width; radius: tgt.rad
                color: tgt.color; opacity: 0.88
                border.color: tgt.sel ? theme.amber : "white"; border.width: tgt.sel ? 3 : 1
            }
            Text {
                x: tgt.rad + 4; y: -tgt.rad - 4
                text: tgt.label + " " + tgt.clsLabel.toUpperCase()
                color: tgt.sel ? theme.amber : theme.text
                font.family: theme.mono; font.pixelSize: 11; font.bold: tgt.sel
                style: Text.Outline; styleColor: "#000000"
            }
        }
    }

    // ---- interaction -----------------------------------------------------
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        preventStealing: true
        property real lastX: 0
        property real lastY: 0
        property bool dragged: false
        cursorShape: pressed && dragged ? Qt.ClosedHandCursor : Qt.CrossCursor
        onPressed: function(ev) { lastX = ev.x; lastY = ev.y; dragged = false; }
        onPositionChanged: function(ev) {
            var g = map.geoAt(ev.x, ev.y);
            map.hoverLat = g.lat; map.hoverLon = g.lon;
            if (!(ev.buttons & Qt.LeftButton)) return;
            var dx = ev.x - lastX, dy = ev.y - lastY;
            if (!dragged && Math.hypot(dx, dy) < 3) return;
            dragged = true;
            map.follow = false;
            var c = map.geoAt(map.width / 2 - dx, map.height / 2 - dy);
            map.centerOn(c.lat, c.lon);
            lastX = ev.x; lastY = ev.y;
        }
        onExited: { map.hoverLat = NaN; map.hoverLon = NaN; }
        onClicked: function(ev) {
            if (ev.button === Qt.RightButton) {
                var g = map.geoAt(ev.x, ev.y);
                map.contextRequested(g.lat, g.lon, ev.x, ev.y);
                return;
            }
            if (dragged) return;
            var best = -1, bestD = 18;
            for (var i = 0; i < probe.count; ++i) {
                var it = probe.itemAt(i);
                if (!it) continue;
                var d = Math.hypot(map.sx(it.lon) - ev.x, map.sy(it.lat) - ev.y);
                if (d < bestD) { bestD = d; best = it.key; }
            }
            tracks.select(best);
        }
        onDoubleClicked: function(ev) { if (ev.button === Qt.LeftButton) map.zoomAt(map.zoom + 1, ev.x, ev.y); }
        onWheel: function(ev) { map.zoomAt(map.zoom + (ev.angleDelta.y > 0 ? 0.5 : -0.5), ev.x, ev.y); }
    }
    Repeater {
        id: probe
        model: tracks
        Item { required property int key; required property real lat; required property real lon; visible: false }
    }

    // ---- chrome: north arrow, scale bar, readout, attribution --------------
    Item {
        x: map.width - 48; y: 14
        Shape {
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: theme.amber; fillColor: theme.amber; strokeWidth: 1
                startX: 14; startY: 0
                PathLine { x: 23; y: 26 }
                PathLine { x: 14; y: 21 }
                PathLine { x: 5; y: 26 }
                PathLine { x: 14; y: 0 }
            }
        }
        Text { x: 9; y: 28; text: qsTr("N"); color: theme.amber; font.family: theme.mono; font.pixelSize: 13; font.bold: true }
    }
    Item {
        id: scaleBar
        readonly property var nice: {
            var target = 140 * map.mpp, steps = [10, 20, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10000, 20000, 50000];
            var m = steps[0];
            for (var i = 0; i < steps.length; ++i) if (steps[i] <= target) m = steps[i];
            return m;
        }
        readonly property real len: nice / map.mpp
        x: 16; y: map.height - 40
        Rectangle { width: scaleBar.len; height: 4; color: theme.textBright }
        Rectangle { width: scaleBar.len / 2; height: 4; color: theme.bg; border.color: theme.textBright; border.width: 1 }
        Text { y: 8; text: "0"; color: theme.text; font.family: theme.mono; font.pixelSize: 11 }
        Text { x: scaleBar.len - width; y: 8; text: scaleBar.nice >= 1000 ? qsTr("%1 km").arg(scaleBar.nice / 1000) : qsTr("%1 m").arg(scaleBar.nice); color: theme.text; font.family: theme.mono; font.pixelSize: 11 }
    }
    Rectangle {
        visible: !isNaN(map.hoverLat)
        x: 16; y: 14
        width: hoverText.implicitWidth + 16; height: hoverText.implicitHeight + 10
        color: "#0b151bE0"; border.color: theme.cyanDim
        Text {
            id: hoverText
            x: 8; y: 5
            readonly property var db: isNaN(map.hoverLat) ? ({ d: 0, b: 0 }) : map.distBearing(map.hoverLat, map.hoverLon)
            text: map.hoverLat.toFixed(6) + "°  " + map.hoverLon.toFixed(6) + "°\n"
                  + qsTr("%1  %2° from site").arg(db.d >= 1000 ? qsTr("%1 km").arg((db.d / 1000).toFixed(2)) : qsTr("%1 m").arg(db.d.toFixed(0))).arg(db.b.toFixed(1))
            color: theme.textBright; font.family: theme.mono; font.pixelSize: 11
        }
    }
    Text {
        anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 4
        text: {
            var list = radar.basemaps;
            for (var i = 0; i < list.length; ++i)
                if (list[i].key === map.basemap) return list[i].attribution + (radar.tilesOnline ? "" : "  · " + qsTr("OFFLINE (cache)"));
            return qsTr("OFFLINE GRID");
        }
        color: theme.textDim; font.family: theme.mono; font.pixelSize: 10
        style: Text.Outline; styleColor: "#000000"
    }
}
