/*
 * map.js
 * Leaflet + OpenStreetMap (no API key required) helpers for LifeLink:
 *  1. Find Donors page: List/Map toggle and donor marker map
 *  2. Emergency Request page: Explicit location consent modal, GPS fetch,
 *     live preview pin, and manual entry fallback
 */

document.addEventListener("DOMContentLoaded", () => {
  initFindDonorsMap();
  initRequestLocationConsent();
});

function initFindDonorsMap() {
  const mapEl = document.getElementById("donorsMap");
  const listView = document.getElementById("listView");
  const mapView = document.getElementById("mapView");
  const btnList = document.getElementById("btnListView");
  const btnMap = document.getElementById("btnMapView");
  const dataEl = document.getElementById("donorsMapData");

  if (!mapEl || !dataEl || typeof L === "undefined") return;

  let points = [];
  try {
    points = JSON.parse(dataEl.textContent || "[]");
  } catch (e) {
    points = [];
  }

  let mapInstance = null;

  function ensureMap() {
    if (mapInstance) {
      setTimeout(() => mapInstance.invalidateSize(), 120);
      return;
    }

    const defaultCenter = points.length ? [points[0].lat, points[0].lng] : [12.9716, 77.5946];
    mapInstance = L.map("donorsMap").setView(defaultCenter, 12);

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(mapInstance);

    const bounds = [];
    points.forEach((p) => {
      const color = p.available ? "#2E7D32" : "#757575";
      const marker = L.circleMarker([p.lat, p.lng], {
        radius: 10,
        fillColor: color,
        color: "#FFFFFF",
        weight: 2,
        opacity: 1,
        fillOpacity: 0.92,
      }).addTo(mapInstance);

      const statusText = p.available ? "Available" : "Unavailable";
      const verifiedBadge = p.verified ? " &bull; Verified" : "";
      // Privacy: never include real phone numbers in map popups
      marker.bindPopup(
        `<div style="font-family:Poppins,sans-serif; min-width:160px;">
          <strong style="color:#1A237E;">${p.name}</strong><br>
          <span style="display:inline-block;margin:4px 0;padding:2px 8px;border-radius:6px;background:#C62828;color:#fff;font-weight:700;font-size:12px;">${p.blood_group}</span>
          <span style="color:${color};font-weight:600;font-size:12px;"> ${statusText}${verifiedBadge}</span><br>
          <span style="font-size:12px;color:#526071;">Area: ${p.area}</span><br>
          <span style="font-size:11px;color:#526071;">Phone hidden until request acceptance</span>
        </div>`
      );
      bounds.push([p.lat, p.lng]);
    });

    if (bounds.length > 1) {
      mapInstance.fitBounds(bounds, { padding: [40, 40] });
    }
  }

  if (btnList && btnMap && listView && mapView) {
    btnList.addEventListener("click", () => {
      btnList.classList.add("active");
      btnMap.classList.remove("active");
      listView.classList.remove("hidden");
      mapView.classList.add("hidden");
    });

    btnMap.addEventListener("click", () => {
      btnMap.classList.add("active");
      btnList.classList.remove("active");
      mapView.classList.remove("hidden");
      listView.classList.add("hidden");
      ensureMap();
    });
  }
}

function initRequestLocationConsent() {
  const openBtn = document.getElementById("btnUseGps");
  const modal = document.getElementById("consentModal");
  const allowBtn = document.getElementById("btnAllowLocation");
  const denyBtn = document.getElementById("btnDenyLocation");
  const statusEl = document.getElementById("gpsStatus");
  const latInput = document.getElementById("reqLatitude");
  const lngInput = document.getElementById("reqLongitude");
  const areaInput = document.getElementById("reqArea");
  const previewEl = document.getElementById("reqMapPreview");

  if (!openBtn || !modal) return;

  let previewMap = null;
  let previewMarker = null;

  function showPreviewPin(lat, lng) {
    if (!previewEl || typeof L === "undefined") return;
    previewEl.classList.remove("hidden");
    if (!previewMap) {
      previewMap = L.map("reqMapPreview").setView([lat, lng], 15);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 18,
      }).addTo(previewMap);
    } else {
      previewMap.setView([lat, lng], 15);
    }
    if (previewMarker) {
      previewMarker.setLatLng([lat, lng]);
    } else {
      previewMarker = L.marker([lat, lng]).addTo(previewMap);
    }
    previewMarker.bindPopup("Emergency request location pinned").openPopup();
    setTimeout(() => previewMap.invalidateSize(), 120);
  }

  openBtn.addEventListener("click", () => {
    modal.classList.remove("hidden");
  });

  if (denyBtn) {
    denyBtn.addEventListener("click", () => {
      modal.classList.add("hidden");
      if (statusEl) {
        statusEl.textContent = "Location access declined. Please type your area manually below.";
        statusEl.style.color = "#526071";
      }
      if (areaInput) areaInput.focus();
    });
  }

  if (allowBtn) {
    allowBtn.addEventListener("click", () => {
      modal.classList.add("hidden");
      if (!navigator.geolocation) {
        if (statusEl) {
          statusEl.textContent = "GPS is not supported by this browser. Please enter your area manually.";
          statusEl.style.color = "#C62828";
        }
        return;
      }

      if (statusEl) {
        statusEl.textContent = "Requesting GPS coordinates...";
        statusEl.style.color = "#1A237E";
      }

      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const lat = Number(pos.coords.latitude.toFixed(6));
          const lng = Number(pos.coords.longitude.toFixed(6));
          if (latInput) latInput.value = lat;
          if (lngInput) lngInput.value = lng;
          if (statusEl) {
            statusEl.textContent = `GPS pinned (${lat}, ${lng}). You can still refine the area name below.`;
            statusEl.style.color = "#2E7D32";
          }
          if (areaInput && !areaInput.value.trim()) {
            areaInput.value = `GPS Pin (${lat.toFixed(3)}, ${lng.toFixed(3)})`;
          }
          showPreviewPin(lat, lng);
        },
        () => {
          if (statusEl) {
            statusEl.textContent = "Could not get GPS location. Please enter your area manually below.";
            statusEl.style.color = "#C62828";
          }
          if (areaInput) areaInput.focus();
        },
        { enableHighAccuracy: true, timeout: 10000 }
      );
    });
  }
}
