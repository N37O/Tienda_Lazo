const app = document.querySelector("#app");
const toastRegion = document.querySelector("#toast-region");
const API = (window.LAZO_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
const resetTokenFromUrl = new URLSearchParams(window.location.search).get("reset_token") || "";
const moneyFormat = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

// Convierte los estados internos de la API a etiquetas legibles en la interfaz.
const statusNames = {
  pendiente: "Pendiente",
  confirmado: "Confirmado",
  preparando: "Preparando",
  en_camino: "En camino",
  entregado: "Entregado",
  cancelado: "Cancelado",
};

// Estado de la sesion y datos que se muestran en las pantallas.
const state = {
  token: localStorage.getItem("lazo_token") || "",
  user: readStoredUser(),
  authMode: "login",
  resetToken: resetTokenFromUrl,
  clientTab: "store",
  adminTab: "home",
  products: [],
  categories: [],
  search: "",
  categoryId: null,
  cart: { items: [], total: 0 },
  deliveryOptions: null,
  selectedDeliveryDate: "",
  orders: [],
  notifications: [],
  unreadNotifications: 0,
  adminOrders: [],
  couriers: [],
  routes: [],
  employees: [],
  customers: [],
  inventory: [],
  locations: [],
  report: null,
  deliveryReport: null,
  courierOrders: [],
  courierHistory: false,
  courierTab: "orders",
  courierShiftActive: false,
  trackingOrderId: null,
  tracking: null,
  showCheckout: false,
  editProduct: null,
  adminLoading: false,
};

// Referencias a recursos que se mantienen abiertos entre actualizaciones de pantalla.
let trackingSocket = null;
let trackingMap = null;
let trackingCourierMarker = null;
let trackingDestination = null;
let locationsMap = null;
let geoWatchId = null;
let lastLocationSentAt = 0;
let locationsRefreshTimer = null;

// Recupera el perfil guardado; si el almacenamiento esta danado, inicia sin perfil.
function readStoredUser() {
  try {
    return JSON.parse(localStorage.getItem("lazo_user") || "null");
  } catch {
    return null;
  }
}

// Escapa caracteres especiales antes de insertar datos de la API dentro de HTML.
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

// Funciones de presentacion para importes, fechas, estados y avisos breves.
function money(value) {
  return moneyFormat.format(Number(value) || 0);
}

function notificationBadge() {
  return state.unreadNotifications > 0
    ? `<span class="notification-count" aria-label="${state.unreadNotifications} notificaciones no leídas">${state.unreadNotifications}</span>`
    : "";
}

function dateTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString("es-MX", { dateStyle: "medium", timeStyle: "short" });
}

function dateLabel(value) {
  if (!value) return "—";
  const date = new Date(`${value}T12:00:00`);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleDateString("es-MX", { dateStyle: "full" });
}

function statusBadge(status) {
  return `<span class="badge ${escapeHtml(status)}">${escapeHtml(statusNames[status] || status)}</span>`;
}

function toast(message, type = "success") {
  const item = document.createElement("div");
  item.className = `toast ${type}`;
  item.textContent = message;
  toastRegion.append(item);
  window.setTimeout(() => item.remove(), 4800);
}

function errorText(error) {
  const detail = error?.detail;
  if (Array.isArray(detail)) {
    return detail.map((entry) => typeof entry === "string" ? entry : entry.msg || "Dato inválido").join(". ");
  }
  return detail || error?.message || "Ocurrió un error inesperado.";
}

// Cliente HTTP comun: anade autenticacion, convierte cuerpos y muestra errores de la API.
async function api(path, options = {}) {
  const headers = { Accept: "application/json", ...(options.headers || {}) };
  if (state.token && options.auth !== false) headers.Authorization = `Bearer ${state.token}`;
  const init = { method: options.method || "GET", headers };
  if (options.form) {
    headers["Content-Type"] = "application/x-www-form-urlencoded";
    init.body = new URLSearchParams(options.form);
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(options.body);
  }
  let response;
  try {
    response = await fetch(`${API}${path}`, init);
  } catch {
    throw new Error("No se pudo conectar con la API. Comprueba que FastAPI esté iniciada.");
  }
  const raw = response.status === 204 ? "" : await response.text();
  let result = null;
  if (raw) {
    try { result = JSON.parse(raw); } catch { result = raw; }
  }
  if (!response.ok) {
    throw { status: response.status, detail: result?.detail || result || `Error HTTP ${response.status}` };
  }
  return result;
}

// Componentes compartidos por las pantallas de todos los perfiles.
function brand() {
  return `<a class="brand" href="#" data-action="home">
    <img class="brand-logo" src="./image/logo_tienda_lazo.jpeg" alt="">
    <span class="brand-name">Súper Tienda Lazo<small>Fresco, fácil y cerca</small></span>
  </a>`;
}

function header(active = "") {
  const roleName = { cliente: "Cliente", repartidor: "Repartidor", admin: "Administración", empleado: "Empleado" }[state.user?.role] || "";
  let links = "";
  if (state.user?.role === "cliente") {
    links = `<button class="nav-link ${active === "store" ? "active" : ""}" data-action="client-tab" data-tab="store">Tienda</button>
      <button class="nav-link ${active === "orders" ? "active" : ""}" data-action="client-tab" data-tab="orders">Mis pedidos</button>
      <button class="nav-link ${active === "notifications" ? "active" : ""}" data-action="client-tab" data-tab="notifications">Avisos ${notificationBadge()}</button>`;
  } else if (state.user?.role === "repartidor") {
    links = `<button class="nav-link ${active !== "notifications" ? "active" : ""}" data-action="courier-home">Mi jornada</button>
      <button class="nav-link ${active === "notifications" ? "active" : ""}" data-action="courier-notifications">Avisos ${notificationBadge()}</button>`;
  } else if (state.user?.role === "admin") {
    links = `<button class="nav-link active" data-action="admin-tab" data-tab="home">Panel de control</button>`;
  } else if (state.user?.role === "empleado") {
    links = `<button class="nav-link active" data-action="admin-tab" data-tab="orders">Panel operativo</button>`;
  }
  return `<header class="topbar">${brand()}<nav class="nav-links">${links}</nav>
    <div class="top-actions"><span class="user-chip">${escapeHtml(state.user?.full_name || "")}<small>${roleName}</small></span>
      <button class="icon-button" data-action="logout" title="Cerrar sesión">Salir</button></div></header>`;
}

function shell(content, active = "") {
  return `<div class="app-shell">${header(active)}${content}<footer class="footer">Súper Tienda Lazo · Compra local, recibe en casa</footer></div>`;
}

// Dibuja el login, registro, solicitud de recuperacion o cambio de contrasena.
function renderAuth() {
  const register = state.authMode === "register";
  const forgot = state.authMode === "forgot" && !state.resetToken;
  const resetting = Boolean(state.resetToken);
  const formId = register ? "register-form"
    : forgot ? "forgot-password-form"
      : resetting ? "reset-password-form" : "login-form";
  const title = register ? "Crea tu cuenta"
    : forgot ? "Recupera tu contraseña"
      : resetting ? "Elige una contraseña nueva" : "Bienvenido de vuelta";
  const subtitle = register ? "Regístrate para empezar a comprar en Súper Tienda Lazo."
    : forgot ? "Te enviaremos un enlace si encontramos una cuenta asociada a ese correo."
      : resetting ? "El enlace es de un solo uso y vence pronto."
        : "Ingresa a tu cuenta para continuar.";
  app.innerHTML = `<main class="auth-page">
    <section class="auth-showcase"><div class="auth-showcase-content">
      <span class="eyebrow">Tu tienda de siempre, ahora en línea</span>
      <h1>Lo que necesitas, a un clic de tu casa.</h1>
      <p>Explora productos, arma tu pedido y sigue la entrega desde que sale de la tienda hasta tu puerta.</p>
      <div class="auth-features"><span>Compra segura</span><span>Entrega local</span><span>Seguimiento en vivo</span></div>
    </div></section>
    <section class="auth-panel">
      ${brand()}
      <h2>${title}</h2>
      <p>${subtitle}</p>
      <form class="auth-form" id="${formId}">
        ${register ? `<div class="form-field"><label for="full-name">Nombre completo</label><input id="full-name" name="full_name" required minlength="2" maxlength="120" autocomplete="name"></div>
          <div class="form-field"><label for="phone">Teléfono <span class="muted">(opcional)</span></label><input id="phone" name="phone" maxlength="20" autocomplete="tel"></div>` : ""}
        ${resetting ? `<div class="form-field"><label for="new-password">Nueva contraseña</label><input id="new-password" name="new_password" type="password" required minlength="8" maxlength="128" autocomplete="new-password"></div>
          <div class="form-field"><label for="confirm-password">Confirma la contraseña</label><input id="confirm-password" name="confirm_password" type="password" required minlength="8" maxlength="128" autocomplete="new-password"></div>`
          : `<div class="form-field"><label for="email">Correo electrónico</label><input id="email" name="email" type="email" required autocomplete="email"></div>
            ${!forgot ? `<div class="form-field"><label for="password">Contraseña</label><input id="password" name="password" type="password" required ${register ? 'minlength="8"' : ""} autocomplete="${register ? "new-password" : "current-password"}"></div>` : ""}`}
        <button class="button" type="submit">${register ? "Crear cuenta" : forgot ? "Enviar enlace" : resetting ? "Guardar contraseña" : "Iniciar sesión"} <span>→</span></button>
      </form>
      ${!register && !forgot && !resetting ? `<div class="auth-switch"><button data-action="forgot-password">¿Olvidaste tu contraseña?</button></div>` : ""}
      ${register ? `<div class="auth-switch">¿Ya tienes cuenta? <button data-action="auth-mode" data-mode="login">Inicia sesión</button></div>`
        : forgot || resetting ? `<div class="auth-switch"><button data-action="${resetting ? "cancel-password-reset" : "auth-mode"}" ${forgot ? 'data-mode="login"' : ""}>Volver al inicio de sesión</button></div>`
          : `<div class="auth-switch">¿Primera vez por aquí? <button data-action="auth-mode" data-mode="register">Crea tu cuenta</button></div>
            <div class="role-note">Repartidores y administración: inicia sesión con la cuenta que te proporcionó la tienda.</div>`}
    </section>
  </main>`;
}

// Funciones que construyen los elementos del catalogo y carrito para el cliente.
function productCard(product) {
  const category = state.categories.find((item) => item.id === product.category_id);
  const image = product.image_url
    ? `<img src="${escapeHtml(product.image_url)}" alt="${escapeHtml(product.name)}" loading="lazy" onerror="this.parentElement.textContent='🥬'">`
    : "🥬";
  return `<article class="product-card">
    <div class="product-image">${image}</div>
    <div class="product-info">
      <span class="product-category">${escapeHtml(category?.name || "Selección Lazo")}</span>
      <h3>${escapeHtml(product.name)}</h3>
      <div class="product-stock">${product.stock > 0 ? `${product.stock} disponibles` : "Agotado"}</div>
      <div class="product-bottom"><span class="product-price">${money(product.price)}</span>
        <button class="button small-button" data-action="add-cart" data-id="${product.id}" ${product.stock <= 0 ? "disabled" : ""}>＋ Agregar</button>
      </div>
    </div>
  </article>`;
}

function filteredProducts() {
  const term = state.search.trim().toLocaleLowerCase("es");
  return state.products.filter((product) => {
    const matchesText = !term || `${product.name} ${product.description || ""}`.toLocaleLowerCase("es").includes(term);
    const matchesCategory = !state.categoryId || product.category_id === state.categoryId;
    return matchesText && matchesCategory;
  });
}

function renderProductGrid() {
  const grid = document.querySelector("#product-grid");
  if (!grid) return;
  const products = filteredProducts();
  grid.innerHTML = products.length
    ? products.map(productCard).join("")
    : `<div class="empty card" style="grid-column:1/-1"><div class="empty-icon">🛍️</div>No encontramos productos. Prueba otra búsqueda o categoría.</div>`;
}

function cartMarkup() {
  const items = state.cart.items || [];
  if (!items.length) return `<div class="empty"><div class="empty-icon">🧺</div>Tu carrito está vacío.<br>Explora la tienda y agrega tus favoritos.</div>`;
  return items.map((item) => `<div class="cart-row">
    <div><div class="cart-item-title">${escapeHtml(item.product.name)}</div>
      <div class="cart-item-meta">${money(item.product.price)} c/u</div>
      <div class="qty-control"><button data-action="cart-qty" data-id="${item.product.id}" data-qty="${item.quantity - 1}" aria-label="Disminuir">−</button>
        <span>${item.quantity}</span><button data-action="cart-qty" data-id="${item.product.id}" data-qty="${item.quantity + 1}" aria-label="Aumentar">+</button></div>
    </div><div class="cart-row-total">${money(item.subtotal)}<br><button class="text-button small" data-action="remove-cart" data-id="${item.product.id}">Quitar</button></div>
  </div>`).join("");
}

function checkoutModal() {
  if (!state.showCheckout) return "";
  const options = state.deliveryOptions;
  const selectedDate = state.selectedDeliveryDate || (options.today_available ? options.today : options.tomorrow);
  const tomorrowFee = Number(options.tomorrow_delivery_fee) || 0;
  const deliveryFee = selectedDate === options.tomorrow ? tomorrowFee : 0;
  const total = Number(state.cart.total) + deliveryFee;
  return `<div class="modal-backdrop" data-action="close-checkout-backdrop"><section class="modal" role="dialog" aria-modal="true" aria-labelledby="checkout-title">
    <div class="modal-head"><div><span class="eyebrow">Último paso</span><h2 id="checkout-title">Datos de entrega</h2></div>
      <button class="icon-button" data-action="close-checkout" aria-label="Cerrar">×</button></div>
    <form id="checkout-form">
      <div class="form-field"><label for="requested-delivery-date">Fecha de entrega solicitada</label>
        <select id="requested-delivery-date" name="requested_delivery_date" required>
          <option value="${options.today}" ${selectedDate === options.today ? "selected" : ""} ${options.today_available ? "" : "disabled"}>Hoy · ${dateLabel(options.today)}${options.today_available ? "" : " · No disponible"}</option>
          <option value="${options.tomorrow}" ${selectedDate === options.tomorrow ? "selected" : ""}>Mañana · ${dateLabel(options.tomorrow)}${tomorrowFee > 0 ? ` · Envío ${money(tomorrowFee)}` : ""}</option>
        </select>
      </div>
      ${options.today_available ? "" : `<p class="helper">El repartidor ya salió a entregar. Los pedidos nuevos se programan para mañana e incluyen ${money(tomorrowFee)} de envío.</p>`}
      <div class="form-field"><label for="delivery-address">Dirección completa</label><input id="delivery-address" name="delivery_address" required minlength="5" maxlength="255" placeholder="Calle, número, colonia y referencias"></div>
      <div class="input-row">
        <div class="form-field"><label for="delivery-latitude">Latitud</label><input id="delivery-latitude" name="delivery_latitude" type="number" step="any" min="-90" max="90" required placeholder="19.4326"></div>
        <div class="form-field"><label for="delivery-longitude">Longitud</label><input id="delivery-longitude" name="delivery_longitude" type="number" step="any" min="-180" max="180" required placeholder="-99.1332"></div>
      </div>
      <button class="button secondary small-button" type="button" data-action="locate-customer">◎ Usar mi ubicación</button>
      <div class="form-field" style="margin-top:14px"><label for="delivery-notes">Notas para la entrega <span class="muted">(opcional)</span></label><textarea id="delivery-notes" name="notes" maxlength="300" placeholder="Indicaciones para encontrar tu domicilio"></textarea></div>
      <p class="helper">La ubicación se utiliza para mostrar el seguimiento del pedido y calcular una hora aproximada de llegada.</p>
      <div class="checkout-totals"><div><span>Productos</span><strong>${money(state.cart.total)}</strong></div>
        <div><span>Envío</span><strong id="checkout-shipping-fee">${money(deliveryFee)}</strong></div>
        <div class="checkout-grand-total"><span>Total</span><strong id="checkout-total">${money(total)}</strong></div></div>
      <input type="hidden" name="expected_delivery_fee" id="expected-delivery-fee" value="${deliveryFee.toFixed(2)}">
      <div class="modal-actions"><button class="button secondary" type="button" data-action="close-checkout">Volver</button><button class="button" id="checkout-confirm" type="submit">Confirmar pedido · ${money(total)}</button></div>
    </form>
  </section></div>`;
}

function updateCheckoutTotals() {
  const options = state.deliveryOptions;
  const selectedDate = document.querySelector("#requested-delivery-date")?.value;
  if (!options || !selectedDate) return;
  state.selectedDeliveryDate = selectedDate;
  const deliveryFee = selectedDate === options.tomorrow ? Number(options.tomorrow_delivery_fee) || 0 : 0;
  const total = Number(state.cart.total) + deliveryFee;
  const feeNode = document.querySelector("#checkout-shipping-fee");
  const totalNode = document.querySelector("#checkout-total");
  const confirmButton = document.querySelector("#checkout-confirm");
  const feeInput = document.querySelector("#expected-delivery-fee");
  if (feeNode) feeNode.textContent = money(deliveryFee);
  if (totalNode) totalNode.textContent = money(total);
  if (confirmButton) confirmButton.textContent = `Confirmar pedido · ${money(total)}`;
  if (feeInput) feeInput.value = deliveryFee.toFixed(2);
}

// Pagina principal de compra: busqueda, filtros, productos y resumen del carrito.
function renderStore() {
  const categoryChips = [`<button class="category-chip ${!state.categoryId ? "active" : ""}" data-action="category-filter" data-id="">Todos</button>`]
    .concat(state.categories.map((category) => `<button class="category-chip ${state.categoryId === category.id ? "active" : ""}" data-action="category-filter" data-id="${category.id}">${escapeHtml(category.name)}</button>`))
    .join("");
  return `<main class="page-wrap">
    <section class="hero"><div class="hero-content"><span class="eyebrow">El mercado del barrio, en tu pantalla</span>
      <h1>Una buena compra empieza aquí.</h1>
      <p>Encuentra tus productos favoritos, arma tu pedido y recibe todo en casa con seguimiento de tu entrega.</p>
      <button class="button" data-action="scroll-catalog">Explorar productos <span>↓</span></button></div></section>
    <div class="section-heading"><div><span class="eyebrow">Hecho fácil para ti</span><h2>Compra para tu hogar</h2></div><span class="muted small">${state.products.length} productos disponibles</span></div>
    <div class="catalog-layout" id="catalog">
      <section>
        <div class="catalog-tools"><label class="search-box"><span class="search-icon">⌕</span><input id="product-search" type="search" placeholder="Busca un producto..." value="${escapeHtml(state.search)}"></label>
          <span class="muted small">Precios en USD</span></div>
        <div class="category-list">${categoryChips}</div>
        <div class="product-grid" id="product-grid"></div>
      </section>
      <aside class="card cart-card"><div class="cart-head"><h2>Tu carrito <span class="muted small">(${(state.cart.items || []).reduce((n, item) => n + item.quantity, 0)})</span></h2></div>
        <div class="cart-content">${cartMarkup()}</div>
        <div class="cart-footer"><div class="total-row"><span>Total</span><span>${money(state.cart.total)}</span></div>
          <button class="button" data-action="checkout" ${(state.cart.items || []).length === 0 ? "disabled" : ""}>Continuar al pago</button></div>
      </aside>
    </div>
  </main>${checkoutModal()}`;
}

// Tarjetas del historial y bloques de seguimiento que ve el cliente.
function orderItemsText(order) {
  return (order.items || []).map((item) => `${item.quantity} × ${escapeHtml(item.product_name)}`).join("<br>");
}

function receiptMarkup(order) {
  const itemsTotal = (order.items || []).reduce((total, item) => total + Number(item.subtotal), 0);
  const deliveryFee = Number(order.delivery_fee) || 0;
  return `<section class="receipt" aria-label="Comprobante de compra del pedido ${order.id}">
    <div class="receipt-heading"><h4>Comprobante de compra</h4><span>Pedido #${order.id}</span></div>
    <div class="receipt-details">
      <div><span>Fecha solicitada</span><strong>${order.requested_delivery_date ? dateLabel(order.requested_delivery_date) : dateTime(order.created_at)}</strong></div>
      <div><span>Fecha de entrega</span><strong>${dateTime(order.delivered_at)}</strong></div>
      <div><span>Repartidor</span><strong>${escapeHtml(order.courier?.full_name || "No asignado")}</strong></div>
    </div>
    <div class="table-wrap"><table><thead><tr><th>Producto</th><th>Cantidad</th><th>Precio unitario</th><th>Importe</th></tr></thead><tbody>
      ${(order.items || []).map((item) => `<tr><td>${escapeHtml(item.product_name)}</td><td>${item.quantity}</td><td>${money(item.unit_price)}</td><td>${money(item.subtotal)}</td></tr>`).join("")}
    </tbody><tfoot><tr><th colspan="3">Subtotal de productos</th><th>${money(itemsTotal)}</th></tr>
      ${deliveryFee > 0 ? `<tr><th colspan="3">Envío</th><th>${money(deliveryFee)}</th></tr>` : ""}
      <tr><th colspan="3">Total</th><th>${money(order.total)}</th></tr></tfoot></table></div>
  </section>`;
}

function orderCard(order, admin = false) {
  const canCancel = !admin && ["pendiente", "confirmado"].includes(order.status);
  const track = !admin && order.courier_id && ["preparando", "en_camino"].includes(order.status);
  return `<article class="card order-card">
    <div class="order-top"><div><h3>Pedido #${order.id}</h3><span class="muted small">${dateTime(order.created_at)}</span></div>${statusBadge(order.status)}</div>
    <div class="order-items">${orderItemsText(order)}<br><span class="muted">${escapeHtml(order.delivery_address)}</span>
      ${admin ? `<br><span class="muted">Cliente: ${escapeHtml(order.customer?.full_name || "—")} · Repartidor: ${escapeHtml(order.courier?.full_name || "Sin asignar")}</span>` : ""}
    </div>
    <div class="order-footer"><strong>${money(order.total)}</strong><div class="table-actions">
      ${track ? `<button class="button secondary small-button" data-action="track-order" data-id="${order.id}">Ver seguimiento</button>` : ""}
      ${canCancel ? `<button class="button danger small-button" data-action="cancel-order" data-id="${order.id}">Cancelar</button>` : ""}
    </div></div>
    ${!admin && order.status === "entregado" ? receiptMarkup(order) : ""}
    ${!admin && state.trackingOrderId === order.id ? trackingMarkup(order) : ""}
  </article>`;
}

function trackingMarkup(order) {
  const tracking = state.tracking;
  const summary = tracking
    ? `<strong>${escapeHtml(statusNames[tracking.status] || tracking.status)}</strong>
      ${tracking.courier_name ? ` · Repartidor: ${escapeHtml(tracking.courier_name)}` : ""}
      ${tracking.eta_minutes ? `<br>Tiempo aproximado: ${tracking.eta_minutes} min · Distancia: ${tracking.distance_km} km` : ""}
      ${tracking.location_updated_at ? `<br><span class="muted">Ubicación actualizada ${dateTime(tracking.location_updated_at)}</span>` : ""}`
    : "Conectando con el seguimiento...";
  return `<div class="tracking-box"><div id="tracking-readout">${summary}</div>
    <div id="tracking-map" class="tracking-map"><div class="map-placeholder">Esperando la ubicación del repartidor...</div></div>
    <div class="map-links"><a target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${order.delivery_latitude}&mlon=${order.delivery_longitude}#map=16/${order.delivery_latitude}/${order.delivery_longitude}">Ver destino en OpenStreetMap ↗</a></div>
  </div>`;
}

function renderClientOrders() {
  const orders = state.orders || [];
  return `<main class="page-wrap"><div class="dashboard-title"><div><span class="eyebrow">Tu actividad</span><h1>Mis pedidos</h1><p>Consulta el estado de tus compras y el seguimiento de tus entregas.</p></div>
    <button class="button secondary small-button" data-action="refresh-client">Actualizar</button></div>
    ${orders.length ? orders.map((order) => orderCard(order)).join("") : `<div class="card empty"><div class="empty-icon">📦</div>Aún no tienes pedidos.<br>Cuando compres, aparecerán aquí.</div>`}
  </main>`;
}

function renderNotifications() {
  return `<main class="page-wrap"><div class="dashboard-title"><div><span class="eyebrow">Novedades</span><h1>Notificaciones</h1><p>Recibe actualizaciones de tus pedidos y entregas.</p></div>
    <button class="button secondary small-button" data-action="refresh-notifications">Actualizar</button></div>${notificationsListMarkup()}</main>`;
}

function notificationsListMarkup() {
  const notifications = state.notifications || [];
  return `<div class="notification-toolbar"><span class="muted">${state.unreadNotifications} sin leer</span>
    <button class="button secondary small-button" data-action="read-all-notifications" ${state.unreadNotifications === 0 ? "disabled" : ""}>Marcar todas como leídas</button></div>
    ${notifications.length ? notifications.map((item) => `<article class="card notice ${item.is_read ? "" : "unread"}">
      <div class="notification-row"><div><strong>${escapeHtml(item.message)}</strong><div class="muted small" style="margin-top:6px">${dateTime(item.created_at)}</div></div>
        ${item.is_read ? "" : `<button class="button secondary small-button" data-action="read-notification" data-id="${item.id}">Marcar leída</button>`}</div></article>`).join("")
      : `<div class="card empty"><div class="empty-icon">🔔</div>No tienes notificaciones por ahora.</div>`}`;
}

// Elige que pantalla de cliente mostrar y conecta los componentes despues de dibujar.
function renderClient() {
  let content = "";
  if (state.clientTab === "orders") content = renderClientOrders();
  else if (state.clientTab === "notifications") content = renderNotifications();
  else content = renderStore();
  app.innerHTML = shell(content, state.clientTab);
  if (state.clientTab === "store") renderProductGrid();
  if (state.clientTab === "orders" && state.trackingOrderId) setTimeout(initializeTrackingMap, 0);
}

const adminItems = [
  ["home", "⌂", "Resumen"],
  ["orders", "▤", "Pedidos"],
  ["routes", "⌖", "Rutas"],
  ["employees", "♟", "Empleados"],
  ["products", "◈", "Productos"],
  ["categories", "▦", "Categorías"],
  ["inventory", "▥", "Inventario"],
  ["couriers", "◎", "Repartidores"],
  ["customers", "♙", "Clientes"],
  ["locations", "⌖", "Ubicaciones"],
  ["reports", "▧", "Reportes"],
  ["notifications", "♢", "Avisos"],
];

// Componentes visuales reutilizados por el panel de administracion.
function adminNav() {
  const items = state.user.role === "empleado"
    ? adminItems.filter(([id]) => ["orders", "routes", "couriers", "locations", "products", "notifications"].includes(id))
    : adminItems;
  return `<aside class="card side-nav"><div class="side-label">${state.user.role === "empleado" ? "Operación" : "Gestión de tienda"}</div>${items.map(([id, icon, label]) =>
    `<button class="nav-link ${state.adminTab === id ? "active" : ""}" data-action="admin-tab" data-tab="${id}"><span>${icon}</span>${label}${id === "notifications" ? notificationBadge() : ""}</button>`
  ).join("")}</aside>`;
}

function panel(title, content, extra = "") {
  return `<section class="card panel"><div class="panel-head"><h2>${title}</h2>${extra}</div>${content}</section>`;
}

function adminStats() {
  const orders = state.adminOrders || [];
  const sales = orders.filter((item) => item.status !== "cancelado").reduce((sum, item) => sum + Number(item.total), 0);
  const pending = orders.filter((item) => ["pendiente", "confirmado", "preparando"].includes(item.status)).length;
  const active = state.couriers.filter((item) => item.is_active).length;
  const low = state.inventory.filter((item) => item.stock <= 5 && item.is_active).length;
  return `<div class="stats-grid">
    <article class="card stat-card"><span class="stat-label">Pedidos recientes</span><div class="stat-value">${orders.length}</div><span class="stat-foot">Últimos pedidos recibidos</span></article>
    <article class="card stat-card"><span class="stat-label">Ventas registradas</span><div class="stat-value">${money(sales)}</div><span class="stat-foot">Pedidos no cancelados en la lista</span></article>
    <article class="card stat-card"><span class="stat-label">Por atender</span><div class="stat-value">${pending}</div><span class="stat-foot">Pendientes, confirmados o en preparación</span></article>
    <article class="card stat-card"><span class="stat-label">Alertas de inventario</span><div class="stat-value">${low}</div><span class="stat-foot">${active} repartidores activos</span></article>
  </div>`;
}

// Tablas de administracion para pedidos, productos, categorias, cuentas e inventario.
function adminOrdersTable() {
  if (!state.adminOrders.length) return `<div class="empty">Todavía no hay pedidos registrados.</div>`;
  return `<div class="table-wrap"><table><thead><tr><th>Pedido</th><th>Cliente y destino</th><th>Estado</th><th>Total</th><th>Acciones</th></tr></thead><tbody>
    ${state.adminOrders.map((order) => {
      const next = order.status === "pendiente" ? ["confirmado", "cancelado"]
        : order.status === "confirmado" ? ["preparando", "cancelado"]
          : order.status === "preparando" ? ["cancelado"] : [];
      const canAssign = ["confirmado", "preparando"].includes(order.status);
      return `<tr><td><strong>#${order.id}</strong><br><span class="muted">${dateTime(order.created_at)}</span></td>
        <td>${escapeHtml(order.customer?.full_name || "—")}<br><span class="muted">${escapeHtml(order.delivery_address)}</span></td>
        <td>${statusBadge(order.status)}<br><strong>${escapeHtml(order.delivery_route?.name || "Sin ruta")}</strong><br>
          <span class="muted">${order.delivery_route ? `Entrega: ${escapeHtml(deliveryDayName(order.delivery_route.delivery_day))}` : "Sin ruta asignada"} · ${escapeHtml(order.courier?.full_name || "Sin repartidor")}</span></td>
        <td><strong>${money(order.total)}</strong></td>
        <td><div class="table-actions">
          ${next.length ? `<select id="status-${order.id}" aria-label="Nuevo estado">${next.map((s) => `<option value="${s}">${escapeHtml(statusNames[s])}</option>`).join("")}</select><button class="button small-button" data-action="admin-status" data-id="${order.id}">Guardar</button>` : ""}
          ${canAssign ? `<select id="route-${order.id}" aria-label="Ruta de entrega"><option value="">Selecciona ruta...</option>${state.routes.map((route) => `<option value="${route.id}" ${route.id === order.delivery_route?.id ? "selected" : ""}>${escapeHtml(route.name)} · ${escapeHtml(route.delivery_day)}</option>`).join("")}</select>
            <select id="courier-${order.id}" aria-label="Repartidor">${routeCourierOptions(order.delivery_route?.id, order.courier?.id)}</select>
            <button class="button secondary small-button" data-action="assign-order" data-id="${order.id}">Asignar</button>` : ""}
        </div></td></tr>`;
    }).join("")}
  </tbody></table></div>`;
}

function routeCourierOptions(routeId, selectedCourierId = null) {
  const route = state.routes.find((item) => item.id === Number(routeId));
  if (!route) return `<option value="">Selecciona una ruta primero</option>`;
  const couriers = route.couriers.filter((courier) => courier.is_active);
  return `<option value="">Selecciona repartidor...</option>${couriers.map((courier) =>
    `<option value="${courier.id}" ${courier.id === Number(selectedCourierId) ? "selected" : ""}>${escapeHtml(courier.full_name)}</option>`
  ).join("")}`;
}

const deliveryDays = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"];
const deliveryDayLabels = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];

function routeDayOptions(selectedDay = "lunes") {
  return deliveryDays.map((day, index) =>
    `<option value="${day}" ${day === selectedDay ? "selected" : ""}>${deliveryDayLabels[index]}</option>`
  ).join("");
}

function deliveryDayName(day) {
  const index = deliveryDays.indexOf(day);
  return index < 0 ? day : deliveryDayLabels[index];
}

function currentDeliveryDay() {
  const englishDay = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/El_Salvador",
    weekday: "long",
  }).format(new Date()).toLowerCase();
  const dayIndex = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].indexOf(englishDay);
  return deliveryDays[dayIndex];
}

function routeCourierCheckboxes(selectedIds = []) {
  const activeCouriers = state.couriers.filter((courier) => courier.is_active);
  if (!activeCouriers.length) return `<span class="muted small">Primero registra un repartidor activo.</span>`;
  return activeCouriers.map((courier) =>
    `<label class="route-courier-option"><input type="checkbox" name="courier_ids" value="${courier.id}" ${selectedIds.includes(courier.id) ? "checked" : ""}>${escapeHtml(courier.full_name)}</label>`
  ).join("");
}

function routeTable() {
  if (!state.routes.length) return `<div class="empty">Aún no hay rutas de entrega.</div>`;
  return `<div class="route-list">${state.routes.map((route) => `<form class="card route-editor" data-route-form="${route.id}">
    <div class="route-editor-heading"><strong>${escapeHtml(route.name)}</strong><span class="badge">${escapeHtml(route.delivery_day)}</span></div>
    <div class="route-editor-fields"><div class="form-field"><label>Nombre de la ruta</label><input name="name" required minlength="2" maxlength="80" value="${escapeHtml(route.name)}"></div>
      <div class="form-field"><label>Día de entrega</label><select name="delivery_day" required>${routeDayOptions(route.delivery_day)}</select></div></div>
    <fieldset class="route-couriers"><legend>Repartidores asignados</legend>${routeCourierCheckboxes(route.couriers.map((courier) => courier.id))}</fieldset>
    <div class="table-actions"><button class="button small-button" type="submit">Guardar cambios</button>
      <button class="button danger small-button" type="button" data-action="delete-route" data-id="${route.id}">Eliminar ruta</button>
      <span class="muted small">${route.couriers.length} repartidor(es) asignado(s)</span></div>
  </form>`).join("")}</div>`;
}

function productTable() {
  if (!state.products.length) return `<div class="empty">No hay productos. Usa el formulario para crear el primero.</div>`;
  const canManage = ["admin", "empleado"].includes(state.user.role);
  return `<div class="table-wrap"><table><thead><tr><th>Producto</th><th>Precio</th><th>Stock</th><th>Estado</th>${canManage ? "<th>Acciones</th>" : ""}</tr></thead><tbody>
    ${state.products.map((product) => `<tr><td><strong>${escapeHtml(product.name)}</strong><br><span class="muted">${escapeHtml(state.categories.find((c) => c.id === product.category_id)?.name || "—")}</span></td>
      <td>${money(product.price)}</td><td>${canManage ? `<form class="table-actions" data-stock-form="${product.id}"><input aria-label="Stock" name="stock" type="number" min="0" max="1000000" step="1" required value="${product.stock}" style="width:82px;min-height:34px"><button class="button secondary small-button" type="submit">Guardar</button></form>` : product.stock}</td>
      <td>${product.is_active ? `<span class="badge entregado">Activo</span>` : `<span class="badge cancelado">Inactivo</span>`}</td>
      ${canManage ? `<td><div class="table-actions"><button class="button secondary small-button" data-action="edit-product" data-id="${product.id}">Editar</button>
        ${product.is_active ? `<button class="button danger small-button" data-action="deactivate-product" data-id="${product.id}">Eliminar</button>` : ""}</div></td>` : ""}
    </tr>`).join("")}
  </tbody></table></div>`;
}

function productForm() {
  return `<form class="inline-form" id="product-form">
    <div class="form-field wide"><label>Nombre</label><input name="name" required minlength="2" maxlength="150" placeholder="Ej. Manzana roja"></div>
    <div class="form-field"><label>Precio</label><input name="price" type="number" min="0.01" step="0.01" required placeholder="0.00"></div>
    <div class="form-field"><label>Stock inicial</label><input name="stock" type="number" min="0" max="1000000" value="0" required></div>
    <div class="form-field"><label>Categoría</label><select name="category_id" required><option value="">Elige...</option>${state.categories.map((category) => `<option value="${category.id}">${escapeHtml(category.name)}</option>`).join("")}</select></div>
    <div class="form-field wide"><label>Imagen (URL opcional)</label><input name="image_url" type="url" maxlength="500" placeholder="https://..."></div>
    <button class="button" type="submit">Agregar producto</button>
  </form>`;
}

function categoryTable() {
  if (!state.categories.length) return `<div class="empty">Aún no hay categorías.</div>`;
  return `<div class="table-wrap"><table><thead><tr><th>Nombre</th><th>Descripción</th><th>Acciones</th></tr></thead><tbody>
    ${state.categories.map((category) => `<tr><td><input id="category-name-${category.id}" value="${escapeHtml(category.name)}" maxlength="80"></td>
      <td><input id="category-description-${category.id}" value="${escapeHtml(category.description || "")}" maxlength="255"></td>
      <td><div class="table-actions"><button class="button small-button" data-action="save-category" data-id="${category.id}">Guardar</button><button class="button danger small-button" data-action="delete-category" data-id="${category.id}">Eliminar</button></div></td></tr>`).join("")}
  </tbody></table></div>`;
}

function courierTable() {
  if (!state.couriers.length) return `<div class="empty">No hay repartidores registrados.</div>`;
  const canManage = state.user.role === "admin";
  return `<div class="table-wrap"><table><thead><tr><th>Repartidor</th><th>Teléfono</th><th>Estado</th>${canManage ? "<th>Acción</th>" : ""}</tr></thead><tbody>
    ${state.couriers.map((courier) => `<tr><td><strong>${escapeHtml(courier.full_name)}</strong><br><span class="muted">${escapeHtml(courier.email)}</span></td>
      <td>${escapeHtml(courier.phone || "—")}</td><td>${courier.is_active ? `<span class="badge entregado">Activo</span>` : `<span class="badge cancelado">Inactivo</span>`}</td>
      ${canManage ? `<td><button class="button ${courier.is_active ? "danger" : "secondary"} small-button" data-action="toggle-user" data-id="${courier.id}" data-active="${courier.is_active}">${courier.is_active ? "Desactivar" : "Activar"}</button></td>` : ""}</tr>`).join("")}
  </tbody></table></div>`;
}

function employeeTable() {
  if (!state.employees.length) return `<div class="empty">Aún no hay cuentas de empleados.</div>`;
  return `<div class="table-wrap"><table><thead><tr><th>Empleado</th><th>Teléfono</th><th>Estado</th><th>Acción</th></tr></thead><tbody>
    ${state.employees.map((employee) => `<tr><td><strong>${escapeHtml(employee.full_name)}</strong><br><span class="muted">${escapeHtml(employee.email)}</span></td>
      <td>${escapeHtml(employee.phone || "—")}</td><td>${employee.is_active ? `<span class="badge entregado">Activo</span>` : `<span class="badge cancelado">Inactivo</span>`}</td>
      <td><button class="button ${employee.is_active ? "danger" : "secondary"} small-button" data-action="toggle-user" data-id="${employee.id}" data-active="${employee.is_active}">${employee.is_active ? "Desactivar" : "Activar"}</button></td></tr>`).join("")}
  </tbody></table></div>`;
}

function customerTable() {
  if (!state.customers.length) return `<div class="empty">No hay clientes registrados todavía.</div>`;
  return `<div class="table-wrap"><table><thead><tr><th>Cliente</th><th>Teléfono</th><th>Registro</th><th>Estado</th><th>Acción</th></tr></thead><tbody>
    ${state.customers.map((customer) => `<tr><td><strong>${escapeHtml(customer.full_name)}</strong><br><span class="muted">${escapeHtml(customer.email)}</span></td>
      <td>${escapeHtml(customer.phone || "—")}</td><td>${dateTime(customer.created_at)}</td>
      <td>${customer.is_active ? `<span class="badge entregado">Activo</span>` : `<span class="badge cancelado">Inactivo</span>`}</td>
      <td><button class="button ${customer.is_active ? "danger" : "secondary"} small-button" data-action="toggle-user" data-id="${customer.id}" data-active="${customer.is_active}">${customer.is_active ? "Desactivar" : "Activar"}</button></td></tr>`).join("")}
  </tbody></table></div>`;
}

function inventoryTable() {
  if (!state.inventory.length) return `<div class="empty">No hay productos en el inventario.</div>`;
  return `<div class="table-wrap"><table><thead><tr><th>Producto</th><th>Stock</th><th>Estado</th><th>Acción</th></tr></thead><tbody>
    ${state.inventory.map((item) => `<tr><td><strong>${escapeHtml(item.name)}</strong><br><span class="muted">ID ${item.id}</span></td>
      <td><span class="badge ${item.stock <= 5 ? "pendiente" : "entregado"}">${item.stock} unidades</span></td>
      <td>${item.is_active ? "Activo" : "Inactivo"}</td><td><button class="button secondary small-button" data-action="inventory-tab">Gestionar producto</button></td></tr>`).join("")}
  </tbody></table></div>`;
}

function adminNotifications() {
  return `<div class="panel-body">${notificationsListMarkup()}</div>`;
}

// Presenta los reportes de ventas y el desempeno de las entregas.
function reportMarkup() {
  if (!state.report) return `<div class="empty">Carga los reportes para consultar las estadísticas.</div>`;
  const sales = state.report;
  const deliveries = state.deliveryReport || {};
  const maxTotal = Math.max(1, ...(sales.by_day || []).map((item) => item.total));
  return `<div class="stats-grid">
    <article class="card stat-card"><span class="stat-label">Pedidos vendidos</span><div class="stat-value">${sales.orders}</div></article>
    <article class="card stat-card"><span class="stat-label">Ventas totales</span><div class="stat-value">${money(sales.total_sales)}</div></article>
    <article class="card stat-card"><span class="stat-label">Ticket promedio</span><div class="stat-value">${money(sales.average_ticket)}</div></article>
    <article class="card stat-card"><span class="stat-label">Entregas completadas</span><div class="stat-value">${deliveries.total_deliveries || 0}</div></article>
  </div>
  <div class="split-grid"><section class="card panel"><div class="panel-head"><h3>Ventas por día</h3></div><div class="panel-body">
    ${(sales.by_day || []).length ? sales.by_day.map((day) => `<div style="margin-bottom:13px"><div style="display:flex;justify-content:space-between;font-size:10px;margin-bottom:5px"><span>${escapeHtml(day.day)}</span><strong>${money(day.total)} · ${day.orders} pedidos</strong></div><div style="height:7px;border-radius:10px;background:var(--blue-soft)"><div style="height:100%;width:${Math.max(3, day.total / maxTotal * 100)}%;border-radius:10px;background:var(--blue)"></div></div></div>`).join("") : `<p class="muted small">Sin ventas para el período.</p>`}
  </div></section><section class="card panel"><div class="panel-head"><h3>Productos más vendidos</h3></div><div class="panel-body">
    ${(sales.top_products || []).length ? `<div class="table-wrap"><table><thead><tr><th>Producto</th><th>Unidades</th><th>Ventas</th></tr></thead><tbody>${sales.top_products.map((item) => `<tr><td>${escapeHtml(item.product_name)}</td><td>${item.units}</td><td>${money(item.revenue)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="muted small">Aún no hay productos vendidos.</p>`}
  </div></section></div>
  <section class="card panel"><div class="panel-head"><h3>Desempeño de repartidores</h3><span class="muted small">Tiempo promedio general: ${deliveries.avg_delivery_minutes == null ? "—" : `${deliveries.avg_delivery_minutes} min`}</span></div>
    <div class="panel-body">${(deliveries.by_courier || []).length ? `<div class="table-wrap"><table><thead><tr><th>Repartidor</th><th>Entregas</th><th>Promedio</th><th>Más rápida</th><th>Más lenta</th></tr></thead><tbody>${deliveries.by_courier.map((item) => `<tr><td>${escapeHtml(item.courier_name)}</td><td>${item.deliveries}</td><td>${item.avg_delivery_minutes ?? "—"} min</td><td>${item.fastest_minutes ?? "—"} min</td><td>${item.slowest_minutes ?? "—"} min</td></tr>`).join("")}</tbody></table></div>` : `<p class="muted small">Aún no hay entregas completadas.</p>`}</div>
  </section>`;
}

// Selecciona la seccion activa del panel y construye su contenido.
function adminPageContent() {
  if (state.adminTab === "orders") {
    return `<div class="dashboard-title"><div><span class="eyebrow">Operación</span><h1>Pedidos</h1><p>Confirma compras, cambia su estado y asigna repartidores.</p></div><button class="button secondary small-button" data-action="refresh-admin">Actualizar</button></div>${panel("Pedidos recientes", `<div class="panel-body">${adminOrdersTable()}</div>`)}`;
  }
  if (state.adminTab === "routes") {
    return `<div class="dashboard-title"><div><span class="eyebrow">Logística</span><h1>Rutas de entrega</h1><p>Define el día de entrega y los repartidores autorizados para cada ruta.</p></div><button class="button secondary small-button" data-action="refresh-admin">Actualizar</button></div>
      ${panel("Crear ruta", `<form class="inline-form route-create-form" id="route-form"><div class="form-field wide"><label>Nombre</label><input name="name" required minlength="2" maxlength="80" placeholder="Ej. Bolívar"></div>
        <div class="form-field"><label>Día de entrega</label><select name="delivery_day" required>${routeDayOptions()}</select></div>
        <fieldset class="route-couriers"><legend>Repartidores asignados</legend>${routeCourierCheckboxes()}</fieldset>
        <button class="button" type="submit">Crear ruta</button></form>`)}
      ${panel("Rutas registradas", `<div class="panel-body">${routeTable()}</div>`)}`;
  }
  if (state.adminTab === "employees") {
    return `<div class="dashboard-title"><div><span class="eyebrow">Equipo de tienda</span><h1>Empleados</h1><p>Crea una cuenta individual para cada persona. Tendrán acceso operativo, sin permisos de administración de cuentas o configuración.</p></div><button class="button secondary small-button" data-action="refresh-admin">Actualizar</button></div>
      ${panel("Crear cuenta de empleado", `<form class="inline-form" id="employee-form"><div class="form-field wide"><label>Nombre completo</label><input name="full_name" required minlength="2" maxlength="120"></div>
        <div class="form-field wide"><label>Correo</label><input type="email" name="email" required></div>
        <div class="form-field"><label>Teléfono</label><input name="phone" maxlength="20"></div>
        <div class="form-field"><label>Contraseña inicial</label><input type="password" name="password" required minlength="8"></div>
        <button class="button" type="submit">Crear cuenta</button></form>`)}
      ${panel("Cuentas registradas", `<div class="panel-body">${employeeTable()}</div>`)}`;
  }
  if (state.adminTab === "products") {
    const canManage = ["admin", "empleado"].includes(state.user.role);
    return `<div class="dashboard-title"><div><span class="eyebrow">Catálogo</span><h1>Productos</h1><p>${canManage ? "Agrega productos, edita su información y actualiza existencias." : "Agrega productos nuevos y asígnales una categoría."}</p></div></div>${panel("Agregar producto", productForm())}${panel("Catálogo actual", `<div class="panel-body">${productTable()}</div>`)}`;
  }
  if (state.adminTab === "categories") {
    return `<div class="dashboard-title"><div><span class="eyebrow">Organización del catálogo</span><h1>Categorías</h1><p>Organiza los productos para que sean fáciles de encontrar.</p></div></div>${panel("Nueva categoría", `<form class="inline-form" id="category-form"><div class="form-field wide"><label>Nombre</label><input name="name" required minlength="2" maxlength="80" placeholder="Ej. Frutas y verduras"></div><div class="form-field wide"><label>Descripción</label><input name="description" maxlength="255" placeholder="Descripción opcional"></div><button class="button" type="submit">Crear categoría</button></form>`)}${panel("Categorías existentes", `<div class="panel-body">${categoryTable()}</div>`)}`;
  }
  if (state.adminTab === "inventory") {
    return `<div class="dashboard-title"><div><span class="eyebrow">Control de existencias</span><h1>Inventario</h1><p>Revisa productos con pocas unidades disponibles.</p></div><button class="button secondary small-button" data-action="refresh-admin">Actualizar</button></div>${panel("Stock actual", `<div class="panel-body">${inventoryTable()}</div>`)}`;
  }
  if (state.adminTab === "couriers") {
    const canManage = state.user.role === "admin";
    return `<div class="dashboard-title"><div><span class="eyebrow">Equipo de entrega</span><h1>Repartidores</h1><p>${canManage ? "Administra el equipo y revisa quién está compartiendo ubicación." : "Consulta el equipo disponible para las rutas y los pedidos."}</p></div><button class="button secondary small-button" data-action="admin-tab" data-tab="locations">Ver ubicaciones</button></div>
      ${canManage ? panel("Registrar repartidor", `<form class="inline-form" id="courier-form"><div class="form-field wide"><label>Nombre completo</label><input name="full_name" required minlength="2" maxlength="120"></div><div class="form-field wide"><label>Correo</label><input type="email" name="email" required></div><div class="form-field"><label>Teléfono</label><input name="phone" maxlength="20"></div><div class="form-field"><label>Contraseña inicial</label><input type="password" name="password" required minlength="8"></div><button class="button" type="submit">Crear cuenta</button></form>`) : ""}
      ${panel("Equipo registrado", `<div class="panel-body">${courierTable()}</div>`)}`;
  }
  if (state.adminTab === "customers") {
    return `<div class="dashboard-title"><div><span class="eyebrow">Comunidad</span><h1>Clientes</h1><p>Consulta las cuentas y gestiona su acceso a la plataforma.</p></div><button class="button secondary small-button" data-action="refresh-admin">Actualizar</button></div>${panel("Clientes registrados", `<div class="panel-body">${customerTable()}</div>`)}`;
  }
  if (state.adminTab === "locations") {
    return `<div class="dashboard-title"><div><span class="eyebrow">Seguimiento logístico</span><h1>Ubicaciones en vivo</h1><p>Repartidores con jornada activa y una ubicación reciente.</p></div><button class="button secondary small-button" data-action="refresh-admin">Actualizar</button></div>
      ${panel("Mapa de repartidores", `<div class="panel-body"><div id="locations-map" class="tracking-map"><div class="map-placeholder">Cargando ubicaciones...</div></div><div class="map-links"><span class="muted small">Se actualiza automáticamente cada 20 segundos mientras esta pantalla está abierta.</span></div></div>`)}
      ${panel("Ubicaciones reportadas", `<div class="panel-body">${state.locations.length ? `<div class="table-wrap"><table><thead><tr><th>Repartidor</th><th>Coordenadas</th><th>Pedidos en camino</th><th>Última actualización</th></tr></thead><tbody>${state.locations.map((loc) => `<tr><td><strong>${escapeHtml(loc.courier_name)}</strong></td><td>${loc.latitude.toFixed(5)}, ${loc.longitude.toFixed(5)}</td><td>${loc.active_orders}</td><td>${dateTime(loc.updated_at)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">No hay repartidores activos compartiendo ubicación.</div>`}</div>`)}`;
  }
  if (state.adminTab === "reports") {
    return `<div class="dashboard-title"><div><span class="eyebrow">Resultados de la tienda</span><h1>Reportes</h1><p>Ventas, productos populares y desempeño de las entregas.</p></div></div>
      ${panel("Período del reporte", `<form id="report-form" class="inline-form"><div class="form-field"><label>Desde</label><input type="date" name="date_from"></div><div class="form-field"><label>Hasta</label><input type="date" name="date_to"></div><button class="button" type="submit">Consultar reportes</button></form>`)}
      ${state.report ? `<div>${reportMarkup()}</div>` : `<div class="card empty">Selecciona un período y consulta los reportes.</div>`}`;
  }
  if (state.adminTab === "notifications") {
    return `<div class="dashboard-title"><div><span class="eyebrow">Actividad de la tienda</span><h1>Avisos</h1><p>Notificaciones recibidas por tu cuenta.</p></div><button class="button secondary small-button" data-action="refresh-notifications">Actualizar</button></div>${panel("Notificaciones", adminNotifications())}`;
  }
  return `<div class="dashboard-title"><div><span class="eyebrow">Súper Tienda Lazo</span><h1>Resumen de la tienda</h1><p>Un vistazo a la actividad reciente y las tareas de hoy.</p></div><button class="button secondary small-button" data-action="refresh-admin">Actualizar</button></div>
    ${adminStats()}<div class="split-grid">${panel("Pedidos recientes", `<div class="panel-body">${adminOrdersTable()}</div>`, `<button class="text-button" data-action="admin-tab" data-tab="orders">Ver todos</button>`)}
    ${panel("Inventario bajo", `<div class="panel-body">${state.inventory.filter((item) => item.stock <= 5 && item.is_active).length
      ? `<div class="table-wrap"><table><thead><tr><th>Producto</th><th>Stock</th></tr></thead><tbody>${state.inventory.filter((item) => item.stock <= 5 && item.is_active).slice(0, 6).map((item) => `<tr><td>${escapeHtml(item.name)}</td><td><span class="badge pendiente">${item.stock}</span></td></tr>`).join("")}</tbody></table></div>`
      : `<div class="empty">No hay alertas de stock bajo.</div>`}</div>`, `<button class="text-button" data-action="inventory-tab">Ver inventario</button>`)}</div>`;
}

// Dibuja el tablero de administracion y programa el refresco del mapa en vivo.
function renderAdmin() {
  app.innerHTML = shell(`<main class="page-wrap"><div class="dashboard-layout">${adminNav()}<section class="dashboard-main">${adminPageContent()}</section></div></main>`, "admin");
  if (state.adminTab === "locations") {
    setTimeout(drawLocationsMap, 0);
    if (locationsRefreshTimer) clearInterval(locationsRefreshTimer);
    locationsRefreshTimer = setInterval(() => {
      if (["admin", "empleado"].includes(state.user?.role) && state.adminTab === "locations") {
          loadAdminTab("locations", false).then(renderAdmin).catch((error) => toast(errorText(error), "error"));
      }
    }, 20000);
  } else if (locationsRefreshTimer) {
    clearInterval(locationsRefreshTimer);
    locationsRefreshTimer = null;
  }
}

// Tarjeta de pedido y controles de trabajo para cada entrega del repartidor.
function courierOrderCard(order) {
  const canStart = order.status === "preparando" && order.delivery_route?.delivery_day === currentDeliveryDay();
  const canDeliver = order.status === "en_camino";
  const mapUrl = `https://www.openstreetmap.org/?mlat=${order.delivery_latitude}&mlon=${order.delivery_longitude}#map=16/${order.delivery_latitude}/${order.delivery_longitude}`;
  return `<article class="card order-card"><div class="order-top"><div><h3>Pedido #${order.id}</h3><span class="muted small">${dateTime(order.assigned_at || order.created_at)}</span></div>${statusBadge(order.status)}</div>
    <div class="order-items">${orderItemsText(order)}<br><strong>${escapeHtml(order.delivery_address)}</strong>
      <br><span class="muted">${order.delivery_route ? `Ruta: ${escapeHtml(order.delivery_route.name)} · Entrega: ${escapeHtml(deliveryDayName(order.delivery_route.delivery_day))}` : "Sin ruta asignada; consulta con administración."}</span>
      ${order.notes ? `<br>Nota: ${escapeHtml(order.notes)}` : ""}</div>
    <div class="order-footer"><div><strong>${money(order.total)}</strong><div class="muted small">Cliente: ${escapeHtml(order.customer?.full_name || "—")}</div></div><div class="table-actions">
      <a class="button secondary small-button" href="${mapUrl}" target="_blank" rel="noopener">Abrir mapa ↗</a>
      ${canStart ? `<button class="button small-button" data-action="start-delivery" data-id="${order.id}">Salir a entregar</button>` : ""}
      ${canDeliver ? `<button class="button small-button" data-action="deliver-order" data-id="${order.id}">Confirmar entrega</button>` : ""}
    </div></div></article>`;
}

// Panel del repartidor: jornada, ubicacion, pedidos activos e historial.
function renderCourier() {
  const orders = state.courierOrders || [];
  const content = state.courierTab === "notifications"
    ? `<main class="page-wrap"><div class="dashboard-title"><div><span class="eyebrow">Novedades</span><h1>Notificaciones</h1><p>Actualizaciones de tus pedidos y entregas.</p></div><button class="button secondary small-button" data-action="refresh-notifications">Actualizar</button></div>${notificationsListMarkup()}</main>`
    : `<main class="page-wrap">
    <div class="dashboard-title"><div><span class="eyebrow">Panel de repartidor</span><h1>Hola, ${escapeHtml(state.user.full_name.split(" ")[0])}</h1><p>Gestiona tu jornada y mantén a la tienda al tanto de tu ubicación.</p></div>
      <span class="badge entregado">Jornada activa</span></div>
    <div class="stats-grid">
      <article class="card stat-card"><span class="stat-label">Tu jornada</span><div class="stat-value" style="font-size:19px">En curso</div><span class="stat-foot">Compartiendo ubicación cuando está disponible</span></article>
      <article class="card stat-card"><span class="stat-label">Pedidos activos</span><div class="stat-value">${orders.filter((item) => item.status !== "entregado" && item.status !== "cancelado").length}</div><span class="stat-foot">Asignados a tu cuenta</span></article>
      <article class="card stat-card"><span class="stat-label">Ubicación</span><div class="stat-value" style="font-size:19px" id="geo-status">Solicitando...</div><span class="stat-foot">El navegador solicitará permiso de ubicación</span></article>
      <article class="card stat-card"><span class="stat-label">Historial</span><button class="button secondary small-button" data-action="courier-history">${state.courierHistory ? "Ver pedidos activos" : "Ver entregas anteriores"}</button></article>
    </div>
    <div class="section-heading"><div><span class="eyebrow">Ruta de trabajo</span><h2>${state.courierHistory ? "Pedidos anteriores" : "Pedidos asignados"}</h2></div>
      <div class="table-actions"><button class="button secondary small-button" data-action="refresh-courier">Actualizar</button></div></div>
    ${orders.length ? orders.map(courierOrderCard).join("") : `<div class="card empty"><div class="empty-icon">🛵</div>${state.courierHistory ? "Aún no tienes pedidos anteriores." : "No tienes pedidos asignados por ahora."}</div>`}
  </main>`;
  app.innerHTML = shell(content, state.courierTab);
  if (state.courierShiftActive) startGeoTracking();
}

// Enruta la pantalla segun el perfil autenticado o muestra el acceso.
function render() {
  if (state.resetToken) {
    renderAuth();
    return;
  }
  if (!state.token || !state.user) {
    renderAuth();
    return;
  }
  if (state.user.role === "cliente") renderClient();
  else if (state.user.role === "repartidor") renderCourier();
  else if (state.user.role === "admin") renderAdmin();
  else if (state.user.role === "empleado") renderAdmin();
  else {
    clearAuth();
    renderAuth();
  }
}

// Guarda la sesion recibida al iniciar sesion y carga los datos de ese perfil.
function setSession(result) {
  state.token = result.access_token;
  state.user = result.user;
  localStorage.setItem("lazo_token", state.token);
  localStorage.setItem("lazo_user", JSON.stringify(state.user));
  state.clientTab = "store";
  state.adminTab = state.user.role === "empleado" ? "orders" : "home";
  state.showCheckout = false;
  state.deliveryOptions = null;
  state.selectedDeliveryDate = "";
  state.courierShiftActive = false;
  closeTrackingSocket();
  loadRoleData().then(render).catch((error) => {
    toast(errorText(error), "error");
    render();
  });
  render();
}

// Cierra la sesion y limpia temporizadores, mapas y datos privados del navegador.
function clearAuth() {
  stopGeoTracking();
  closeTrackingSocket();
  if (locationsRefreshTimer) clearInterval(locationsRefreshTimer);
  locationsRefreshTimer = null;
  localStorage.removeItem("lazo_token");
  localStorage.removeItem("lazo_user");
  state.token = "";
  state.user = null;
  state.cart = { items: [], total: 0 };
  state.orders = [];
  state.notifications = [];
  state.unreadNotifications = 0;
  state.showCheckout = false;
  state.deliveryOptions = null;
  state.selectedDeliveryDate = "";
  state.courierTab = "orders";
  state.courierShiftActive = false;
  state.trackingOrderId = null;
  state.tracking = null;
}

// Carga los datos que alimentan el catalogo, cliente y secciones administrativas.
async function loadCatalog() {
  const [categoriesResult, productsResult] = await Promise.all([
    api("/categories", { auth: false }),
    api("/products?limit=100", { auth: false }),
  ]);
  state.categories = categoriesResult;
  state.products = productsResult;
}

async function loadClientData() {
  const [cart, orders, notifications, unread] = await Promise.all([
    api("/cart"),
    api("/orders?limit=100"),
    api("/notifications?limit=100"),
    api("/notifications/unread-count"),
  ]);
  state.cart = cart;
  state.orders = orders;
  state.notifications = notifications;
  state.unreadNotifications = unread.count;
}

async function loadNotificationData() {
  const [notifications, unread] = await Promise.all([
    api("/notifications?limit=100"),
    api("/notifications/unread-count"),
  ]);
  state.notifications = notifications;
  state.unreadNotifications = unread.count;
}

async function loadNotificationCount() {
  const unread = await api("/notifications/unread-count");
  state.unreadNotifications = unread.count;
}

async function loadAdminTab(tab, shouldRender = true) {
  state.adminLoading = true;
  if (shouldRender) render();
  try {
    if (tab === "home" || tab === "orders") {
      state.adminOrders = await api("/admin/orders?limit=50");
      if (tab === "home") {
        const [inventory, couriers, routes] = await Promise.all([
          api("/admin/inventory?limit=200"), api("/admin/couriers"), api("/admin/routes"),
        ]);
        state.inventory = inventory;
        state.couriers = couriers;
        state.routes = routes;
      } else {
        [state.couriers, state.routes] = await Promise.all([api("/admin/couriers"), api("/admin/routes")]);
      }
    } else if (tab === "products" || tab === "categories") {
      const [products, categories] = await Promise.all([api("/products?limit=100"), api("/categories")]);
      state.products = products;
      state.categories = categories;
    } else if (tab === "inventory") {
      state.inventory = await api("/admin/inventory?limit=200");
    } else if (tab === "couriers") {
      [state.couriers, state.locations] = await Promise.all([api("/admin/couriers"), api("/admin/couriers/locations")]);
    } else if (tab === "routes") {
      [state.routes, state.couriers] = await Promise.all([api("/admin/routes"), api("/admin/couriers")]);
    } else if (tab === "employees") {
      state.employees = await api("/admin/employees");
    } else if (tab === "customers") {
      state.customers = await api("/admin/customers?limit=100");
    } else if (tab === "locations") {
      state.locations = await api("/admin/couriers/locations");
    } else if (tab === "notifications") {
      state.notifications = await api("/notifications?limit=100");
    }
    state.unreadNotifications = (await api("/notifications/unread-count")).count;
    state.adminLoading = false;
    if (shouldRender) renderAdmin();
  } catch (error) {
    state.adminLoading = false;
    if (shouldRender) renderAdmin();
    throw error;
  }
}

// Carga al iniciar sesion solo los datos correspondientes al rol actual.
async function loadRoleData() {
  if (state.user.role === "cliente") await loadClientData();
  if (state.user.role === "admin") await loadAdminTab("home", false);
  if (state.user.role === "empleado") {
    state.adminTab = "orders";
    await loadAdminTab("orders", false);
  }
  if (state.user.role === "repartidor") {
    await ensureCourierShiftActive();
    const [orders] = await Promise.all([
      api(`/courier/orders?history=${state.courierHistory}`),
      loadNotificationData(),
    ]);
    state.courierOrders = orders;
  }
}

async function refreshNotificationsForCurrentUser() {
  await loadNotificationData();
  if (state.user.role === "cliente") {
    renderClient();
  } else if (state.user.role === "repartidor") {
    renderCourier();
  } else {
    await loadAdminTab(state.adminTab, false);
    renderAdmin();
  }
}

async function ensureCourierShiftActive() {
  try {
    await api("/courier/shift/start", { method: "POST" });
  } catch (error) {
    if (!(error.status === 409 && String(errorText(error)).includes("Ya tienes una jornada iniciada"))) throw error;
  }
  state.courierShiftActive = true;
}

// Seguimiento en vivo: administra el WebSocket y los mapas Leaflet.
function closeTrackingSocket() {
  if (trackingSocket) {
    trackingSocket.onclose = null;
    trackingSocket.close();
    trackingSocket = null;
  }
  if (trackingMap) {
    trackingMap.remove();
    trackingMap = null;
    trackingCourierMarker = null;
    trackingDestination = null;
  }
}

async function loadTracking(orderId) {
  state.trackingOrderId = Number(orderId);
  state.tracking = await api(`/orders/${orderId}/tracking`);
  renderClient();
  connectTrackingSocket(orderId);
}

function connectTrackingSocket(orderId) {
  closeTrackingSocket();
  const apiUrl = new URL(API, window.location.href);
  const protocol = apiUrl.protocol === "https:" ? "wss:" : "ws:";
  trackingSocket = new WebSocket(`${protocol}//${apiUrl.host}/ws/orders/${orderId}/tracking?token=${encodeURIComponent(state.token)}`);
  trackingSocket.onmessage = (event) => {
    try {
      state.tracking = JSON.parse(event.data);
      updateTrackingReadout();
      updateTrackingMap();
    } catch {
      toast("No se pudo leer la actualización del seguimiento.", "error");
    }
  };
  trackingSocket.onerror = () => {
    const readout = document.querySelector("#tracking-readout");
    if (readout && !state.tracking?.courier_latitude) readout.insertAdjacentHTML("beforeend", `<br><span class="muted">Seguimiento en vivo no disponible; puedes actualizar manualmente.</span>`);
  };
  const keepAlive = setInterval(() => {
    if (trackingSocket?.readyState === WebSocket.OPEN) trackingSocket.send("ping");
    else clearInterval(keepAlive);
  }, 25000);
  trackingSocket.onclose = () => clearInterval(keepAlive);
}

function updateTrackingReadout() {
  const node = document.querySelector("#tracking-readout");
  if (!node || !state.tracking) return;
  const t = state.tracking;
  node.innerHTML = `<strong>${escapeHtml(statusNames[t.status] || t.status)}</strong>
    ${t.courier_name ? ` · Repartidor: ${escapeHtml(t.courier_name)}` : ""}
    ${t.eta_minutes ? `<br>Tiempo aproximado: ${t.eta_minutes} min · Distancia: ${t.distance_km} km` : ""}
    ${t.location_updated_at ? `<br><span class="muted">Ubicación actualizada ${dateTime(t.location_updated_at)}</span>` : ""}`;
}

function initializeTrackingMap() {
  const element = document.querySelector("#tracking-map");
  if (!element || !window.L || !state.trackingOrderId) return;
  const order = state.orders.find((item) => item.id === state.trackingOrderId);
  if (!order) return;
  if (trackingMap) trackingMap.remove();
  const courier = state.tracking?.courier_latitude != null
    ? [state.tracking.courier_latitude, state.tracking.courier_longitude] : null;
  const destination = [order.delivery_latitude, order.delivery_longitude];
  trackingMap = L.map(element, { scrollWheelZoom: false });
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors",
    maxZoom: 19,
  }).addTo(trackingMap);
  trackingDestination = L.marker(destination, { icon: L.divIcon({ className: "", html: '<span class="target-dot"></span>', iconSize: [18, 18], iconAnchor: [9, 9] }) })
    .addTo(trackingMap).bindPopup("Dirección de entrega");
  if (courier) {
    trackingCourierMarker = L.marker(courier, { icon: L.divIcon({ className: "", html: '<span class="map-dot"></span>', iconSize: [18, 18], iconAnchor: [9, 9] }) })
      .addTo(trackingMap).bindPopup(escapeHtml(state.tracking.courier_name || "Repartidor"));
    trackingMap.fitBounds(L.latLngBounds([courier, destination]), { padding: [35, 35], maxZoom: 15 });
  } else {
    trackingMap.setView(destination, 14);
  }
  setTimeout(() => trackingMap?.invalidateSize(), 50);
}

function updateTrackingMap() {
  if (!state.tracking || state.tracking.courier_latitude == null) return;
  if (!trackingMap) {
    initializeTrackingMap();
    return;
  }
  const latLng = [state.tracking.courier_latitude, state.tracking.courier_longitude];
  if (trackingCourierMarker) trackingCourierMarker.setLatLng(latLng);
  else trackingCourierMarker = L.marker(latLng, { icon: L.divIcon({ className: "", html: '<span class="map-dot"></span>', iconSize: [18, 18], iconAnchor: [9, 9] }) }).addTo(trackingMap);
}

function drawLocationsMap() {
  const element = document.querySelector("#locations-map");
  if (!element || !window.L) return;
  if (locationsMap) locationsMap.remove();
  locationsMap = L.map(element, { scrollWheelZoom: false });
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors",
    maxZoom: 19,
  }).addTo(locationsMap);
  if (!state.locations.length) {
    element.innerHTML = `<div class="map-placeholder">No hay repartidores compartiendo ubicación en este momento.</div>`;
    locationsMap.remove();
    locationsMap = null;
    return;
  }
  const points = [];
  state.locations.forEach((location) => {
    const point = [location.latitude, location.longitude];
    points.push(point);
    L.marker(point, { icon: L.divIcon({ className: "", html: '<span class="map-dot"></span>', iconSize: [18, 18], iconAnchor: [9, 9] }) })
      .addTo(locationsMap)
      .bindPopup(`<strong>${escapeHtml(location.courier_name)}</strong><br>${location.active_orders} pedidos en camino`);
  });
  if (points.length === 1) locationsMap.setView(points[0], 14);
  else locationsMap.fitBounds(L.latLngBounds(points), { padding: [35, 35] });
  setTimeout(() => locationsMap?.invalidateSize(), 50);
}

// Geolocalizacion del repartidor: envia coordenadas periodicamente durante su jornada.
function stopGeoTracking() {
  if (geoWatchId !== null && navigator.geolocation) navigator.geolocation.clearWatch(geoWatchId);
  geoWatchId = null;
  lastLocationSentAt = 0;
}

function startGeoTracking() {
  if (!state.courierShiftActive || !navigator.geolocation || geoWatchId !== null) return;
  const status = document.querySelector("#geo-status");
  if (status) status.textContent = "Solicitando...";
  geoWatchId = navigator.geolocation.watchPosition(async (position) => {
    const currentStatus = document.querySelector("#geo-status");
    if (currentStatus) currentStatus.textContent = "Activa";
    if (Date.now() - lastLocationSentAt < 10000) return;
    lastLocationSentAt = Date.now();
    try {
      await api("/courier/location", {
        method: "POST",
        body: { latitude: position.coords.latitude, longitude: position.coords.longitude },
      });
    } catch (error) {
      if (currentStatus) currentStatus.textContent = "Error";
      toast(errorText(error), "error");
      if (error.status === 409) stopGeoTracking();
    }
  }, (error) => {
    const currentStatus = document.querySelector("#geo-status");
    if (currentStatus) currentStatus.textContent = "Sin permiso";
    toast(`No se pudo obtener la ubicación: ${error.message}`, "error");
    stopGeoTracking();
  }, { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 });
}

function refreshCurrentRole() {
  if (!state.user) return;
  if (state.user.role === "cliente") loadClientData().then(render).catch((error) => toast(errorText(error), "error"));
  if (state.user.role === "admin") loadAdminTab(state.adminTab).catch((error) => toast(errorText(error), "error"));
  if (state.user.role === "empleado") loadAdminTab(state.adminTab).catch((error) => toast(errorText(error), "error"));
  if (state.user.role === "repartidor") {
    api(`/courier/orders?history=${state.courierHistory}`).then((orders) => {
      state.courierOrders = orders;
      renderCourier();
    }).catch((error) => toast(errorText(error), "error"));
  }
}

// Procesa formularios de acceso, compra, administracion y recuperacion de contrasena.
async function submitForm(form) {
  const data = Object.fromEntries(new FormData(form).entries());
  if (form.id === "login-form") {
    const result = await api("/auth/login", { method: "POST", form: { username: data.email, password: data.password }, auth: false });
    setSession(result);
  } else if (form.id === "forgot-password-form") {
    const result = await api("/auth/password-reset/request", {
      method: "POST",
      body: { email: data.email },
      auth: false,
    });
    state.authMode = "login";
    renderAuth();
    toast(result.message);
  } else if (form.id === "reset-password-form") {
    if (data.new_password !== data.confirm_password) {
      throw new Error("Las contraseñas no coinciden.");
    }
    await api("/auth/password-reset/confirm", {
      method: "POST",
      body: { token: state.resetToken, new_password: data.new_password },
      auth: false,
    });
    state.resetToken = "";
    clearAuth();
    state.authMode = "login";
    window.history.replaceState(null, "", window.location.pathname);
    renderAuth();
    toast("Contraseña actualizada. Ya puedes iniciar sesión.");
  } else if (form.id === "register-form") {
    const payload = {
      email: data.email,
      full_name: data.full_name,
      phone: data.phone || null,
      password: data.password,
    };
    await api("/auth/register", { method: "POST", body: payload, auth: false });
    const result = await api("/auth/login", { method: "POST", form: { username: data.email, password: data.password }, auth: false });
    setSession(result);
    toast("Cuenta creada. ¡Bienvenido a Súper Tienda Lazo!");
  } else if (form.id === "checkout-form") {
    const payload = {
      delivery_address: data.delivery_address,
      delivery_latitude: Number(data.delivery_latitude),
      delivery_longitude: Number(data.delivery_longitude),
      notes: data.notes || null,
      requested_delivery_date: data.requested_delivery_date,
      expected_delivery_fee: Number(data.expected_delivery_fee),
    };
    let order;
    try {
      order = await api("/orders", { method: "POST", body: payload });
    } catch (error) {
      const deliveryChanged = error.status === 409
        && ["El repartidor ya salió", "El costo de envío cambió"].some((message) => String(errorText(error)).includes(message));
      if (deliveryChanged) {
        const previousDate = state.selectedDeliveryDate;
        state.deliveryOptions = await api("/orders/delivery-options");
        state.selectedDeliveryDate = previousDate === state.deliveryOptions.today && !state.deliveryOptions.today_available
          ? state.deliveryOptions.tomorrow
          : [state.deliveryOptions.today, state.deliveryOptions.tomorrow].includes(previousDate)
            ? previousDate
            : state.deliveryOptions.today_available ? state.deliveryOptions.today : state.deliveryOptions.tomorrow;
        renderClient();
      }
      throw error;
    }
    state.showCheckout = false;
    state.deliveryOptions = null;
    state.selectedDeliveryDate = "";
    state.clientTab = "orders";
    state.trackingOrderId = null;
    closeTrackingSocket();
    await loadClientData();
    render();
    toast(`Pedido #${order.id} recibido. Te avisaremos cuando sea confirmado.`);
  } else if (form.id === "category-form") {
    await api("/categories", { method: "POST", body: { name: data.name, description: data.description || null } });
    await loadAdminTab("categories", false);
    renderAdmin();
    toast("Categoría creada.");
  } else if (form.id === "product-form") {
    const payload = {
      name: data.name,
      price: Number(data.price),
      stock: Number(data.stock),
      category_id: Number(data.category_id),
      image_url: data.image_url || null,
    };
    await api("/products", { method: "POST", body: payload });
    await loadAdminTab("products", false);
    renderAdmin();
    toast("Producto agregado al catálogo.");
  } else if (form.id === "courier-form") {
    await api("/admin/couriers", {
      method: "POST",
      body: { full_name: data.full_name, email: data.email, phone: data.phone || null, password: data.password },
    });
    await loadAdminTab("couriers", false);
    renderAdmin();
    toast("Cuenta de repartidor creada.");
  } else if (form.id === "employee-form") {
    await api("/admin/employees", {
      method: "POST",
      body: { full_name: data.full_name, email: data.email, phone: data.phone || null, password: data.password },
    });
    await loadAdminTab("employees", false);
    renderAdmin();
    toast("Cuenta de empleado creada.");
  } else if (form.id === "route-form" || form.dataset.routeForm) {
    const payload = {
      name: data.name,
      delivery_day: data.delivery_day,
      courier_ids: [...form.querySelectorAll('input[name="courier_ids"]:checked')].map((input) => Number(input.value)),
    };
    if (form.dataset.routeForm) {
      await api(`/admin/routes/${form.dataset.routeForm}`, { method: "PUT", body: payload });
      await loadAdminTab("routes", false);
      renderAdmin();
      toast("Ruta actualizada.");
    } else {
      await api("/admin/routes", { method: "POST", body: payload });
      await loadAdminTab("routes", false);
      renderAdmin();
      toast("Ruta creada.");
    }
  } else if (form.id === "report-form") {
    const query = new URLSearchParams();
    if (data.date_from) query.set("date_from", data.date_from);
    if (data.date_to) query.set("date_to", data.date_to);
    const suffix = query.toString() ? `?${query}` : "";
    [state.report, state.deliveryReport] = await Promise.all([
      api(`/admin/reports/sales${suffix}`),
      api(`/admin/reports/deliveries${suffix}`),
    ]);
    renderAdmin();
  } else if (form.dataset.stockForm) {
    const productId = Number(form.dataset.stockForm);
    await api(`/products/${productId}/stock`, { method: "PUT", body: { stock: Number(data.stock) } });
    await loadAdminTab("products", false);
    renderAdmin();
    toast("Existencias actualizadas.");
  } else if (form.id === "edit-product-form") {
    const payload = {
      name: data.name,
      description: data.description || null,
      price: Number(data.price),
      stock: Number(data.stock),
      category_id: Number(data.category_id),
      image_url: data.image_url || null,
    };
    await api(`/products/${state.editProduct.id}`, { method: "PATCH", body: payload });
    state.editProduct = null;
    await loadAdminTab("products", false);
    renderAdmin();
    toast("Producto actualizado.");
  }
}

// Modal para editar los datos de un producto existente.
function editProductModal() {
  const product = state.editProduct;
  if (!product) return "";
  return `<div class="modal-backdrop" data-action="close-edit-backdrop"><section class="modal" role="dialog" aria-modal="true">
    <div class="modal-head"><div><span class="eyebrow">Catálogo</span><h2>Editar producto</h2></div><button class="icon-button" data-action="close-edit-product">×</button></div>
    <form id="edit-product-form"><div class="form-field"><label>Nombre</label><input name="name" required minlength="2" maxlength="150" value="${escapeHtml(product.name)}"></div>
      <div class="form-field"><label>Descripción</label><textarea name="description" maxlength="2000">${escapeHtml(product.description || "")}</textarea></div>
      <div class="input-row"><div class="form-field"><label>Precio</label><input name="price" type="number" min="0.01" step="0.01" required value="${product.price}"></div>
        <div class="form-field"><label>Stock</label><input name="stock" type="number" min="0" max="1000000" step="1" required value="${product.stock}"></div>
        <div class="form-field"><label>Categoría</label><select name="category_id" required>${state.categories.map((category) => `<option value="${category.id}" ${category.id === product.category_id ? "selected" : ""}>${escapeHtml(category.name)}</option>`).join("")}</select></div></div>
      <div class="form-field"><label>URL de imagen <span class="muted">(opcional)</span></label><input name="image_url" type="url" maxlength="500" value="${escapeHtml(product.image_url || "")}"></div>
      <div class="modal-actions"><button class="button secondary" type="button" data-action="close-edit-product">Cancelar</button><button class="button" type="submit">Guardar cambios</button></div>
    </form></section></div>`;
}

async function refreshAdminLocations() {
  state.locations = await api("/admin/couriers/locations");
  renderAdmin();
}

// Delegacion de eventos: procesa envios aunque el formulario se vuelva a dibujar.
document.addEventListener("submit", async (event) => {
  const form = event.target.closest("form");
  if (!form) return;
  if (form.id === "report-form" && state.adminTab !== "reports") return;
  if (form.id === "checkout-form" || form.id === "login-form" || form.id === "register-form" ||
      form.id === "forgot-password-form" || form.id === "reset-password-form" ||
      form.id === "category-form" || form.id === "product-form" || form.id === "courier-form" ||
      form.id === "report-form" || form.id === "edit-product-form" || form.dataset.stockForm ||
      form.id === "route-form" || form.dataset.routeForm || form.id === "employee-form") {
    event.preventDefault();
    try {
      await submitForm(form);
    } catch (error) {
      toast(errorText(error), "error");
    }
  }
});

// Actualiza la lista del catalogo mientras el usuario escribe en la busqueda.
document.addEventListener("input", (event) => {
  if (event.target.id === "product-search") {
    state.search = event.target.value;
    renderProductGrid();
  }
});

document.addEventListener("change", (event) => {
  const select = event.target;
  if (select.id === "requested-delivery-date") {
    updateCheckoutTotals();
    return;
  }
  if (!select.id.startsWith("route-")) return;
  const orderId = select.id.slice("route-".length);
  const courierSelect = document.querySelector(`#courier-${orderId}`);
  if (courierSelect) courierSelect.innerHTML = routeCourierOptions(select.value);
});

// Acciones de botones y enlaces: llama a la API, actualiza el estado y vuelve a dibujar.
document.addEventListener("click", async (event) => {
  const element = event.target.closest("[data-action]");
  if (!element) return;
  const action = element.dataset.action;
  if (action === "close-checkout-backdrop" && event.target !== element) return;
  if (action === "close-edit-backdrop" && event.target !== element) return;
  const id = Number(element.dataset.id);
  try {
    if (action === "auth-mode") {
      state.authMode = element.dataset.mode;
      renderAuth();
    } else if (action === "forgot-password") {
      state.authMode = "forgot";
      renderAuth();
    } else if (action === "cancel-password-reset") {
      state.resetToken = "";
      state.authMode = "login";
      window.history.replaceState(null, "", window.location.pathname);
      renderAuth();
    } else if (action === "logout") {
      clearAuth();
      renderAuth();
    } else if (action === "home") {
      event.preventDefault();
      if (state.user?.role === "cliente") {
        state.clientTab = "store";
        state.search = "";
        state.categoryId = null;
        render();
      }
    } else if (action === "client-tab") {
      const tab = element.dataset.tab;
      state.showCheckout = false;
      state.deliveryOptions = null;
      state.selectedDeliveryDate = "";
      if (tab !== "orders") {
        state.trackingOrderId = null;
        state.tracking = null;
        closeTrackingSocket();
      }
      state.clientTab = tab;
      if (tab === "orders" || tab === "notifications") await loadClientData();
      render();
    } else if (action === "category-filter") {
      state.categoryId = element.dataset.id ? Number(element.dataset.id) : null;
      renderClient();
    } else if (action === "scroll-catalog") {
      document.querySelector("#catalog")?.scrollIntoView({ behavior: "smooth" });
    } else if (action === "add-cart") {
      await api("/cart/items", { method: "POST", body: { product_id: id, quantity: 1 } });
      state.cart = await api("/cart");
      renderClient();
      toast("Producto agregado al carrito.");
    } else if (action === "cart-qty") {
      const qty = Number(element.dataset.qty);
      if (qty < 1) await api(`/cart/items/${id}`, { method: "DELETE" });
      else await api(`/cart/items/${id}`, { method: "PUT", body: { quantity: qty } });
      state.cart = await api("/cart");
      renderClient();
    } else if (action === "remove-cart") {
      await api(`/cart/items/${id}`, { method: "DELETE" });
      state.cart = await api("/cart");
      renderClient();
    } else if (action === "checkout") {
      if (!state.token) {
        state.authMode = "login";
        renderAuth();
        toast("Inicia sesión para finalizar tu compra.");
      } else {
        state.deliveryOptions = await api("/orders/delivery-options");
        state.selectedDeliveryDate = state.deliveryOptions.today_available
          ? state.deliveryOptions.today : state.deliveryOptions.tomorrow;
        state.showCheckout = true;
        renderClient();
      }
    } else if (action === "close-checkout") {
      state.showCheckout = false;
      state.deliveryOptions = null;
      state.selectedDeliveryDate = "";
      renderClient();
    } else if (action === "locate-customer") {
      if (!navigator.geolocation) throw new Error("Este navegador no permite obtener la ubicación.");
      element.disabled = true;
      navigator.geolocation.getCurrentPosition((position) => {
        const lat = document.querySelector("#delivery-latitude");
        const lon = document.querySelector("#delivery-longitude");
        if (lat) lat.value = position.coords.latitude.toFixed(6);
        if (lon) lon.value = position.coords.longitude.toFixed(6);
        element.disabled = false;
        toast("Ubicación agregada al pedido.");
      }, (error) => {
        element.disabled = false;
        toast(`No se pudo obtener la ubicación: ${error.message}`, "error");
      }, { enableHighAccuracy: true, timeout: 15000 });
    } else if (action === "refresh-client") {
      await loadClientData();
      render();
      toast("Información actualizada.");
    } else if (action === "cancel-order") {
      if (!window.confirm(`¿Cancelar el pedido #${id}?`)) return;
      await api(`/orders/${id}/cancel`, { method: "POST" });
      await loadClientData();
      render();
      toast("Pedido cancelado.");
    } else if (action === "track-order") {
      await loadTracking(id);
    } else if (action === "read-notification") {
      await api(`/notifications/${id}/read`, { method: "POST" });
      await refreshNotificationsForCurrentUser();
    } else if (action === "read-all-notifications") {
      if (state.unreadNotifications === 0) return;
      const result = await api("/notifications/read-all", { method: "POST" });
      await refreshNotificationsForCurrentUser();
      toast(`${result.updated} notificación(es) marcada(s) como leída(s).`);
    } else if (action === "refresh-notifications") {
      await refreshNotificationsForCurrentUser();
      toast("Notificaciones actualizadas.");
    } else if (action === "courier-notifications") {
      state.courierTab = "notifications";
      await loadNotificationData();
      renderCourier();
    } else if (action === "admin-tab") {
      state.adminTab = element.dataset.tab;
      await loadAdminTab(state.adminTab, false);
      renderAdmin();
    } else if (action === "inventory-tab") {
      state.adminTab = "products";
      await loadAdminTab("products", false);
      renderAdmin();
    } else if (action === "refresh-admin") {
      if (state.adminTab === "locations") await refreshAdminLocations();
      else await loadAdminTab(state.adminTab, false).then(renderAdmin);
      toast("Información actualizada.");
    } else if (action === "admin-status") {
      const select = document.querySelector(`#status-${id}`);
      if (!select?.value) return;
      const status = select.value;
      const actionLabel = {
        confirmado: "confirmar",
        preparando: "marcar como preparando",
        cancelado: "cancelar",
      }[status];
      const warning = status === "cancelado" ? " Esta acción no se puede deshacer." : "";
      if (!window.confirm(`¿Estás seguro de que deseas ${actionLabel} el pedido #${id}?${warning}`)) return;
      await api(`/admin/orders/${id}/status`, { method: "POST", body: { status } });
      await loadAdminTab(state.adminTab, false);
      renderAdmin();
      toast("Estado del pedido actualizado.");
    } else if (action === "assign-order") {
      const select = document.querySelector(`#courier-${id}`);
      if (!select?.value) throw new Error("Selecciona un repartidor.");
      const routeId = document.querySelector(`#route-${id}`)?.value;
      if (!routeId) throw new Error("Selecciona una ruta de entrega.");
      await api(`/admin/orders/${id}/assign`, {
        method: "POST",
        body: { courier_id: Number(select.value), route_id: Number(routeId) },
      });
      await loadAdminTab(state.adminTab, false);
      renderAdmin();
      toast("Pedido asignado al repartidor.");
    } else if (action === "delete-route") {
      if (!window.confirm("¿Eliminar esta ruta de entrega?")) return;
      await api(`/admin/routes/${id}`, { method: "DELETE" });
      await loadAdminTab("routes", false);
      renderAdmin();
      toast("Ruta eliminada.");
    } else if (action === "edit-product") {
      state.editProduct = state.products.find((product) => product.id === id) || null;
      renderAdmin();
      app.insertAdjacentHTML("beforeend", editProductModal());
    } else if (action === "close-edit-product" || action === "close-edit-backdrop") {
      state.editProduct = null;
      renderAdmin();
    } else if (action === "deactivate-product") {
      if (!window.confirm("¿Eliminar este producto del catálogo? Ya no estará disponible para nuevas compras; se conservará en el historial de pedidos.")) return;
      await api(`/products/${id}`, { method: "DELETE" });
      await loadAdminTab("products", false);
      renderAdmin();
      toast("Producto eliminado del catálogo.");
    } else if (action === "save-category") {
      const name = document.querySelector(`#category-name-${id}`)?.value.trim();
      const description = document.querySelector(`#category-description-${id}`)?.value.trim();
      await api(`/categories/${id}`, { method: "PUT", body: { name, description: description || null } });
      await loadAdminTab("categories", false);
      renderAdmin();
      toast("Categoría actualizada.");
    } else if (action === "delete-category") {
      if (!window.confirm("¿Eliminar esta categoría?")) return;
      await api(`/categories/${id}`, { method: "DELETE" });
      await loadAdminTab("categories", false);
      renderAdmin();
      toast("Categoría eliminada.");
    } else if (action === "toggle-user") {
      const nextActive = element.dataset.active !== "true";
      await api(`/admin/users/${id}/active`, { method: "PATCH", body: { is_active: nextActive } });
      await loadAdminTab(state.adminTab, false);
      renderAdmin();
      toast(nextActive ? "Cuenta activada." : "Cuenta desactivada.");
    } else if (action === "courier-history") {
      state.courierHistory = !state.courierHistory;
      state.courierOrders = await api(`/courier/orders?history=${state.courierHistory}`);
      renderCourier();
    } else if (action === "refresh-courier" || action === "courier-home") {
      if (action === "courier-home") {
        state.courierHistory = false;
        state.courierTab = "orders";
      }
      state.courierOrders = await api(`/courier/orders?history=${state.courierHistory}`);
      await loadNotificationCount();
      renderCourier();
    } else if (action === "start-delivery") {
      await api(`/courier/orders/${id}/start`, { method: "POST" });
      state.courierOrders = await api(`/courier/orders?history=${state.courierHistory}`);
      renderCourier();
      toast(`Pedido #${id} marcado en camino.`);
    } else if (action === "deliver-order") {
      if (!window.confirm(`¿Confirmar que entregaste el pedido #${id}?`)) return;
      await api(`/courier/orders/${id}/deliver`, { method: "POST" });
      state.courierOrders = await api(`/courier/orders?history=${state.courierHistory}`);
      renderCourier();
      toast(`Entrega del pedido #${id} confirmada.`);
    }
  } catch (error) {
    toast(errorText(error), "error");
  }
});

// Arranque: si hay enlace de recuperacion muestra ese formulario; en otro caso,
// carga el catalogo y restaura la sesion almacenada.
async function initialize() {
  if (state.resetToken) {
    window.history.replaceState(null, "", window.location.pathname);
    state.authMode = "login";
    renderAuth();
    return;
  }
  try {
    await loadCatalog();
  } catch (error) {
    toast(errorText(error), "error");
  }
  if (state.token && state.user) {
    state.courierShiftActive = false;
    try {
      await loadRoleData();
    } catch (error) {
      if (error.status === 401) clearAuth();
      else toast(errorText(error), "error");
    }
  }
  render();
}

// Inicia la aplicacion cuando el navegador ya cargo app.js.
initialize();
