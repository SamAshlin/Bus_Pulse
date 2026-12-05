import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import App from "./App.jsx";

class MockEventSource {
  static instances = [];

  constructor(url) {
    this.url = url;
    this.listeners = new Map();
    this.onerror = null;
    this.closed = false;
    MockEventSource.instances.push(this);
  }

  addEventListener(type, callback) {
    if (!this.listeners.has(type)) {
      this.listeners.set(type, new Set());
    }
    this.listeners.get(type).add(callback);
  }

  removeEventListener(type, callback) {
    this.listeners.get(type)?.delete(callback);
  }

  emit(type, data) {
    if (this.closed) return;
    const event = { data: JSON.stringify(data) };
    for (const callback of this.listeners.get(type) || []) {
      callback(event);
    }
  }

  triggerError() {
    if (this.closed) return;
    if (typeof this.onerror === "function") {
      this.onerror(new Event("error"));
    }
  }

  close() {
    this.closed = true;
  }
}

function makeBus({
  provider = "abhibus",
  operator = "KPN Travels",
  bus_type = "AC Sleeper",
  departure = "21:00",
  arrival = "05:00",
  duration = "8h",
  price = 800,
  rating = 4.3,
  seats_available = 12,
  source_url = "https://example.com/bus",
} = {}) {
  return {
    provider,
    operator,
    bus_type,
    departure,
    arrival,
    duration,
    price,
    original_price: null,
    seats_available,
    rating,
    review_count: 120,
    source_url,
  };
}

function getOperatorOrder() {
  return Array.from(document.querySelectorAll(".bus-card .operator-section h3")).map(
    (node) => node.textContent
  );
}

async function renderAppAndStartSearch() {
  render(<App />);

  // Flush the /api/cities fetch on mount.
  await act(async () => {
    await Promise.resolve();
  });

  const submitButton = screen.getByRole("button", { name: /find buses/i });
  await act(async () => {
    fireEvent.click(submitButton);
  });

  expect(MockEventSource.instances.length).toBeGreaterThan(0);
  return MockEventSource.instances[MockEventSource.instances.length - 1];
}

describe("BusPulse progressive SSE search and 10-second collection window", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    MockEventSource.instances = [];
    vi.stubGlobal("EventSource", MockEventSource);
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              cities: [
                { name: "Chennai", state: "Tamil Nadu", aliases: [] },
                { name: "Coimbatore", state: "Tamil Nadu", aliases: [] },
                { name: "Madurai", state: "Tamil Nadu", aliases: [] },
              ],
            }),
        })
      )
    );
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("buffers results during the first 10 seconds and reveals them at 10 seconds while other providers continue searching", async () => {
    const stream = await renderAppAndStartSearch();

    act(() => {
      stream.emit("provider_started", {
        providers: ["redbus", "abhibus", "goibibo"],
      });
    });

    // At t = 3s, AbhiBus finishes with 2 buses.
    act(() => {
      vi.advanceTimersByTime(3000);
      stream.emit("provider_result", {
        provider: "abhibus",
        status: "success",
        count: 2,
        results: [
          makeBus({ provider: "abhibus", operator: "Abhi Express", price: 750 }),
          makeBus({ provider: "abhibus", operator: "Abhi Luxury", price: 950 }),
        ],
        error: null,
      });
    });

    // Initial loading experience stays visible; cards remain buffered before 10s.
    expect(screen.getByText(/Finding your way to Coimbatore/i)).toBeTruthy();
    expect(screen.getByText(/2 buses received so far\. Preparing your results/i)).toBeTruthy();
    expect(document.querySelectorAll(".bus-card")).toHaveLength(0);

    // At t = 9.999s, still buffered.
    act(() => {
      vi.advanceTimersByTime(6999);
    });
    expect(document.querySelectorAll(".bus-card")).toHaveLength(0);

    // At t = 10s, accumulated results become visible alongside live provider progress.
    act(() => {
      vi.advanceTimersByTime(1);
    });

    expect(screen.queryByText(/Finding your way to Coimbatore/i)).toBeNull();
    expect(document.querySelectorAll(".bus-card")).toHaveLength(2);
    expect(screen.getByText(/2 buses found\. Still checking RedBus, Goibibo/i)).toBeTruthy();
    expect(screen.getByText(/SEARCH IN PROGRESS/i)).toBeTruthy();
    expect(stream.closed).toBe(false);
  });

  it("displays results immediately when the first provider finishes after 10 seconds", async () => {
    const stream = await renderAppAndStartSearch();

    act(() => {
      stream.emit("provider_started", {
        providers: ["redbus", "abhibus", "goibibo"],
      });
      vi.advanceTimersByTime(10000);
    });

    // 10s passed with 0 buses: SearchProgress is shown and no empty-route state appears.
    expect(screen.getByText(/0 buses found\. Still checking RedBus, AbhiBus, Goibibo/i)).toBeTruthy();
    expect(screen.queryByText(/No buses found for this route/i)).toBeNull();

    // At t = 14s, RedBus finishes first and appears immediately without waiting another 10s.
    act(() => {
      vi.advanceTimersByTime(4000);
      stream.emit("provider_result", {
        provider: "redbus",
        status: "success",
        count: 1,
        results: [makeBus({ provider: "redbus", operator: "Red First", price: 650 })],
        error: null,
      });
    });

    expect(document.querySelectorAll(".bus-card")).toHaveLength(1);
    expect(getOperatorOrder()).toEqual(["Red First"]);
    expect(screen.getByText(/1 bus found\. Still checking AbhiBus, Goibibo/i)).toBeTruthy();
  });

  it("appends new results without replacing existing ones, preserves sort preference, and re-sorts the entire list", async () => {
    const stream = await renderAppAndStartSearch();

    act(() => {
      stream.emit("provider_started", {
        providers: ["redbus", "abhibus", "goibibo"],
      });
      vi.advanceTimersByTime(3000);
      stream.emit("provider_result", {
        provider: "abhibus",
        status: "success",
        count: 2,
        results: [
          makeBus({ provider: "abhibus", operator: "Abhi Expensive", price: 1200 }),
          makeBus({ provider: "abhibus", operator: "Abhi Mid", price: 800 }),
        ],
        error: null,
      });
      vi.advanceTimersByTime(7000);
    });

    expect(getOperatorOrder()).toEqual(["Abhi Expensive", "Abhi Mid"]);

    // User selects Lowest Price.
    const sortSelect = document.querySelector(".sort-container select");
    act(() => {
      fireEvent.change(sortSelect, { target: { value: "price" } });
    });

    expect(sortSelect.value).toBe("price");
    expect(getOperatorOrder()).toEqual(["Abhi Mid", "Abhi Expensive"]);

    // Goibibo arrives later with cheaper and intermediate fares.
    act(() => {
      vi.advanceTimersByTime(5000);
      stream.emit("provider_result", {
        provider: "goibibo",
        status: "success",
        count: 2,
        results: [
          makeBus({ provider: "goibibo", operator: "Go Budget", price: 550 }),
          makeBus({ provider: "goibibo", operator: "Go MidPlus", price: 950 }),
        ],
        error: null,
      });
    });

    // Preference remains "price", all 4 buses are present and globally sorted.
    expect(sortSelect.value).toBe("price");
    expect(getOperatorOrder()).toEqual([
      "Go Budget",
      "Abhi Mid",
      "Go MidPlus",
      "Abhi Expensive",
    ]);
  });

  it("continues applying active filters to newly arrived provider results", async () => {
    const stream = await renderAppAndStartSearch();

    act(() => {
      vi.advanceTimersByTime(2000);
      stream.emit("provider_result", {
        provider: "abhibus",
        status: "success",
        count: 2,
        results: [
          makeBus({ provider: "abhibus", operator: "Abhi Sleeper", bus_type: "AC Sleeper", price: 700 }),
          makeBus({ provider: "abhibus", operator: "Abhi Seater", bus_type: "Non-AC Seater", price: 450 }),
        ],
        error: null,
      });
      vi.advanceTimersByTime(8000);
    });

    expect(document.querySelectorAll(".bus-card")).toHaveLength(2);

    const maxPriceInput = screen.getByPlaceholderText("2000");
    act(() => {
      fireEvent.change(maxPriceInput, { target: { value: "750" } });
    });

    const selects = document.querySelectorAll(".filters select");
    const busTypeSelect = selects[2];
    act(() => {
      fireEvent.change(busTypeSelect, { target: { value: "sleeper" } });
    });

    expect(getOperatorOrder()).toEqual(["Abhi Sleeper"]);

    // RedBus arrives with one matching sleeper under 750 and one expensive sleeper.
    act(() => {
      vi.advanceTimersByTime(4000);
      stream.emit("provider_result", {
        provider: "redbus",
        status: "success",
        count: 2,
        results: [
          makeBus({ provider: "redbus", operator: "Red Sleeper Deal", bus_type: "AC Sleeper", price: 650 }),
          makeBus({ provider: "redbus", operator: "Red Pricey Sleeper", bus_type: "AC Sleeper", price: 1100 }),
        ],
        error: null,
      });
    });

    expect(getOperatorOrder()).toEqual(["Abhi Sleeper", "Red Sleeper Deal"]);
  });

  it("clears loading state, closes EventSource, shows final count, and keeps sorted list on search_complete", async () => {
    const stream = await renderAppAndStartSearch();

    act(() => {
      vi.advanceTimersByTime(10000);
      stream.emit("provider_result", {
        provider: "abhibus",
        status: "success",
        count: 2,
        results: [
          makeBus({ provider: "abhibus", operator: "Abhi B", price: 900 }),
          makeBus({ provider: "abhibus", operator: "Abhi A", price: 600 }),
        ],
        error: null,
      });
    });

    const sortSelect = document.querySelector(".sort-container select");
    act(() => {
      fireEvent.change(sortSelect, { target: { value: "price" } });
    });

    act(() => {
      stream.emit("provider_result", {
        provider: "redbus",
        status: "error",
        count: 0,
        results: [],
        error: "Provider search timed out",
      });
      stream.emit("provider_result", {
        provider: "goibibo",
        status: "empty",
        count: 0,
        results: [],
        error: null,
      });
      stream.emit("search_complete", {
        total: 2,
        providers_completed: 3,
        providers_with_results: 1,
      });
    });

    expect(stream.closed).toBe(true);
    expect(screen.getByText("SEARCH COMPLETE")).toBeTruthy();
    expect(
      screen.getByText(/Search complete · 2 buses from 1 platform · 1 returned no results · 1 platform failed/i)
    ).toBeTruthy();
    expect(document.querySelector(".search-progress .loading-live-dot")).toBeNull();
    expect(screen.getByRole("button", { name: /find buses/i })).toBeTruthy();
    expect(getOperatorOrder()).toEqual(["Abhi A", "Abhi B"]);
  });

  it("clears the old timer, closes the old stream, and resets results when a new search starts", async () => {
    const firstStream = await renderAppAndStartSearch();

    act(() => {
      vi.advanceTimersByTime(4000);
      firstStream.emit("provider_result", {
        provider: "abhibus",
        status: "success",
        count: 1,
        results: [makeBus({ provider: "abhibus", operator: "Old Search Bus", price: 500 })],
        error: null,
      });
    });

    // Start a second search at t = 4s while the first 10s timer is still pending.
    const searchButton = screen.getByRole("button", { name: /searching/i });
    await act(async () => {
      fireEvent.click(searchButton);
    });

    expect(firstStream.closed).toBe(true);
    expect(MockEventSource.instances).toHaveLength(2);
    const secondStream = MockEventSource.instances[1];

    // Emit a result on the second search immediately.
    act(() => {
      secondStream.emit("provider_result", {
        provider: "redbus",
        status: "success",
        count: 1,
        results: [makeBus({ provider: "redbus", operator: "New Search Bus", price: 700 })],
        error: null,
      });
    });

    // Advance by 6s (total 10s since first search, only 6s since second search):
    // If the old timer had not been cleared, results would reveal prematurely at 6s!
    act(() => {
      vi.advanceTimersByTime(6000);
    });
    expect(document.querySelectorAll(".bus-card")).toHaveLength(0);
    expect(screen.getByText(/1 bus received so far/i)).toBeTruthy();

    // Advance the remaining 4s for the second search's 10s window.
    act(() => {
      vi.advanceTimersByTime(4000);
    });
    expect(getOperatorOrder()).toEqual(["New Search Bus"]);
  });

  it("displays an all-provider failure state instead of the empty-route state", async () => {
    const stream = await renderAppAndStartSearch();

    act(() => {
      stream.emit("provider_started", {
        providers: ["redbus", "abhibus", "goibibo"],
      });
      stream.emit("provider_result", {
        provider: "redbus",
        status: "error",
        count: 0,
        results: [],
        error: "Provider search timed out",
      });
      stream.emit("provider_result", {
        provider: "abhibus",
        status: "error",
        count: 0,
        results: [],
        error: "Provider search failed",
      });
      stream.emit("provider_result", {
        provider: "goibibo",
        status: "error",
        count: 0,
        results: [],
        error: "Provider search timed out",
      });
      stream.emit("search_complete", {
        total: 0,
        providers_completed: 3,
        providers_with_results: 0,
      });
    });

    expect(screen.getByText(/All bus platforms failed/i)).toBeTruthy();
    expect(screen.queryByText(/No buses found for this route/i)).toBeNull();
    const progress = document.querySelector(".search-progress");
    expect(within(progress).getAllByText("Failed")).toHaveLength(3);
  });

  it("preserves already-received provider results if the SSE connection errors mid-search", async () => {
    const stream = await renderAppAndStartSearch();

    act(() => {
      vi.advanceTimersByTime(10000);
      stream.emit("provider_result", {
        provider: "abhibus",
        status: "success",
        count: 1,
        results: [makeBus({ provider: "abhibus", operator: "Abhi Saved", price: 720 })],
        error: null,
      });
      stream.triggerError();
    });

    expect(stream.closed).toBe(true);
    expect(screen.getByText(/Lost connection to the live search/i)).toBeTruthy();
    expect(getOperatorOrder()).toEqual(["Abhi Saved"]);
  });

  it("closes EventSource and clears the collection timer on unmount", async () => {
    const clearTimeoutSpy = vi.spyOn(globalThis, "clearTimeout");
    const { unmount } = render(<App />);

    await act(async () => {
      await Promise.resolve();
    });

    const submitButton = screen.getByRole("button", { name: /find buses/i });
    await act(async () => {
      fireEvent.click(submitButton);
    });

    const stream = MockEventSource.instances[MockEventSource.instances.length - 1];
    expect(stream.closed).toBe(false);

    unmount();

    expect(stream.closed).toBe(true);
    expect(clearTimeoutSpy).toHaveBeenCalled();
  });
});
