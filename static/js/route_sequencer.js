function _startStopIcon(label, bg) {
    return L.divIcon({
        className: '',
        html: '<div style="background:' + bg + ';color:#fff;border-radius:4px;width:32px;height:32px;text-align:center;line-height:32px;font-size:13px;font-weight:bold;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.3)">' + label + '</div>',
        iconSize: [32, 32],
        iconAnchor: [16, 16]
    });
}

function initRouteMap(mapId, waypoints, options) {
    options = options || {};
    var map = L.map(mapId).setView([25.2854, 51.5310], 12);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors'
    }).addTo(map);

    var markers = [];
    var iconColors = { pickup: '#007bff', dropoff: '#dc3545', both: '#28a745' };

    if (options.startStop) {
        var ss = options.startStop;
        if (ss.start_lat) {
            var m = L.marker([ss.start_lat, ss.start_lng], { icon: _startStopIcon('S', '#28a745') })
                .addTo(map).bindPopup('<b>Start (Depot)</b><br>' + (ss.start_label || '') + '<br>Departs: ' + ss.start_time);
            markers.push(m);
        }
        if (ss.end_lat) {
            var m = L.marker([ss.end_lat, ss.end_lng], { icon: _startStopIcon('E', '#dc3545') })
                .addTo(map).bindPopup('<b>End (Destination)</b><br>' + (ss.end_label || '') + '<br>Arrives: ' + ss.end_time);
            markers.push(m);
        }
    }

    waypoints.forEach(function (wp) {
        var color = iconColors[wp.type] || '#6c757d';
        var icon = L.divIcon({
            className: 'custom-div-icon',
            html: '<div style="background:' + color + ';color:#fff;border-radius:50%;width:28px;height:28px;text-align:center;line-height:28px;font-size:12px;font-weight:bold;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,0.2)">' + wp.seq + '</div>',
            iconSize: [28, 28],
            iconAnchor: [14, 14]
        });
        var popup = '<b>#' + wp.seq + '</b> ' + wp.label + '<br>' +
            'Type: ' + wp.type + '<br>' +
            'ETA: ' + wp.time + '<br>' +
            'From prev: ' + wp.dist + ' km';
        var marker = L.marker([wp.lat, wp.lng], { icon: icon }).addTo(map).bindPopup(popup);
        markers.push(marker);
    });

    if (waypoints.length >= 2) {
        var latlngs = waypoints.map(function (wp) { return [wp.lat, wp.lng]; });
        L.polyline(latlngs, { color: '#cccccc', weight: 2, opacity: 0.5, dashArray: '4,6' }).addTo(map);

        if (options.geometryUrl) {
            fetch(options.geometryUrl, { headers: { 'Accept': 'application/json' } })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data.geometry && data.geometry.length > 0) {
                        L.polyline(data.geometry, { color: '#007bff', weight: 5, opacity: 0.85 }).addTo(map);
                    }
                })
                .catch(function () {
                    // Keep the fallback straight line visible
                });
        }
    }

    if (options.people) {
        options.people.forEach(function (p) {
            var bg = p.role === 'staff' ? '#28a745' : '#007bff';
            var letter = p.role === 'staff' ? 'T' : 'S';
            var icon = L.divIcon({
                className: '',
                html: '<div style="background:' + bg + ';color:#fff;border-radius:50%;width:22px;height:22px;text-align:center;line-height:22px;font-size:11px;font-weight:bold;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,0.3)">' + letter + '</div>',
                iconSize: [22, 22],
                iconAnchor: [11, 11]
            });
            var popup = '<b>' + p.name + '</b><br>' +
                'Role: ' + p.role + '<br>' +
                'Pickup #' + p.order + '<br>' +
                '' + p.label;
            var marker = L.marker([p.lat, p.lng], { icon: icon }).addTo(map).bindPopup(popup);
            markers.push(marker);
        });
    }

    if (markers.length > 0) {
        var group = new L.featureGroup(markers);
        map.fitBounds(group.getBounds().pad(0.1));
    }
}

function initDragSort(listId, inputId) {
    var list = document.getElementById(listId);
    if (!list) return;
    var items = list.querySelectorAll('.sortable-item');
    var draggedItem = null;

    items.forEach(function (item) {
        item.setAttribute('draggable', 'true');

        item.addEventListener('dragstart', function (e) {
            draggedItem = this;
            this.classList.add('dragging');
            e.dataTransfer.effectAllowed = 'move';
        });

        item.addEventListener('dragend', function () {
            this.classList.remove('dragging');
            draggedItem = null;
            items = list.querySelectorAll('.sortable-item');
            items.forEach(function (it, i) {
                var badge = it.querySelector('.seq-badge');
                if (badge) badge.textContent = i + 1;
            });
        });

        item.addEventListener('dragover', function (e) {
            e.preventDefault();
            e.dataTransfer.dropEffect = 'move';
        });

        item.addEventListener('drop', function (e) {
            e.preventDefault();
            if (draggedItem && draggedItem !== this) {
                var rect = this.getBoundingClientRect();
                var midY = rect.top + rect.height / 2;
                if (e.clientY < midY) {
                    list.insertBefore(draggedItem, this);
                } else {
                    list.insertBefore(draggedItem, this.nextSibling);
                }
                items = list.querySelectorAll('.sortable-item');
                items.forEach(function (it, i) {
                    var badge = it.querySelector('.seq-badge');
                    if (badge) badge.textContent = i + 1;
                });
            }
        });
    });
}

function submitOrder() {
    var items = document.querySelectorAll('#waypointList .sortable-item');
    var ids = [];
    items.forEach(function (it) { ids.push(it.getAttribute('data-id')); });
    document.getElementById('waypointIds').value = ids.join(',');
}
