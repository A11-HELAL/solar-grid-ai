import { useCallback, useEffect, useMemo, useState } from "react";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { MainLayout } from "./components/layout/MainLayout";
import { NAV_ITEMS, type PageId } from "./constants";
import { Dashboard } from "./pages/Dashboard";
import { ModelHealth } from "./pages/ModelHealth";
import { PlantHealth } from "./pages/PlantHealth";
import { getPlants } from "./services/plantService";

const DEFAULT_PLANT_ID = "dka_01";
const PLANT_STORAGE_KEY = "solar-plant-id";

function pageFromPath(pathname: string): PageId {
  const normalized = pathname.replace(/\/+$/, "") || "/";
  const match = NAV_ITEMS.find((item) => item.path === normalized);
  return (match?.id as PageId | undefined) ?? "dashboard";
}

function pathForPage(page: PageId): string {
  return NAV_ITEMS.find((item) => item.id === page)?.path ?? "/";
}

export default function App() {
  const [activePage, setActivePage] = useState<PageId>(() =>
    typeof window === "undefined" ? "dashboard" : pageFromPath(window.location.pathname),
  );
  const [plantId, setPlantId] = useState(() => {
    if (typeof window === "undefined") return DEFAULT_PLANT_ID;
    return window.localStorage.getItem(PLANT_STORAGE_KEY) || DEFAULT_PLANT_ID;
  });
  const [plants, setPlants] = useState([{ plant_id: DEFAULT_PLANT_ID, name: "DKA Solar Centre Site 14", capacity_kwp: 5.4, inverter_max_kw: 5.0 }]);

  useEffect(() => {
    const onPopState = () => setActivePage(pageFromPath(window.location.pathname));
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  useEffect(() => {
    const expected = pathForPage(activePage);
    if (window.location.pathname !== expected) {
      window.history.replaceState({ page: activePage }, "", expected);
    }
  }, [activePage]);

  useEffect(() => {
    let mounted = true;
    void getPlants().then((result) => {
      if (!mounted || !result.data.length) return;
      setPlants(result.data);
      setPlantId((current) => {
        const exists = result.data.some((plant) => plant.plant_id === current);
        const next = exists ? current : result.data[0].plant_id;
        window.localStorage.setItem(PLANT_STORAGE_KEY, next);
        return next;
      });
    });
    return () => {
      mounted = false;
    };
  }, []);

  const navigate = useCallback((page: PageId) => {
    const path = pathForPage(page);
    if (window.location.pathname !== path) {
      window.history.pushState({ page }, "", path);
    }
    setActivePage(page);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const handlePlantChange = useCallback((nextPlantId: string) => {
    setPlantId(nextPlantId);
    window.localStorage.setItem(PLANT_STORAGE_KEY, nextPlantId);
  }, []);

  const selectedPlant = useMemo(
    () => plants.find((plant) => plant.plant_id === plantId) ?? plants[0],
    [plants, plantId],
  );

  const page = useMemo(() => {
    switch (activePage) {
      case "plant-health":
        return <PlantHealth plantId={selectedPlant.plant_id} plantName={selectedPlant.name} plants={plants} onPlantChange={handlePlantChange} />;
      case "model-health":
        return <ModelHealth />;
      case "dashboard":
      default:
        return <Dashboard plantId={selectedPlant.plant_id} plantName={selectedPlant.name} />;
    }
  }, [activePage, handlePlantChange, plants, selectedPlant]);

  return (
    <ErrorBoundary>
      <MainLayout activePage={activePage} onNavigate={navigate}>
        {page}
      </MainLayout>
    </ErrorBoundary>
  );
}
