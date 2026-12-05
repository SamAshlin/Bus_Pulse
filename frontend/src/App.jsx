import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import "./App.css";

const API_URL = "http://127.0.0.1:8000";

const PROVIDERS = {
  redbus: { name: "RedBus", className: "redbus" },
  abhibus: { name: "AbhiBus", className: "abhibus" },
  goibibo: { name: "Goibibo", className: "goibibo" },
};

const PROVIDER_ORDER = ["redbus", "abhibus", "goibibo"];

// Keep the initial loading experience on screen while provider results
// are collected. Results still stream in and are stored immediately;
// this window only controls their first presentation.
const INITIAL_RESULT_WINDOW_MS = 10000;

const INITIAL_PROVIDER_STATUSES = {
  redbus: "searching",
  abhibus: "searching",
  goibibo: "searching",
};

function normalizeCity(value) {
  return String(value || "")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, " ");
}

function cityMatchScore(city, query) {
  const name = normalizeCity(city.name);
  const aliases = (city.aliases || []).map(normalizeCity);

  if (name === query) return 0;
  if (name.startsWith(query)) return 1;
  if (aliases.some((alias) => alias.startsWith(query))) return 2;
  if (name.includes(query)) return 3;
  if (aliases.some((alias) => alias.includes(query))) return 4;

  return -1;
}

function filterCities(cities, query) {
  const normalized = normalizeCity(query);

  if (!normalized) return [];

  return cities
    .map((city) => ({ city, score: cityMatchScore(city, normalized) }))
    .filter((entry) => entry.score >= 0)
    .sort(
      (a, b) =>
        a.score - b.score || a.city.name.localeCompare(b.city.name)
    )
    .slice(0, 8)
    .map((entry) => entry.city);
}

// Curated destination highlights for common routes. Unknown destinations use a

// neutral fallback rather than inventing local attractions or specialties.

const DESTINATION_GUIDES = {
  chennai: {
    title: "Coastal culture and iconic South Indian food",
    description: "Explore Marina Beach, historic temples, museums and the city's famous filter coffee and dosa spots.",
    highlights: ["Marina Beach", "Kapaleeshwarar Temple", "Filter coffee", "South Indian cuisine"],
  },
  coimbatore: {
    title: "Gateway to the Western Ghats",
    description: "Known for textile and engineering industries, Kongunadu cuisine, and access to hill escapes and the Isha area.",
    highlights: ["Kovai cuisine", "Western Ghats", "Textiles", "Adiyogi area"],
  },
  bengaluru: {
    title: "Garden city meets modern tech",
    description: "Discover green parks, craft coffee, a lively food scene and the city's technology hubs.",
    highlights: ["Lalbagh", "Bengaluru food scene", "Coffee culture", "Tech hubs"],
  },
  bangalore: {
    title: "Garden city meets modern tech",
    description: "Discover green parks, craft coffee, a lively food scene and the city's technology hubs.",
    highlights: ["Lalbagh", "Bengaluru food scene", "Coffee culture", "Tech hubs"],
  },
  madurai: {
    title: "Temple heritage and legendary local flavours",
    description: "Visit the Meenakshi Amman Temple and try the city's well-known jigarthanda and local meals.",
    highlights: ["Meenakshi Amman Temple", "Jigarthanda", "Temple architecture", "Local meals"],
  },
  salem: {
    title: "Mango country with a hill-station getaway nearby",
    description: "Salem is associated with mangoes, steel and handloom traditions, with Yercaud a popular nearby hill escape.",
    highlights: ["Salem mangoes", "Yercaud", "Handloom", "Local cuisine"],
  },
  ooty: {
    title: "Cool mountain air and tea gardens",
    description: "Enjoy Nilgiri tea, scenic viewpoints, botanical gardens and the heritage mountain railway.",
    highlights: ["Nilgiri tea", "Botanical Garden", "Mountain railway", "Scenic viewpoints"],
  },
  udhagamandalam: {
    title: "Cool mountain air and tea gardens",
    description: "Enjoy Nilgiri tea, scenic viewpoints, botanical gardens and the heritage mountain railway.",
    highlights: ["Nilgiri tea", "Botanical Garden", "Mountain railway", "Scenic viewpoints"],
  },
  tiruchirappalli: {
    title: "Historic temples on the Kaveri",
    description: "Known for the Rockfort, Sri Ranganathaswamy Temple at Srirangam and its central location in Tamil Nadu.",
    highlights: ["Rockfort", "Srirangam Temple", "Kaveri region", "Local tiffin"],
  },
  trichy: {
    title: "Historic temples on the Kaveri",
    description: "Known for the Rockfort, Sri Ranganathaswamy Temple at Srirangam and its central location in Tamil Nadu.",
    highlights: ["Rockfort", "Srirangam Temple", "Kaveri region", "Local tiffin"],
  },
  thanjavur: {
    title: "Chola-era art and classical heritage",
    description: "Explore the Brihadeeswarar Temple, bronze-casting traditions, Tanjore paintings and classical music heritage.",
    highlights: ["Brihadeeswarar Temple", "Tanjore paintings", "Bronze art", "Classical heritage"],
  },
  pondicherry: {
    title: "Seaside promenades and French-colonial streets",
    description: "Explore the White Town architecture, Promenade Beach, cafés and the nearby Auroville community.",
    highlights: ["White Town", "Promenade Beach", "Cafés", "Auroville"],
  },
  puducherry: {
    title: "Seaside promenades and French-colonial streets",
    description: "Explore the White Town architecture, Promenade Beach, cafés and the nearby Auroville community.",
    highlights: ["White Town", "Promenade Beach", "Cafés", "Auroville"],
  },
  kanyakumari: {
    title: "Where three water bodies meet",
    description: "Known for sunrise and sunset views, the Vivekananda Rock Memorial and the Thiruvalluvar Statue.",
    highlights: ["Sunrise views", "Rock Memorial", "Thiruvalluvar Statue", "Coastal food"],
  },
  kochi: {
    title: "Backwaters, spice history and coastal flavours",
    description: "Discover Fort Kochi, Chinese fishing nets, Kerala cuisine and boat trips through the backwaters nearby.",
    highlights: ["Fort Kochi", "Chinese fishing nets", "Kerala cuisine", "Backwaters nearby"],
  },
  mysuru: {
    title: "Royal heritage and Mysore specialties",
    description: "Visit Mysore Palace, explore its sandalwood and silk traditions, and try the famous Mysore pak.",
    highlights: ["Mysore Palace", "Mysore pak", "Silk", "Sandalwood crafts"],
  },
  mysore: {
    title: "Royal heritage and Mysore specialties",
    description: "Visit Mysore Palace, explore its sandalwood and silk traditions, and try the famous Mysore pak.",
    highlights: ["Mysore Palace", "Mysore pak", "Silk", "Sandalwood crafts"],
  },
  hyderabad: {
    title: "Historic landmarks and celebrated biryani",
    description: "Explore Charminar, Golconda Fort, the city's historic bazaars and its well-known Hyderabadi biryani.",
    highlights: ["Charminar", "Golconda Fort", "Hyderabadi biryani", "Historic bazaars"],
  },
  mumbai: {
    title: "A coastal city that never slows down",
    description: "See the Gateway of India, Marine Drive, heritage architecture and the city's varied street-food scene.",
    highlights: ["Gateway of India", "Marine Drive", "Street food", "Heritage architecture"],
  },
  delhi: {
    title: "Monuments, markets and capital-city cuisine",
    description: "Explore historic landmarks, lively markets and a broad food scene spanning street snacks to regional cuisine.",
    highlights: ["Red Fort", "India Gate", "Historic markets", "Street food"],
  },
  pune: {
    title: "Culture, cafés and nearby hill escapes",
    description: "Discover historic forts and museums, Maharashtrian snacks, a thriving café scene and nearby hill routes.",
    highlights: ["Shaniwar Wada", "Misal pav", "Café culture", "Nearby hill escapes"],
  },
  goa: {
    title: "Beach sunsets and Portuguese-influenced heritage",
    description: "Known for beaches, old churches, coastal seafood and a distinctive blend of Indian and Portuguese influences.",
    highlights: ["Beach sunsets", "Old Goa churches", "Seafood", "Coastal villages"],
  },
  tirunelveli: {
    title: "Temple town known for its signature halwa",
    description: "Visit the Nellaiappar Temple and try the city's famous Tirunelveli halwa.",
    highlights: ["Nellaiappar Temple", "Tirunelveli halwa", "Tamiraparani region", "Local cuisine"],
  },
  erode: {
    title: "Textile and turmeric country",
    description: "Erode is known for turmeric trading, textiles and its place in the Kongu region's food traditions.",
    highlights: ["Turmeric markets", "Textiles", "Kongu cuisine", "Local markets"],
  },
  vellore: {
    title: "Fort history and renowned medical institutions",
    description: "Explore Vellore Fort and its historic temple, along with the city's well-known educational and medical institutions.",
    highlights: ["Vellore Fort", "Jalakandeswarar Temple", "Local food", "Historic streets"],
  },
};


function getDestinationGuide(destination) {
  const key = destination.trim().toLowerCase().replace(/\s+/g, " ");
  return DESTINATION_GUIDES[key] || {
    title: `A little inspiration for ${destination.trim()}`,
    description: `While we look for buses to ${destination.trim()}, you can explore its local food, landmarks, markets and nearby attractions. Check local tourism sources for destination-specific recommendations.`,
    highlights: ["Local food", "Landmarks", "Markets", "Nearby attractions"],
  };
}

function getTodayInIST() {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());

  const values = {};

  for (const part of parts) {
    if (part.type !== "literal") values[part.type] = part.value;
  }

  return `${values.year}-${values.month}-${values.day}`;
}

function App() {
  const [from, setFrom] = useState("Chennai");
  const [to, setTo] = useState("Coimbatore");
  const [travelDate, setTravelDate] = useState(getTodayInIST);
  const [buses, setBuses] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [searchFinished, setSearchFinished] = useState(false);
  const [searchTotal, setSearchTotal] = useState(0);
  const [resultsRevealed, setResultsRevealed] = useState(false);
  const [providerStatuses, setProviderStatuses] = useState(
    INITIAL_PROVIDER_STATUSES
  );
  const [sortBy, setSortBy] = useState("default");
  const [maxPrice, setMaxPrice] = useState("");
  const [minRating, setMinRating] = useState("");
  const [busType, setBusType] = useState("all");
  const [provider, setProvider] = useState("all");
  const [cities, setCities] = useState([]);
  const [citiesLoading, setCitiesLoading] = useState(true);
  const [citiesError, setCitiesError] = useState("");
  const [fromCity, setFromCity] = useState("Chennai");
  const [toCity, setToCity] = useState("Coimbatore");

  const streamRef = useRef(null);
  const searchIdRef = useRef(0);
  const revealTimerRef = useRef(null);

  // Close the active stream and clear the reveal timer on unmount.
  useEffect(() => {
    return () => {
      searchIdRef.current += 1;
      if (streamRef.current) {
        streamRef.current.close();
        streamRef.current = null;
      }
      if (revealTimerRef.current) {
        clearTimeout(revealTimerRef.current);
        revealTimerRef.current = null;
      }
    };
  }, []);

  // Load the single supported-city catalogue from the backend.
  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    fetch(`${API_URL}/api/cities`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then((response) => {
        if (!response.ok) {
          throw new Error(`City catalogue request failed: ${response.status}`);
        }
        return response.json();
      })
      .then((data) => {
        if (!active) return;
        const list = Array.isArray(data.cities) ? data.cities : [];
        setCities(list);
        setCitiesError("");

        // Keep the default selections only while they still exist in
        // the catalogue served by the backend.
        const supportedNames = new Set(
          list.map((city) => normalizeCity(city.name))
        );
        setFromCity((previous) =>
          previous && supportedNames.has(normalizeCity(previous))
            ? previous
            : ""
        );
        setToCity((previous) =>
          previous && supportedNames.has(normalizeCity(previous))
            ? previous
            : ""
        );
      })
      .catch((fetchError) => {
        if (!active || fetchError.name === "AbortError") return;
        console.error("Could not load supported cities", fetchError);
        setCitiesError(
          "Could not load supported cities. Please refresh and try again."
        );
      })
      .finally(() => {
        if (active) setCitiesLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  const searchBuses = (event) => {
    event.preventDefault();

    if (!from || !to || !travelDate) {
      setError("Please enter source, destination and date.");
      return;
    }

    if (travelDate < getTodayInIST()) {
      setError("Travel date cannot be in the past.");
      return;
    }

    const sourceCity =
      fromCity && normalizeCity(from) === normalizeCity(fromCity)
        ? fromCity
        : "";
    const destinationCity =
      toCity && normalizeCity(to) === normalizeCity(toCity) ? toCity : "";

    if (!sourceCity || !destinationCity) {
      setError(
        "Please select both source and destination cities from the suggestions."
      );
      return;
    }

    if (normalizeCity(sourceCity) === normalizeCity(destinationCity)) {
      setError("Source and destination cannot be the same.");
      return;
    }

    // A new search always closes the previous connection and cancels
    // the previous reveal timer. The incremented id makes any late
    // event from the old stream a no-op.
    if (streamRef.current) {
      streamRef.current.close();
      streamRef.current = null;
    }

    if (revealTimerRef.current) {
      clearTimeout(revealTimerRef.current);
      revealTimerRef.current = null;
    }

    const searchId = searchIdRef.current + 1;
    searchIdRef.current = searchId;

    setLoading(true);
    setError("");
    setBuses([]);
    setSearchFinished(false);
    setSearchTotal(0);
    setResultsRevealed(false);
    setProviderStatuses({ ...INITIAL_PROVIDER_STATUSES });

    // Presentation-only window: provider results are still received
    // and stored immediately, but the first paint waits until either
    // this timer elapses or the search completes.
    revealTimerRef.current = setTimeout(() => {
      revealTimerRef.current = null;

      if (searchIdRef.current === searchId) {
        setResultsRevealed(true);
      }
    }, INITIAL_RESULT_WINDOW_MS);

    const params = new URLSearchParams({
      from: sourceCity,
      to: destinationCity,
      travel_date: travelDate,
    });

    const stream = new EventSource(
      `${API_URL}/api/search/buses/stream?${params.toString()}`
    );

    streamRef.current = stream;

    let settled = false;

    const isCurrentSearch = () => searchIdRef.current === searchId;

    const clearRevealTimer = () => {
      if (revealTimerRef.current) {
        clearTimeout(revealTimerRef.current);
        revealTimerRef.current = null;
      }
    };

    const closeStream = () => {
      settled = true;
      clearRevealTimer();
      stream.close();
      if (streamRef.current === stream) {
        streamRef.current = null;
      }
    };

    const applyProviderPayload = (rawData) => {
      let payload;

      try {
        payload = JSON.parse(rawData);
      } catch (parseError) {
        console.error("Invalid provider event payload", parseError);
        return;
      }

      const providerKey = String(payload.provider || "").toLowerCase();

      if (!providerKey) return;

      const newResults = Array.isArray(payload.results) ? payload.results : [];

      let nextStatus = "completed";

      if (
        payload.status === "error" ||
        payload.status === "failed" ||
        payload.status === "timeout"
      ) {
        nextStatus = "failed";
      } else if (payload.status === "empty" || newResults.length === 0) {
        nextStatus = "empty";
      }

      setProviderStatuses((previous) => ({
        ...previous,
        [providerKey]: nextStatus,
      }));

      if (newResults.length > 0) {
        // Append, never replace: earlier providers stay visible.
        setBuses((previous) => [...previous, ...newResults]);
      }
    };

    stream.addEventListener("provider_started", (streamEvent) => {
      if (!isCurrentSearch()) return;

      try {
        const payload = JSON.parse(streamEvent.data);
        const startedProviders = Array.isArray(payload.providers)
          ? payload.providers.filter(Boolean).map((key) => String(key).toLowerCase())
          : [];

        if (startedProviders.length === 0) return;

        setProviderStatuses((previous) => {
          const next = { ...previous };

          for (const providerKey of startedProviders) {
            next[providerKey] = "searching";
          }

          return next;
        });
      } catch (parseError) {
        console.error("Invalid start event payload", parseError);
      }
    });

    stream.addEventListener("provider_result", (streamEvent) => {
      if (!isCurrentSearch()) return;
      applyProviderPayload(streamEvent.data);
    });

    stream.addEventListener("search_complete", (streamEvent) => {
      if (!isCurrentSearch()) return;

      try {
        const payload = JSON.parse(streamEvent.data);

        if (Number.isFinite(payload.total)) {
          setSearchTotal(payload.total);
        }
      } catch (parseError) {
        console.error("Invalid complete event payload", parseError);
      }

      setResultsRevealed(true);
      setLoading(false);
      setSearchFinished(true);
      closeStream();
    });

    const markPendingProvidersFailed = () => {
      setProviderStatuses((previous) => {
        const next = { ...previous };

        for (const key of Object.keys(next)) {
          if (next[key] === "searching") {
            next[key] = "failed";
          }
        }

        return next;
      });
    };

    stream.addEventListener("search_error", (streamEvent) => {
      if (!isCurrentSearch()) return;

      let message = "Bus search failed. Please try again.";

      try {
        const payload = JSON.parse(streamEvent.data);
        if (payload.message) message = payload.message;
      } catch (parseError) {
        console.error("Invalid error event payload", parseError);
      }

      closeStream();
      markPendingProvidersFailed();
      setResultsRevealed(true);
      setLoading(false);
      setError(message);
    });

    stream.onerror = () => {
      if (!isCurrentSearch() || settled) return;

      closeStream();
      markPendingProvidersFailed();
      // Keep any results already received visible even though the
      // connection failed; do not discard successful providers.
      setResultsRevealed(true);
      setLoading(false);
      setError("Lost connection to the live search. Please try again.");
    };
  };

  const filteredAndSortedBuses = useMemo(() => {
    let result = [...buses];

    if (maxPrice !== "") {
      result = result.filter(
        (bus) => bus.price != null && Number(bus.price) <= Number(maxPrice)
      );
    }

    if (minRating !== "") {
      result = result.filter(
        (bus) => bus.rating != null && Number(bus.rating) >= Number(minRating)
      );
    }

    if (provider !== "all") {
      result = result.filter(
        (bus) => bus.provider?.toLowerCase() === provider.toLowerCase()
      );
    }

    if (busType !== "all") {
      result = result.filter((bus) =>
        bus.bus_type?.toLowerCase().includes(busType.toLowerCase())
      );
    }

    if (sortBy === "price") {
      result.sort((a, b) => Number(a.price || 0) - Number(b.price || 0));
    }

    if (sortBy === "rating") {
      result.sort((a, b) => Number(b.rating || 0) - Number(a.rating || 0));
    }

    if (sortBy === "departure") {
      result.sort((a, b) =>
        (a.departure || "").localeCompare(b.departure || "")
      );
    }

    return result;
  }, [buses, maxPrice, minRating, provider, busType, sortBy]);

  const providerCounts = useMemo(() => {
    return buses.reduce((counts, bus) => {
      const key = (bus.provider || "unknown").toLowerCase();
      counts[key] = (counts[key] || 0) + 1;
      return counts;
    }, {});
  }, [buses]);

  const providersFound = Object.keys(providerCounts).filter(
    (key) => providerCounts[key] > 0 && key !== "unknown"
  ).length;
  // Prefer the server's final total once search_complete arrives;
  // fall back to the locally appended records while streaming.
  const displayTotal = searchTotal || buses.length;
  const failedProviderCount = PROVIDER_ORDER.filter(
    (key) => providerStatuses[key] === "failed"
  ).length;
  const allProvidersFailed =
    searchFinished &&
    buses.length === 0 &&
    failedProviderCount === PROVIDER_ORDER.length;
  const lowestFare = buses.reduce((lowest, bus) => {
    const price = Number(bus.price);
    return Number.isFinite(price) && price > 0 ? Math.min(lowest, price) : lowest;
  }, Number.POSITIVE_INFINITY);

  const resetFilters = () => {
    setMaxPrice("");
    setMinRating("");
    setProvider("all");
    setBusType("all");
    setSortBy("default");
  };

  return (
    <div className="app">
      <div className="announcement">
        Real-time bus comparison across multiple platforms
      </div>

      <header className="site-header">
        <div className="header-inner">
          <button className="menu-button" type="button" aria-label="Menu">
            <span /><span /><span />
          </button>

          <div className="brand">
            <div className="brand-mark">
              <span className="brand-wheel left" />
              <span className="brand-wheel right" />
              <span className="brand-body" />
            </div>
            <span>BusPulse</span>
          </div>

          <div className="header-links">
            <a href="#results">Explore</a>
            <a href="#how-it-works">How it works</a>
          </div>
        </div>
      </header>

      <main>
        <section className="hero">
          <div className="hero-shape shape-one" />
          <div className="hero-shape shape-two" />
          <div className="hero-road road-one" />
          <div className="hero-road road-two" />
          <svg className="hero-pulse-wave" viewBox="0 0 1440 180" preserveAspectRatio="none" aria-hidden="true">
            <path d="M0 100 H220 L260 100 L290 72 L320 130 L355 25 L390 145 L425 100 H650 L690 100 L720 80 L750 118 L785 48 L820 135 L855 100 H1080 L1120 100 L1150 76 L1180 125 L1215 38 L1250 140 L1285 100 H1440" />
          </svg>

          <div className="hero-content">
            <div className="eyebrow pulse-eyebrow"><span className="live-dot" /> LIVE BUS COMPARISON</div>
            <h1>
              Every Mile, Made Simple
              
              <br />
              <em>Travel Smarter</em>
            </h1>
            <p>
              BusPulse compares live bus fares, timings, seats and ratings
              across RedBus, AbhiBus and Goibibo in one place.
            </p>

            <form className="search-card" onSubmit={searchBuses} noValidate>
              <SearchField
                id="from-city"
                icon="●"
                label="FROM"
                value={from}
                onInputChange={(value) => {
                  setFrom(value);
                  setFromCity("");
                }}
                onSelect={(city) => {
                  setFrom(city.name);
                  setFromCity(city.name);
                }}
                placeholder="Departure city"
                cities={cities}
                citiesLoading={citiesLoading}
                citiesError={citiesError}
              />

              <button
                type="button"
                className="swap-button"
                onClick={() => {
                  const temp = from;
                  setFrom(to);
                  setTo(temp);

                  const tempCity = fromCity;
                  setFromCity(toCity);
                  setToCity(tempCity);
                }}
                aria-label="Swap cities"
              >
                ⇄
              </button>

              <SearchField
                id="to-city"
                icon="●"
                label="TO"
                value={to}
                onInputChange={(value) => {
                  setTo(value);
                  setToCity("");
                }}
                onSelect={(city) => {
                  setTo(city.name);
                  setToCity(city.name);
                }}
                placeholder="Destination city"
                cities={cities}
                citiesLoading={citiesLoading}
                citiesError={citiesError}
                destination
              />

              <div className="search-field date-field">
                <span className="field-icon">□</span>
                <div>
                  <label>TRAVEL DATE</label>
                  <input
                    type="date"
                    value={travelDate}
                    min={getTodayInIST()}
                    onChange={(e) => setTravelDate(e.target.value)}
                  />
                </div>
              </div>

              <button className="search-button" type="submit">
                {loading ? "Searching..." : "Find buses"} <span>→</span>
              </button>
            </form>
          </div>
        </section>

        <section className="platform-strip">
          <span>COMPARE LIVE SOURCES</span>
          <div className="platforms">
            <span><b className="redbus-dot" /> RedBus</span>
            <span><b className="abhi-dot" /> AbhiBus</span>
            <span><b className="goibibo-dot" /> Goibibo</span>
            <span className="platform-note">Live comparison · No mock results</span>
          </div>
        </section>

        <section className="results-section" id="results">
          <div className="results-container">
            {loading && (!resultsRevealed || buses.length === 0) && (
              <div className="loading-experience" role="status" aria-live="polite">
                <div className="loading-panel">
                  <div className="loading-copy">
                    <span className="loading-kicker"><span className="loading-live-dot" /> BUSPULSE ROUTE SCAN</span>
                    <h3>Finding your way to {to.trim() || "your destination"}</h3>
                    <p>Comparing buses, fares and timings across travel platforms.</p>
                  </div>

                  <div className="route-pulse" aria-label={`Animated route from ${from} to ${to}`}>
                    <div className="route-city route-origin">
                      <span className="route-pin origin-pin" />
                      <strong>{from.trim() || "Your city"}</strong>
                      <small>START</small>
                    </div>
                    <div className="route-track" aria-hidden="true">
                      <span className="route-track-line" />
                      <span className="route-track-glow" />
                      <span className="route-moving-bus" role="img" aria-label="Bus">🚌</span>
                      <span className="route-track-pulse pulse-one" />
                      <span className="route-track-pulse pulse-two" />
                    </div>
                    <div className="route-city route-destination">
                      <span className="route-pin destination-pin" />
                      <strong>{to.trim() || "Destination"}</strong>
                      <small>DESTINATION</small>
                    </div>
                  </div>

                  <div className="loading-platforms" aria-label="Platforms being checked">
                    <span><i className="provider-status redbus-status" /> RedBus</span>
                    <span><i className="provider-status abhibus-status" /> AbhiBus</span>
                    <span><i className="provider-status goibibo-status" /> Goibibo</span>
                  </div>
                  <p className="loading-footnote">
                    {displayTotal > 0
                      ? `${displayTotal} ${displayTotal === 1 ? "bus" : "buses"} received so far. Preparing your results...`
                      : "This may take a little while while live results are collected."}
                  </p>
                </div>

                <DestinationHighlights destination={to} />
              </div>
            )}

            {resultsRevealed && (loading || searchFinished || buses.length > 0) && (
              <SearchProgress
                statuses={providerStatuses}
                counts={providerCounts}
                loading={loading}
                total={displayTotal}
              />
            )}

            {error && !loading && (
              <div className="error-box" role="alert">
                <div className="error-icon">!</div>
                <div>
                  <h3>Something went wrong</h3>
                  <p>{error}</p>
                </div>
              </div>
            )}

            {!loading && !error && allProvidersFailed && (
              <div className="error-box" role="alert">
                <div className="error-icon">!</div>
                <div>
                  <h3>All bus platforms failed</h3>
                  <p>
                    RedBus, AbhiBus and Goibibo failed or timed out while
                    searching for this route. Please try again.
                  </p>
                </div>
              </div>
            )}

            {resultsRevealed && buses.length > 0 && (
              <div className="pulse-summary" aria-label="Bus search summary">
                <div className="pulse-summary-item">
                  <span>BUS PULSE</span>
                  <strong>{displayTotal}</strong>
                  <small>available options</small>
                </div>
                <div className="pulse-summary-item">
                  <span>PLATFORMS</span>
                  <strong>{providersFound}</strong>
                  <small>sources returned results</small>
                </div>
                <div className="pulse-summary-item">
                  <span>LOWEST FARE</span>
                  <strong>{Number.isFinite(lowestFare) ? `₹${formatPrice(lowestFare)}` : "--"}</strong>
                  <small>lowest fare found</small>
                </div>
              </div>
            )}

            {resultsRevealed && buses.length > 0 && (
              <div className="results-layout">
                <aside className="filters">
                  <div className="filters-header">
                    <div>
                      <span className="small-label">REFINE</span>
                      <h3>Trip filters</h3>
                    </div>
                    <button onClick={resetFilters}>Reset</button>
                  </div>

                  <FilterInput
                    label="Maximum price"
                    type="number"
                    placeholder="2000"
                    value={maxPrice}
                    onChange={setMaxPrice}
                    prefix="₹"
                  />

                  <FilterSelect
                    label="Minimum rating"
                    value={minRating}
                    onChange={setMinRating}
                    options={[
                      ["", "Any rating"],
                      ["4.5", "4.5+"],
                      ["4", "4.0+"],
                      ["3.5", "3.5+"],
                    ]}
                  />

                  <FilterSelect
                    label="Platform"
                    value={provider}
                    onChange={setProvider}
                    options={[
                      ["all", "All platforms"],
                      ["redbus", "RedBus"],
                      ["abhibus", "AbhiBus"],
                      ["goibibo", "Goibibo"],
                    ]}
                  />

                  <FilterSelect
                    label="Bus type"
                    value={busType}
                    onChange={setBusType}
                    options={[
                      ["all", "All types"],
                      ["sleeper", "Sleeper"],
                      ["seater", "Seater"],
                      ["ac", "AC"],
                    ]}
                  />
                </aside>

                <div className="results-content">
                  <div className="results-header">
                    <div>
                      <span className="section-kicker">AVAILABLE OPTIONS</span>
                      <h2>{filteredAndSortedBuses.length} buses found</h2>
                      <p>{from} <span>→</span> {to} · {formatDate(travelDate)}</p>
                    </div>

                    <div className="sort-container">
                      <label>Sort</label>
                      <select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
                        <option value="default">Recommended</option>
                        <option value="price">Lowest Price</option>
                        <option value="rating">Highest Rating</option>
                        <option value="departure">Earliest Departure</option>
                      </select>
                    </div>
                  </div>

                  {filteredAndSortedBuses.length === 0 ? (
                    <div className="empty-filter">
                      <div className="empty-bus">🚌</div>
                      <h3>No buses match these filters</h3>
                      <p>Try changing your filters to see more options.</p>
                      <button onClick={resetFilters}>Reset filters</button>
                    </div>
                  ) : (
                    <div className="bus-list">
                      {filteredAndSortedBuses.map((bus, index) => (
                        <BusCard
                          key={`${bus.provider}-${bus.operator}-${bus.departure}-${index}`}
                          bus={bus}
                        />
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}

            {!loading && !error && !allProvidersFailed && buses.length === 0 && (
              <div className="empty-state">
                <div className="empty-illustration">
                  <span>→</span><div className="mini-bus">▰</div>
                </div>
                <span className="section-kicker">
                  {searchFinished ? "NO RESULTS" : "YOUR NEXT JOURNEY"}
                </span>
                <h2>
                  {searchFinished ? "No buses found for this route" : "Where are you going?"}
                </h2>
                <p>
                  {searchFinished
                    ? failedProviderCount > 0
                      ? "Some platforms failed to respond, and the remaining platforms returned no buses for this route and date. Please try again or pick a different date."
                      : "None of the platforms returned buses for this route and date. Try a different date or nearby city."
                    : "Enter your route above and compare available buses, prices and ratings from multiple platforms."}
                </p>
              </div>
            )}
          </div>
        </section>

        <section className="how-section" id="how-it-works">
          <div className="how-inner">
            <div>
              <span className="section-kicker">HOW IT WORKS</span>
              <h2>Everything you need.<br /><em>One simple search.</em></h2>
            </div>

            <div className="steps">
              <div className="step">
                <span>01</span><h3>Search</h3>
                <p>Enter your route and travel date.</p>
              </div>
              <div className="step">
                <span>02</span><h3>Compare</h3>
                <p>We collect live results from travel platforms.</p>
              </div>
              <div className="step">
                <span>03</span><h3>Choose</h3>
                <p>Compare fares, timings, seats and ratings.</p>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="footer">
        <div className="footer-inner">
          <div className="footer-brand">
            <div className="brand-mark small">
              <span className="brand-wheel left" />
              <span className="brand-wheel right" />
              <span className="brand-body" />
            </div>
            <strong>BusPulse</strong>
          </div>
          <p>BusPulse — feel the route. compare the fare. catch the best bus.</p>
        </div>
      </footer>
    </div>
  );
}

function SearchProgress({ statuses, counts, loading, total }) {
  const completedCount = PROVIDER_ORDER.filter(
    (key) => statuses[key] === "completed"
  ).length;
  const failedCount = PROVIDER_ORDER.filter(
    (key) => statuses[key] === "failed"
  ).length;
  const emptyCount = PROVIDER_ORDER.filter(
    (key) => statuses[key] === "empty"
  ).length;
  const stillSearching = PROVIDER_ORDER.filter(
    (key) => (statuses[key] || "searching") === "searching"
  ).map((key) => PROVIDERS[key].name);

  const busWord = total === 1 ? "bus" : "buses";
  const platformWord = completedCount === 1 ? "platform" : "platforms";

  let message;

  if (loading) {
    message =
      stillSearching.length > 0
        ? `${total} ${busWord} found. Still checking ${stillSearching.join(", ")}...`
        : `${total} ${busWord} found. Finishing up...`;
  } else {
    message = `Search complete · ${total} ${busWord} from ${completedCount} ${platformWord}`;
    if (emptyCount > 0) {
      message += ` · ${emptyCount} returned no results`;
    }
    if (failedCount > 0) {
      message += ` · ${failedCount} platform${failedCount === 1 ? "" : "s"} failed`;
    }
  }

  return (
    <div
      className={`search-progress ${loading ? "searching" : "complete"}`}
      role="status"
      aria-live="polite"
    >
      <div className="search-progress-head">
        <span className="loading-kicker">
          {loading && <span className="loading-live-dot" />}
          {loading ? "SEARCH IN PROGRESS" : "SEARCH COMPLETE"}
        </span>
        <p>{message}</p>
      </div>

      <div className="search-progress-providers">
        {PROVIDER_ORDER.map((key) => {
          const status = statuses[key] || "searching";

          return (
            <div key={key} className={`search-progress-chip ${status}`}>
              <i className={`provider-status ${key}-status`} />
              <span>{PROVIDERS[key].name}</span>
              <small>
                {status === "completed"
                  ? `${counts[key] || 0} found`
                  : status === "empty"
                    ? "Empty"
                    : status === "failed"
                      ? "Failed"
                      : "Searching…"}
              </small>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function DestinationHighlights({ destination }) {
  const guide = getDestinationGuide(destination || "your destination");

  return (
    <section className="destination-highlights" aria-label={`Highlights for ${destination}`}>
      <div className="destination-art" aria-hidden="true">
        <span className="destination-sun" />
        <span className="destination-hill hill-back" />
        <span className="destination-hill hill-front" />
        <span className="destination-landmark">✦</span>
      </div>
      <div className="destination-copy">
        <span className="destination-kicker">A GLIMPSE OF YOUR DESTINATION</span>
        <h3>{guide.title}</h3>
        <p>{guide.description}</p>
        <div className="destination-tags">
          {guide.highlights.map((highlight) => (
            <span key={highlight}>{highlight}</span>
          ))}
        </div>
      </div>
    </section>
  );
}

function HighlightMatch({ text, query }) {
  const normalizedQuery = query.trim().toLowerCase();
  const index = normalizedQuery
    ? text.toLowerCase().indexOf(normalizedQuery)
    : -1;

  if (index === -1) return text;

  return (
    <>
      {text.slice(0, index)}
      <mark>{text.slice(index, index + normalizedQuery.length)}</mark>
      {text.slice(index + normalizedQuery.length)}
    </>
  );
}

function SearchField({
  id,
  icon,
  label,
  value,
  onInputChange,
  onSelect,
  placeholder,
  destination,
  cities,
  citiesLoading,
  citiesError,
}) {
  const wrapperRef = useRef(null);
  const inputRef = useRef(null);
  const dropdownRef = useRef(null);
  const [open, setOpen] = useState(false);
  const [highlighted, setHighlighted] = useState(-1);
  const [dropdownStyle, setDropdownStyle] = useState(null);

  const listboxId = `${id}-suggestions`;
  const matches = useMemo(() => filterCities(cities, value), [cities, value]);
  const showDropdown = open && value.trim().length > 0;
  const activeIndex =
    matches.length === 0
      ? -1
      : highlighted >= 0 && highlighted < matches.length
        ? highlighted
        : 0;

  const openDropdown = () => {
    if (wrapperRef.current) {
      const rect = wrapperRef.current.getBoundingClientRect();

      setDropdownStyle({
        top: rect.bottom + 6,
        left: rect.left,
        width: rect.width,
      });
    }

    setOpen(true);
  };

  useEffect(() => {
    if (!showDropdown) return undefined;

    const reposition = () => {
      if (!wrapperRef.current) return;

      const rect = wrapperRef.current.getBoundingClientRect();

      setDropdownStyle({
        top: rect.bottom + 6,
        left: rect.left,
        width: rect.width,
      });
    };

    const handleOutsidePointer = (pointerEvent) => {
      if (wrapperRef.current?.contains(pointerEvent.target)) return;
      if (dropdownRef.current?.contains(pointerEvent.target)) return;
      setOpen(false);
    };

    document.addEventListener("pointerdown", handleOutsidePointer);
    window.addEventListener("resize", reposition);
    window.addEventListener("scroll", reposition, true);

    return () => {
      document.removeEventListener("pointerdown", handleOutsidePointer);
      window.removeEventListener("resize", reposition);
      window.removeEventListener("scroll", reposition, true);
    };
  }, [showDropdown]);

  const selectCity = (city) => {
    onSelect(city);
    setOpen(false);
    setHighlighted(-1);
    inputRef.current?.focus();
  };

  const handleKeyDown = (event) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();

      if (!showDropdown) {
        openDropdown();
        setHighlighted(0);
        return;
      }

      setHighlighted(
        matches.length === 0
          ? -1
          : (activeIndex + 1) % matches.length
      );
      return;
    }

    if (event.key === "ArrowUp") {
      event.preventDefault();

      if (!showDropdown) {
        openDropdown();
        setHighlighted(0);
        return;
      }

      setHighlighted(
        matches.length === 0
          ? -1
          : (activeIndex - 1 + matches.length) % matches.length
      );
      return;
    }

    if (event.key === "Enter") {
      if (showDropdown && activeIndex >= 0 && matches[activeIndex]) {
        event.preventDefault();
        selectCity(matches[activeIndex]);
      }
      return;
    }

    if (event.key === "Tab") {
      setOpen(false);
      setHighlighted(-1);
      return;
    }

    if (event.key === "Escape" && showDropdown) {
      event.preventDefault();
      setOpen(false);
      setHighlighted(-1);
    }
  };

  return (
    <div className="search-field" ref={wrapperRef}>
      <span className={`field-icon ${destination ? "destination" : ""}`}>{icon}</span>
      <div>
        <label htmlFor={id}>{label}</label>
        <input
          id={id}
          ref={inputRef}
          value={value}
          onChange={(event) => {
            onInputChange(event.target.value);
            setHighlighted(0);
            openDropdown();
          }}
          onFocus={() => {
            if (value.trim()) {
              setHighlighted(0);
              openDropdown();
            }
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          autoComplete="off"
          spellCheck={false}
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={showDropdown}
          aria-controls={showDropdown ? listboxId : undefined}
          aria-activedescendant={
            showDropdown && activeIndex >= 0
              ? `${listboxId}-option-${activeIndex}`
              : undefined
          }
        />
      </div>

      {showDropdown &&
        dropdownStyle &&
        createPortal(
          <div
            ref={dropdownRef}
            className="city-dropdown"
            style={{
              top: dropdownStyle.top,
              left: dropdownStyle.left,
              width: dropdownStyle.width,
            }}
          >
            {citiesLoading && cities.length === 0 ? (
              <div className="city-empty">Loading supported cities...</div>
            ) : citiesError && cities.length === 0 ? (
              <div className="city-empty city-empty-error">{citiesError}</div>
            ) : matches.length === 0 ? (
              <div className="city-empty">
                No supported city found. Try another spelling.
              </div>
            ) : (
              <ul
                id={listboxId}
                role="listbox"
                aria-label={`${label} city suggestions`}
              >
                {matches.map((city, index) => (
                  <li
                    key={`${id}-${city.name}`}
                    id={`${listboxId}-option-${index}`}
                    role="option"
                    aria-selected={index === activeIndex}
                    className={`city-option ${
                      index === activeIndex ? "highlighted" : ""
                    }`}
                    onClick={() => selectCity(city)}
                    onMouseEnter={() => setHighlighted(index)}
                  >
                    <span className="city-option-name">
                      <HighlightMatch text={city.name} query={value} />
                    </span>
                    <span className="city-option-state">{city.state}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>,
          document.body
        )}
    </div>
  );
}

function FilterInput({ label, type, placeholder, value, onChange, prefix }) {
  return (
    <div className="filter-group">
      <label>{label}</label>
      <div className="filter-input">
        <span>{prefix}</span>
        <input
          type={type}
          placeholder={placeholder}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
      </div>
    </div>
  );
}

function FilterSelect({ label, value, onChange, options }) {
  return (
    <div className="filter-group">
      <label>{label}</label>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([optionValue, text]) => (
          <option key={optionValue} value={optionValue}>{text}</option>
        ))}
      </select>
    </div>
  );
}

function BusCard({ bus }) {
  const providerKey = (bus.provider || "unknown").toLowerCase();
  const providerInfo = PROVIDERS[providerKey] || {
    name: providerKey === "unknown" ? "Bus platform" : providerKey,
    className: "unknown",
  };
  const providerName = providerInfo.name;
  const sourceUrl = bus.source_url || "";

  return (
    <article className="bus-card">
      <div className={`provider-ribbon ${providerInfo.className}`}>
        <span className={`provider-dot ${providerInfo.className}`} />
        {providerName}
      </div>

      <div className="bus-main">
        <div className="operator-section">
          <div className="bus-logo"><span>▰</span></div>
          <div>
            <h3>{bus.operator || "Unknown Operator"}</h3>
            <p>{bus.bus_type || "Bus"}</p>
          </div>
        </div>

        <div className="timing-section">
          <div className="time-block">
            <strong>{bus.departure || "--"}</strong>
            <span>Departure</span>
          </div>

          <div className="duration">
            <div className="duration-line"><i /></div>
            <span>{bus.duration || "--"}</span>
          </div>

          <div className="time-block">
            <strong>{bus.arrival || "--"}</strong>
            <span>Arrival</span>
          </div>
        </div>

        <div className="price-section">
          <span className="price-label">Starting from</span>
          <strong>₹{formatPrice(bus.price)}</strong>
          {bus.original_price && bus.price &&
            Number(bus.original_price) > Number(bus.price) && (
              <span className="original-price">₹{formatPrice(bus.original_price)}</span>
            )}
          <span className="price-note">per passenger</span>
        </div>
      </div>

      <div className="bus-footer">
        <div className="bus-details">
          <span className="detail"><b>◉</b> {bus.seats_available ?? "--"} seats</span>
          <span className="detail rating">★ {bus.rating ?? "N/A"}</span>
          {bus.review_count && (
            <span className="detail">
              {Number(bus.review_count).toLocaleString("en-IN")} reviews
            </span>
          )}
        </div>

        {sourceUrl ? (
          <a className="view-button" href={sourceUrl} target="_blank" rel="noopener noreferrer">
            View on {providerName} <span>↗</span>
          </a>
        ) : (
          <button className="view-button disabled" disabled>Details unavailable</button>
        )}
      </div>
    </article>
  );
}

function formatPrice(price) {
  if (price === null || price === undefined || price === "") return "--";
  return Number(price).toLocaleString("en-IN");
}

function formatDate(date) {
  if (!date) return "";
  return new Date(`${date}T00:00:00`).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export default App;
