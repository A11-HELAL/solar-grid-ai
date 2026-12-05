import { Activity, Cpu, LayoutDashboard, X } from "lucide-react";
import { NAV_ITEMS, type PageId } from "../../constants";
import { BrandMark } from "./BrandMark";
import { SolarPanelArt } from "../common/SolarPanelArt";

const ICONS = { dashboard: LayoutDashboard, "plant-health": Activity, "model-health": Cpu } as const;

export function Sidebar({ activePage, onNavigate }: { activePage: PageId; onNavigate: (page: PageId) => void }) {
  const go = (page: PageId) => {
    onNavigate(page);
    document.body.classList.remove("sidebar-open");
  };

  return (
    <aside className="sidebar" aria-label="Primary navigation">
      <div className="sidebar-brand">
        <BrandMark size={44} />
        <div className="sidebar-brand-copy">
          <strong>Solar-Grid AI</strong>
          <span>Smart Solar Monitoring</span>
        </div>
        <button type="button" className="sidebar-close mobile-only" aria-label="Close menu" onClick={() => document.body.classList.remove("sidebar-open")}>
          <X size={18} />
        </button>
      </div>

      <nav className="sidebar-nav">
        <p className="sidebar-section-label">Monitoring</p>
        {NAV_ITEMS.map((item) => {
          const Icon = ICONS[item.id];
          const active = item.id === activePage;
          return (
            <a
              key={item.id}
              href={item.path}
              className={`sidebar-link ${active ? "is-active" : ""}`}
              aria-current={active ? "page" : undefined}
              onClick={(e) => {
                e.preventDefault();
                go(item.id);
              }}
            >
              <span className="sidebar-link-icon"><Icon size={19} /></span>
              <span>{item.label}</span>
              {active && <span className="sidebar-active-dot" aria-hidden="true" />}
            </a>
          );
        })}
      </nav>

      <div className="sidebar-spacer" />
      <div className="sidebar-energy">
        <div className="sidebar-energy-art"><SolarPanelArt variant="compact" /></div>
        <p>Clean Energy</p>
        <span>Brighter Future</span>
      </div>
      <div className="sidebar-version">
        <span className="status-dot" aria-hidden="true" />
        <span>v1.1 · Plant dka_01</span>
      </div>
    </aside>
  );
}
