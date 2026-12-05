import { useEffect, type ReactNode } from "react";
import type { PageId } from "../../constants";
import { Header } from "./Header";
import { Sidebar } from "./Sidebar";

export function MainLayout({
  activePage,
  onNavigate,
  children,
}: {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  children: ReactNode;
}) {
  useEffect(() => {
    const closeOnEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape") document.body.classList.remove("sidebar-open");
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, []);

  return (
    <div className="app-shell">
      <Sidebar activePage={activePage} onNavigate={onNavigate} />
      <button
        type="button"
        className="sidebar-scrim"
        aria-label="Close navigation"
        onClick={() => document.body.classList.remove("sidebar-open")}
      />
      <div className="app-main">
        <Header activePage={activePage} onNavigate={onNavigate} />
        <main className="page-shell">{children}</main>
      </div>
    </div>
  );
}
