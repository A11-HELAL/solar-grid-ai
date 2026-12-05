import { useEffect, useMemo, useRef, useState } from "react";
import { Bell, ChevronDown, Menu, Search } from "lucide-react";
import { NAV_ITEMS, type PageId } from "../../constants";

export function Header({ activePage, onNavigate }: { activePage: PageId; onNavigate: (page: PageId) => void }) {
  const [query, setQuery] = useState("");
  const [focused, setFocused] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    return NAV_ITEMS.filter((i) => i.label.toLowerCase().includes(q));
  }, [query]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "/" && !(e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement)) {
        e.preventDefault();
        inputRef.current?.focus();
      }
      if (e.key === "Escape") { setFocused(false); inputRef.current?.blur(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <header className="top-header">
      <div className="top-header-left">
        <button type="button" className="menu-button" aria-label="Open navigation" onClick={() => document.body.classList.toggle("sidebar-open")}>
          <Menu size={21} />
        </button>
        <div className={`header-search ${focused ? "is-focused" : ""}`}>
          <Search size={17} className="header-search-icon" aria-hidden="true" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onFocus={() => setFocused(true)}
            onBlur={() => window.setTimeout(() => setFocused(false), 120)}
            placeholder="Search..."
            aria-label="Search dashboard pages"
          />
          <kbd>/</kbd>
          {focused && query.trim() && (
            <div className="search-results" role="listbox">
              {results.length ? results.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`search-result ${activePage === item.id ? "is-active" : ""}`}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => { onNavigate(item.id); setQuery(""); setFocused(false); }}
                >
                  <span>{item.label}</span>
                  <small>{item.path}</small>
                </button>
              )) : <p className="search-empty">No matching pages</p>}
            </div>
          )}
        </div>
      </div>

      <div className="top-header-right">
        <div className="plant-online" title="Plant telemetry connection">
          <span className="live-dot" aria-hidden="true" />
          <span>Plant Online</span>
        </div>
        <span className="header-divider" aria-hidden="true" />
        <button type="button" className="icon-button notification-button" aria-label="3 notifications">
          <Bell size={20} />
          <span className="notification-badge">3</span>
        </button>
        <button type="button" className="profile-button" aria-label="Account menu">
          <span className="avatar" aria-hidden="true">S</span>
          <span className="profile-copy">
            <span className="profile-name">Sherif</span>
            <span className="profile-role">Plant Manager</span>
          </span>
          <ChevronDown size={15} className="profile-chevron" aria-hidden="true" />
        </button>
      </div>
    </header>
  );
}
