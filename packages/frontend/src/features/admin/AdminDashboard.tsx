/**
 * AdminDashboard — Central admin dashboard hub and tabbed views.
 *
 * Entry point for system administration, monitoring, data, and documentation.
 * Tab components are extracted into separate files for maintainability:
 *   - OverviewTab, TestsTab, BackendTab, ServicesTab, AudioTab,
 *     ModelsTab, ConfigTab, TestAnalyticsTab
 * Shared types live in adminTypes.ts, constants in adminConstants.tsx,
 * and shared UI components (StatusDot, Badge, AdminNavCard) in adminUI.tsx.
 * AdminHub is the landing page shown when no tab is selected.
 */

import { useState, useMemo, useEffect } from "react";
import { ChevronLeft, Filter } from "lucide-react";
import { NavLink, useSearchParams } from "react-router-dom";
import { fetchPortConfig, type PortConfig } from "../../services/portConfig";
import { AdminHub } from "./AdminHub";
import { TABS } from "./adminConstants";
import { OverviewTab } from "./OverviewTab";
import { TestsTab } from "./TestsTab";
import { BackendTab } from "./BackendTab";
import { ServicesTab } from "./ServicesTab";
import { AudioTab } from "./AudioTab";
import { ModelsTab } from "./ModelsTab";
import { ConfigTab } from "./ConfigTab";
import { TestAnalyticsTab } from "./TestAnalyticsTab";

export function AdminDashboard() {
  const [activeTab, setActiveTab] = useState("overview");
  const [filter, setFilter] = useState("");
  const [searchParams, setSearchParams] = useSearchParams();
  const [portConfig, setPortConfig] = useState<PortConfig | null>(null);

  // Load the resolved ports from config/ports.json (via the backend) so the
  // Services and Config tabs never show stale hardcoded values.
  useEffect(() => {
    let cancelled = false;
    fetchPortConfig()
      .then((cfg) => { if (!cancelled) setPortConfig(cfg); })
      .catch(() => { /* keep null; tabs fall back to static defaults */ });
    return () => { cancelled = true; };
  }, []);

  // Sync activeTab with query param
  useEffect(() => {
    const tab = searchParams.get("tab");
    if (tab && TABS.some(t => t.id === tab)) {
      setActiveTab(tab);
    }
  }, [searchParams]);

  const handleTabChange = (tabId: string) => {
    setActiveTab(tabId);
    setSearchParams({ tab: tabId });
  };

  const filteredTabs = useMemo(() => {
    if (!filter) return TABS;
    const terms = filter.toLowerCase().split(/\s+/).filter(Boolean);
    return TABS.filter((t) => terms.every((term) => t.label.toLowerCase().includes(term) || t.keywords.toLowerCase().includes(term)));
  }, [filter]);

  const isHubView = !searchParams.has("tab");

  return (
    <div className="h-full flex flex-col min-w-0">
      {/* Header (tab view only; the hub view carries its own header) */}
      {!isHubView && (
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6 pb-4 border-b border-border min-w-0">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold truncate">Admin Dashboard</h1>
          <p className="text-muted-foreground text-sm">System health, test results, service architecture, audio pipeline, and configuration</p>
        </div>
        <div className="flex items-center gap-3 flex-wrap w-full sm:w-auto">
          <div className="relative flex-1 min-w-[200px]">
            <Filter className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" size={16} />
            <input
              type="text"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Filter tabs…"
              className="pl-10 pr-4 py-2 bg-muted border border-border rounded-lg text-sm w-full focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
        </div>
      </div>
      )}

      {/* Hub View - Show when no tab selected */}
      {isHubView && <AdminHub />}

      {/* Tab Navigation - Show when tab selected */}
      {!isHubView && (
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4 pb-1 border-b border-border min-w-0">
          <NavLink to="/system/admin" className="flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors whitespace-nowrap flex-shrink-0">
            <ChevronLeft size={16} />
            <span className="hidden sm:inline">Back to Hub</span>
          </NavLink>
          <div className="flex items-center gap-3 w-full min-w-0">
            <div className="flex gap-1 overflow-x-auto pb-1 mx-0 px-0 whitespace-nowrap flex-wrap sm:flex-nowrap">
              {filteredTabs.map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => handleTabChange(tab.id)}
                  className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-t-lg text-xs font-medium transition-colors whitespace-nowrap flex-shrink-0 ${
                    activeTab === tab.id
                      ? "bg-primary text-primary-foreground border-b-2 border-primary -mb-px"
                      : "text-muted-foreground hover:text-foreground hover:bg-muted/50"
                  }`}
                >
                  {tab.icon}
                  <span className="hidden xs:inline">{tab.label}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Tab Content */}
      <div className="flex-1 overflow-y-auto">
        {isHubView ? null : (
          <>
            {activeTab === "overview" && <OverviewTab />}
            {activeTab === "tests" && <TestsTab />}
            {activeTab === "test-analytics" && <TestAnalyticsTab />}
            {activeTab === "backend" && <BackendTab />}
            {activeTab === "services" && <ServicesTab portConfig={portConfig} />}
            {activeTab === "audio" && <AudioTab />}
            {activeTab === "config" && <ConfigTab portConfig={portConfig} />}
            {activeTab === "models" && <ModelsTab />}
          </>
        )}
      </div>
    </div>
  );
}
