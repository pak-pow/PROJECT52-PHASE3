/**
 * PulseTest Workbench Application Shell
 * Coordinates RunOverviewPanel, CoveragePanel, MutationPanel, and FlakyGatePanel.
 */

import { CoveragePanel } from "/src/ui/coverage_panel.js";
import { FlakyGatePanel } from "/src/ui/flaky_panel.js";
import { MutationPanel } from "/src/ui/mutation_panel.js";
import { RunOverviewPanel } from "/src/ui/run_overview.js";

class PulseTestWorkbench {
  constructor() {
    this.theme = localStorage.getItem("pulsetest_theme") || "dark";
    this.applyTheme();

    this.coveragePanel = new CoveragePanel({
      container: document.getElementById("coveragePanel"),
    });

    this.flakyPanel = new FlakyGatePanel({
      container: document.getElementById("flakyPanel"),
      bannerEl: document.getElementById("gateBanner"),
    });

    this.mutationPanel = new MutationPanel({
      container: document.getElementById("mutationPanel"),
      onMutationCompleted: () => this.flakyPanel.load(),
    });

    this.runOverview = new RunOverviewPanel({
      container: document.getElementById("runOverviewPanel"),
      onSelectRun: (runId) => this.coveragePanel.loadRun(runId),
      onRunCompleted: () => this.flakyPanel.load(),
    });

    document
      .getElementById("themeToggleBtn")
      ?.addEventListener("click", () => this.toggleTheme());

    document
      .getElementById("refreshAllBtn")
      ?.addEventListener("click", () => this.refreshAll());

    this.refreshAll();
  }

  applyTheme() {
    document.body.className = `theme-${this.theme}`;
  }

  toggleTheme() {
    this.theme = this.theme === "dark" ? "light" : "dark";
    localStorage.setItem("pulsetest_theme", this.theme);
    this.applyTheme();
  }

  async refreshAll() {
    await Promise.all([
      this.runOverview.load(),
      this.mutationPanel.load(),
      this.flakyPanel.load(),
    ]);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  window.pulseTestApp = new PulseTestWorkbench();
});
