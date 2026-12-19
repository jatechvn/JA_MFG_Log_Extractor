import type { StationsPayload } from '../services/api';

export type StationPickMode = 'replace' | 'append' | 'range';

interface StationMapGridProps {
  stations: StationsPayload | null;
  activeIps: Set<string>;
  otherIps: Set<string>;
  onSelectStation: (short2: string, mode: StationPickMode) => void;
}

export function StationMapGrid({ stations, activeIps, otherIps, onSelectStation }: StationMapGridProps) {
  if (!stations) {
    return <div className="muted">...</div>;
  }

  return (
    <div className="station-lines-grid">
      {stations.lines.map((line) => (
        <div key={line.name} className="station-line-card">
          <div className="station-line-head">
            <span>{line.name}</span>
            <span className="pill pill-muted mono">{line.active_Summary}</span>
          </div>
          <div className="station-rows">
            {line.rows.map((pair, rIdx) => (
              <div key={rIdx} className="station-pair">
                {pair.map(([oct4, style]) => {
                  const fullIp = `${stations.ip_prefix}.${stations.octet3}.${oct4}`;
                  const short2 = `${stations.octet3}.${oct4}`;
                  const isActive = activeIps.has(fullIp);
                  const isOther = !isActive && otherIps.has(fullIp);
                  return (
                    <button
                      key={oct4}
                      type="button"
                      className={`station-cell st-${style} ${isActive ? 'selected' : isOther ? 'selected-other' : ''}`}
                      onClick={(e) => {
                        const mode: StationPickMode = e.shiftKey
                          ? 'range'
                          : e.ctrlKey || e.metaKey
                            ? 'append'
                            : 'replace';
                        onSelectStation(short2, mode);
                      }}
                      title={`${fullIp} (Click: set | Ctrl+Click: append | Shift+Click: range ~)`}
                    >
                      .{oct4}
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
