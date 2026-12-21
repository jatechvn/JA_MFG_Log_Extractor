import type { StationLine, StationsPayload } from '../services/api';
import { Lang, t } from '../i18n/translations';

export type StationPickMode = 'replace' | 'append' | 'range';
export type StationMapKind = 'ctp' | 'bft';

interface StationMapGridProps {
  lang?: Lang;
  mapKind?: StationMapKind;
  stations: StationsPayload | null;
  activeIps: Set<string>;
  otherIps: Set<string>;
  onSelectStation: (short2: string, mode: StationPickMode) => void;
}

export function StationMapGrid({
  lang = 'vi',
  mapKind = 'ctp',
  stations,
  activeIps,
  otherIps,
  onSelectStation,
}: StationMapGridProps) {
  if (!stations) {
    return <div className="muted">...</div>;
  }

  const pickModeFromEvent = (e: React.MouseEvent): StationPickMode =>
    e.shiftKey ? 'range' : e.ctrlKey || e.metaKey ? 'append' : 'replace';

  if (mapKind === 'bft') {
    const bftLines = stations.bft_lines || [];
    return (
      <div className="bft-lines-grid">
        {bftLines.map((line) => (
          <div key={line.name} className="station-line-card">
            <div className="station-line-head">
              <span>{line.name}</span>
              <span className="pill pill-muted mono" style={{ padding: '1px 5px', fontSize: '0.66rem' }}>
                {line.active_Summary}
              </span>
            </div>
            <div className="station-rows">
              {line.rows.map((pair, rIdx) => {
                const rowLabel = line.row_labels?.[rIdx] || `R${String(rIdx + 1).padStart(2, '0')}`;
                return (
                  <div key={rowLabel} className="bft-row-line">
                    <span className="bft-row-tag">{rowLabel}</span>
                    {pair.map((slot, sIdx) => {
                      const slotPos = `${rowLabel}-${sIdx === 0 ? 'A' : 'B'}`;
                      if (!slot) {
                        const absentNote = line.absent_notes?.[slotPos];
                        return (
                          <span
                            key={slotPos}
                            className="station-cell station-cell-empty"
                            title={absentNote || t(lang, 'bftAbsentHint')}
                          >
                            {absentNote ? '×' : '—'}
                          </span>
                        );
                      }
                      const [oct4, style] = slot;
                      const bftNum = String(oct4 - 10).padStart(2, '0');
                      const stationCode = `fvnmbft${bftNum}`;
                      const shortLabel = `bft${bftNum}`;
                      const fullIp = `${stations.ip_prefix}.${stations.octet3}.${oct4}`;
                      const short2 = `${stations.octet3}.${oct4}`;
                      const isActive = activeIps.has(fullIp);
                      const isOther = !isActive && otherIps.has(fullIp);
                      const title = `${stationCode} • ${fullIp} (${slotPos}) — ${t(lang, 'stationTooltipHint')}`;
                      return (
                        <button
                          key={oct4}
                          type="button"
                          className={`station-cell station-cell-bft st-${style} ${isActive ? 'selected' : isOther ? 'selected-other' : ''}`}
                          onClick={(e) => onSelectStation(short2, pickModeFromEvent(e))}
                          title={title}
                        >
                          <span>{shortLabel}</span>
                          <span className="bft-oct">.{oct4}</span>
                        </button>
                      );
                    })}
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    );
  }

  const mainLines = stations.lines.filter((l) => !l.standalone);
  const standaloneLines = stations.lines.filter((l) => l.standalone);

  const renderLineCard = (line: StationLine) => (
    <div
      key={line.name}
      className={`station-line-card ${line.waiting ? 'station-line-waiting' : ''}`}
    >
      <div className="station-line-head">
        <span>{line.name}</span>
        <span className="pill pill-muted mono" style={{ padding: '1px 5px', fontSize: '0.66rem' }}>
          {line.active_Summary}
        </span>
      </div>
      <div className="station-rows">
        {line.rows.map((pair, rIdx) => (
          <div key={rIdx} className="station-pair">
            {pair.map((slot, sIdx) => {
              if (!slot) {
                return (
                  <span key={`empty-${rIdx}-${sIdx}`} className="station-cell station-cell-empty">
                    —
                  </span>
                );
              }
              const [oct4, style] = slot;
              const fullIp = `${stations.ip_prefix}.${stations.octet3}.${oct4}`;
              const short2 = `${stations.octet3}.${oct4}`;
              const isActive = activeIps.has(fullIp);
              const isOther = !isActive && otherIps.has(fullIp);
              const isBaseline = line.baseline_octet === oct4 || oct4 === 188;
              const stationCode = `vnmctp${oct4}`;
              const title = `${stationCode}${isBaseline ? ' ★ Baseline' : ''} • ${fullIp}${line.waiting ? ' (Waiting)' : ''} — ${t(lang, 'stationTooltipHint')}`;
              return (
                <button
                  key={oct4}
                  type="button"
                  className={`station-cell st-${style} ${isActive ? 'selected' : isOther ? 'selected-other' : ''}`}
                  onClick={(e) => onSelectStation(short2, pickModeFromEvent(e))}
                  title={title}
                >
                  .{oct4}{isBaseline ? '★' : ''}
                </button>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );

  return (
    <div className="station-lines-grid">
      {mainLines.map((line, idx) => {
        // Place standalone JUNO card directly below Line 4 (first column) per factory floor layout
        if (idx === 0 && standaloneLines.length > 0) {
          return (
            <div key={line.name} className="station-line-col">
              {renderLineCard(line)}
              {standaloneLines.map(renderLineCard)}
            </div>
          );
        }
        return renderLineCard(line);
      })}
    </div>
  );
}
