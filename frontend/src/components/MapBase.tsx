import { useEffect, type ReactNode } from "react";
import L, { type LatLngBoundsExpression, type LatLngExpression } from "leaflet";
import { MapContainer, TileLayer, useMap, useMapEvents } from "react-leaflet";
import "leaflet/dist/leaflet.css";

const TILE_URL = (import.meta.env.VITE_TILE_URL as string | undefined) ?? "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const TILE_ATTR = (import.meta.env.VITE_TILE_ATTRIBUTION as string | undefined) ??
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

export function FitBounds({ bounds, padding = 24 }: { bounds: LatLngBoundsExpression | null; padding?: number }) {
  const map = useMap();
  useEffect(() => {
    if (bounds) {
      map.invalidateSize(); // the container may have been resized by layout after the map was created
      map.fitBounds(bounds, { padding: [padding, padding], maxZoom: 13, animate: false });
    }
  }, [map, bounds, padding]);
  return null;
}

export function ClickHandler({ onClick }: { onClick: (lat: number, lon: number) => void }) {
  useMapEvents({ click: (e) => onClick(+e.latlng.lat.toFixed(6), +e.latlng.lng.toFixed(6)) });
  return null;
}

export function MapBase({ center = [19.0, 75.5], zoom = 7, children, className = "", crosshair = false }: {
  center?: LatLngExpression; zoom?: number; children?: ReactNode; className?: string; crosshair?: boolean;
}) {
  return (
    <MapContainer center={center} zoom={zoom} className={`map ${crosshair ? "map-crosshair" : ""} ${className}`} preferCanvas>
      <TileLayer url={TILE_URL} attribution={TILE_ATTR} maxZoom={18} />
      {children}
    </MapContainer>
  );
}

export function boundsOf(points: [number, number][]): LatLngBoundsExpression | null {
  if (!points.length) return null;
  return L.latLngBounds(points.map(([a, b]) => L.latLng(a, b)));
}

const pin = (color: string, label: string) =>
  L.divIcon({
    className: "pin-icon",
    html: `<div class="pin" style="--pin:${color}"><span>${label}</span></div>`,
    iconSize: [28, 36],
    iconAnchor: [14, 34],
    popupAnchor: [0, -30],
  });

export const ICONS = {
  crash: pin("#111827", "!"),
  site: pin("#1d4ed8", "+"),
  L1: pin("#b3261e", "1"),
  L2: pin("#c2410c", "2"),
  L3: pin("#6b7280", "3"),
  none: pin("#9ca3af", "·"),
  rank: (n: number) => pin(n === 1 ? "#b3261e" : "#475569", String(n)),
};
