const LOGIN_STORAGE_KEY = "neurowaste_user";
let dashboardBins = [];

function getStoredUser() {
  const raw = localStorage.getItem(LOGIN_STORAGE_KEY);
  return raw ? JSON.parse(raw) : null;
}

function setStoredUser(user) {
  localStorage.setItem(LOGIN_STORAGE_KEY, JSON.stringify(user));
}

function clearStoredUser() {
  localStorage.removeItem(LOGIN_STORAGE_KEY);
}

function getInitials(name) {
  return (name || "NW")
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join("");
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Request failed.");
  }
  return data;
}

async function handleLoginPage() {
  const form = document.getElementById("loginForm");
  if (!form) {
    return;
  }

  if (getStoredUser()) {
    window.location.href = "/dashboard";
    return;
  }

  const errorNode = document.getElementById("loginError");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errorNode.hidden = true;

    const payload = {
      user_id: form.user_id.value.trim(),
      password: form.password.value,
    };

    try {
      const result = await fetchJson("/api/login", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setStoredUser(result.user);
      window.location.href = "/dashboard";
    } catch (error) {
      errorNode.textContent = error.message;
      errorNode.hidden = false;
    }
  });
}

function formatPercent(value) {
  return `${Number(value).toFixed(1)}%`;
}

function formatDate(value) {
  return new Date(value).toLocaleString();
}

function statusClass(status) {
  if (status === "Critical") {
    return "status-critical";
  }
  if (status === "Needs Attention") {
    return "status-attention";
  }
  return "status-normal";
}

function renderOverview(summary) {
  const cards = [
    { label: "Bins Monitored", value: summary.totals.bins_monitored },
    { label: "Critical Bins", value: summary.totals.critical_bins },
    { label: "Average Fill", value: `${summary.totals.average_fill}%` },
    { label: "Truck Active", value: summary.totals.truck_id },
  ];

  const container = document.getElementById("overviewCards");
  container.innerHTML = cards
    .map(
      (card) => `
        <article class="overview-card">
          <div class="eyebrow">${card.label}</div>
          <div class="value">${card.value}</div>
        </article>
      `
    )
    .join("");
}

function renderBinCards(bins) {
  const container = document.getElementById("binCards");
  container.innerHTML = bins
    .map(
      (bin) => `
        <article class="bin-card">
          <button type="button" class="bin-tile-button bin-select" data-bin-id="${bin.id}">
            <div class="bin-card-top">
              <div>
                <div class="bin-card-id">${bin.id}</div>
                <div class="bin-card-location">${bin.location}</div>
              </div>
              <span class="bin-card-arrow" aria-hidden="true">+</span>
            </div>
            <span class="status-tag ${statusClass(bin.status)}">${bin.status} | ${formatPercent(bin.total_fill)}</span>
          </button>
        </article>
      `
    )
    .join("");
}

function attachBinCardHandlers() {
  document.querySelectorAll(".bin-select").forEach((button) => {
    button.addEventListener("click", () => {
      const binId = button.dataset.binId;
      openBinDetails(binId);
    });
  });
}

function findBinById(binId) {
  return dashboardBins.find((item) => item.id === binId) || null;
}

function openBinDetails(binId) {
  const bin = findBinById(binId);
  if (!bin) {
    return;
  }

  document.getElementById("detailBinId").textContent = bin.id;
  document.getElementById("detailBinNumber").textContent = bin.number;
  document.getElementById("detailBinArea").textContent = bin.area;
  document.getElementById("detailBinLocation").textContent = bin.location;
  document.getElementById("detailBinHardware").textContent = bin.hardware_id || "N/A";
  document.getElementById("detailBinSensor").textContent = bin.sensor_type || "N/A";
  document.getElementById("detailBinUpdated").textContent = bin.last_updated || "Unknown";
  document.getElementById("detailPlastic").textContent = formatPercent(bin.plastic_fill);
  document.getElementById("detailBiowaste").textContent = formatPercent(bin.biowaste_fill);

  openModal("binDetailModal");
}

function renderFillTable(rows) {
  const tbody = document.getElementById("fillTableBody");
  tbody.innerHTML = rows
    .map(
      (row) => `
        <tr>
          <td>${row.bin_number}</td>
          <td>${row.area}</td>
          <td>${row.location}</td>
          <td>${formatPercent(row.plastic_fill)}</td>
          <td>${formatPercent(row.biowaste_fill)}</td>
          <td>${formatPercent(row.total_fill)}</td>
          <td><span class="status-tag ${statusClass(row.status)}">${row.status}</span></td>
        </tr>
      `
    )
    .join("");
}

function renderAlerts(alerts) {
  const container = document.getElementById("alertList");
  if (!alerts.length) {
    container.innerHTML = `<div class="empty-state">No bins are above the 85% alert threshold right now.</div>`;
    return;
  }

  container.innerHTML = alerts
    .map(
      (alert) => `
        <article class="alert-card">
          <div class="chip">Alert</div>
          <h3>${alert.bin_number} | ${alert.area}</h3>
          <div class="alert-meta">
            <div><strong>Location:</strong> ${alert.location}</div>
            <div><strong>Fill level:</strong> ${formatPercent(alert.fill_level)}</div>
            <div><strong>Message:</strong> ${alert.message}</div>
            <div><strong>Updated:</strong> ${formatDate(alert.updated_at)}</div>
          </div>
        </article>
      `
    )
    .join("");
}

function toMapPoint(bounds, coordinates) {
  const x = ((coordinates.lng - bounds.west) / (bounds.east - bounds.west)) * 100;
  const y = ((bounds.north - coordinates.lat) / (bounds.north - bounds.south)) * 100;
  return { x, y };
}

function renderMap(mapData, truck, stops) {
  const map = document.getElementById("delhiMap");
  const routeCount = document.getElementById("routeCount");
  routeCount.textContent = `${stops.length} stop${stops.length === 1 ? "" : "s"}`;

  const points = [
    { label: truck.id, coordinates: truck.coordinates, type: "truck" },
    ...stops.map((stop) => ({ label: stop.number, coordinates: stop.coordinates, type: "bin" })),
  ].map((item) => ({
    ...item,
    point: toMapPoint(mapData.bounds, item.coordinates),
  }));

  const polyline = points.map((item) => `${item.point.x},${item.point.y}`).join(" ");

  map.innerHTML = `
    <svg class="map-route-line" viewBox="0 0 100 100" preserveAspectRatio="none">
      <polyline
        points="${polyline}"
        fill="none"
        stroke="rgba(24, 122, 79, 0.75)"
        stroke-width="0.8"
        stroke-linecap="round"
        stroke-linejoin="round"
        stroke-dasharray="1.5 1.2"
      />
    </svg>
    ${points
      .map(
        (item) => `
          <div class="map-marker ${item.type}" style="left:${item.point.x}%; top:${item.point.y}%"></div>
          <div class="map-label" style="left:${item.point.x}%; top:${item.point.y}%">${item.label}</div>
        `
      )
      .join("")}
  `;
}

function renderRoute(stops) {
  const container = document.getElementById("routeList");
  if (!stops.length) {
    container.innerHTML = `<div class="empty-state">No bins currently require a collection trip.</div>`;
    return;
  }

  container.innerHTML = stops
    .map(
      (stop, index) => `
        <article class="route-stop">
          <div class="route-index">${index + 1}</div>
          <div class="route-meta">
            <div><strong>${stop.number}</strong> | ${stop.area}</div>
            <div>${stop.location}</div>
            <div>${formatPercent(stop.total_fill)} full | ${stop.distance_km} km from previous stop</div>
          </div>
        </article>
      `
    )
    .join("");
}

function attachDashboardNavigation() {
  const buttons = document.querySelectorAll(".nav-button");
  const views = document.querySelectorAll(".view-panel");

  buttons.forEach((button) => {
    button.addEventListener("click", () => {
      buttons.forEach((item) => item.classList.remove("active"));
      views.forEach((view) => view.classList.remove("active"));
      button.classList.add("active");
      document.getElementById(button.dataset.view).classList.add("active");
    });
  });
}

async function submitBinForm(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const message = document.getElementById("binFormMessage");
  message.hidden = true;
  message.classList.remove("error");

  const formData = new FormData(form);
  const payload = Object.fromEntries(formData.entries());

  try {
    await fetchJson("/api/bins", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    form.reset();
    message.textContent = "Bin added and linked for hardware updates.";
    message.hidden = false;
    await loadDashboardData();
  } catch (error) {
    message.textContent = error.message;
    message.classList.add("error");
    message.hidden = false;
  }
}

function updateLastUpdated() {
  const label = document.getElementById("lastUpdated");
  if (label) {
    label.textContent = `Updated: ${formatDate(new Date())}`;
  }
}

async function loadDashboardData() {
  const [dashboard, binsResult, fillResult, navigation, alerts] = await Promise.all([
    fetchJson("/api/dashboard"),
    fetchJson("/api/bins"),
    fetchJson("/api/fill-levels"),
    fetchJson("/api/navigation"),
    fetchJson("/api/alerts"),
  ]);

  dashboardBins = binsResult.bins;
  renderOverview(dashboard);
  renderBinCards(dashboardBins);
  attachBinCardHandlers();
  renderFillTable(fillResult.fill_levels);
  renderAlerts(alerts.alerts);
  renderMap(navigation.map, navigation.truck, navigation.stops);
  renderRoute(navigation.stops);

  updateLastUpdated();
}

function toggleProfileMenu(forceOpen) {
  const menu = document.getElementById("profileMenu");
  const button = document.getElementById("profileButton");
  if (!menu || !button) {
    return;
  }

  const shouldOpen = typeof forceOpen === "boolean" ? forceOpen : menu.hidden;
  menu.hidden = !shouldOpen;
  button.setAttribute("aria-expanded", String(shouldOpen));
}

function openModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) {
    modal.hidden = false;
  }
}

function closeModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) {
    modal.hidden = true;
  }
}

function attachModalHandlers() {
  document.querySelectorAll("[data-close-modal]").forEach((button) => {
    button.addEventListener("click", () => closeModal(button.dataset.closeModal));
  });

  document.querySelectorAll(".modal-backdrop").forEach((modal) => {
    modal.addEventListener("click", (event) => {
      if (event.target === modal) {
        modal.hidden = true;
      }
    });
  });
}

function attachProfileMenu(user) {
  const profileButton = document.getElementById("profileButton");
  const profileMenu = document.getElementById("profileMenu");
  const logoutButton = document.getElementById("logoutButton");
  const openProfileDetails = document.getElementById("openProfileDetails");
  const openChangePassword = document.getElementById("openChangePassword");

  if (!profileButton || !profileMenu || !logoutButton) {
    return;
  }

  profileButton.addEventListener("click", (event) => {
    event.stopPropagation();
    toggleProfileMenu();
  });

  document.addEventListener("click", (event) => {
    if (!profileMenu.hidden && !profileMenu.contains(event.target) && !profileButton.contains(event.target)) {
      toggleProfileMenu(false);
    }
  });

  openProfileDetails.addEventListener("click", () => {
    toggleProfileMenu(false);
    openModal("profileModal");
  });

  openChangePassword.addEventListener("click", () => {
    toggleProfileMenu(false);
    openModal("passwordModal");
  });

  logoutButton.addEventListener("click", () => {
    clearStoredUser();
    window.location.href = "/";
  });

  document.getElementById("modalProfileName").textContent = user.name;
  document.getElementById("modalProfileId").textContent = user.user_id;
  document.getElementById("modalProfileRole").textContent = user.role;
}

async function attachPasswordForm(user) {
  const form = document.getElementById("changePasswordForm");
  if (!form) {
    return;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = document.getElementById("passwordMessage");
    message.hidden = true;
    message.classList.remove("error");

    const currentPassword = form.current_password.value;
    const newPassword = form.new_password.value;
    const confirmPassword = form.confirm_password.value;

    if (newPassword !== confirmPassword) {
      message.textContent = "New password and confirm password do not match.";
      message.classList.add("error");
      message.hidden = false;
      return;
    }

    try {
      const result = await fetchJson("/api/change-password", {
        method: "POST",
        body: JSON.stringify({
          user_id: user.user_id,
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      message.textContent = result.message;
      message.hidden = false;
      form.reset();
    } catch (error) {
      message.textContent = error.message;
      message.classList.add("error");
      message.hidden = false;
    }
  });
}

async function handleDashboardPage() {
  const summary = document.getElementById("userSummary");
  if (!summary) {
    return;
  }

  const user = getStoredUser();
  if (!user) {
    window.location.href = "/";
    return;
  }

  summary.textContent = `${user.name} | ${user.role}`;
  document.getElementById("profileName").textContent = user.name;
  document.getElementById("profileRole").textContent = `${user.role} | ${user.user_id}`;
  document.getElementById("profileInitials").textContent = getInitials(user.name);

  const binForm = document.getElementById("binForm");
  if (binForm) {
    binForm.addEventListener("submit", submitBinForm);
  }

  attachModalHandlers();
  attachProfileMenu(user);
  attachPasswordForm(user);
  attachDashboardNavigation();

  const addBinButton = document.getElementById("addBinButton");
  const addBinButtonInline = document.getElementById("addBinButtonInline");
  const binFormWrapper = document.getElementById("binFormWrapper");

  const toggleBinForm = () => {
    if (binFormWrapper) {
      binFormWrapper.hidden = !binFormWrapper.hidden;
      const label = binFormWrapper.hidden ? "Add Bin" : "Close Add Bin";
      if (addBinButton) {
        addBinButton.textContent = label;
      }
      if (addBinButtonInline) {
        addBinButtonInline.textContent = label;
      }
    }
  };

  if (addBinButton && binFormWrapper) {
    addBinButton.addEventListener("click", toggleBinForm);
  }

  if (addBinButtonInline && binFormWrapper) {
    addBinButtonInline.addEventListener("click", toggleBinForm);
  }

  const refreshButton = document.getElementById("refreshDashboard");
  if (refreshButton) {
    refreshButton.addEventListener("click", async () => {
      refreshButton.disabled = true;
      refreshButton.textContent = "Refreshing...";
      try {
        await loadDashboardData();
      } finally {
        refreshButton.disabled = false;
        refreshButton.textContent = "Refresh now";
      }
    });
  }

  await loadDashboardData();
  window.setInterval(loadDashboardData, 15000);
}

handleLoginPage();
handleDashboardPage();
