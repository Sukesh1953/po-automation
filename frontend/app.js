// Purchase Order Automation Frontend
let currentPO = null;
let currentUpload = null;
let activeFilter = "";

document.addEventListener("DOMContentLoaded", () => {
  setupTabs();
  setupUpload();
  setupReviewActions();
  setupOrdersList();
  loadOrders();
  handleHashChange();
  window.addEventListener("hashchange", handleHashChange);
});

// Toast / In-Page Notification
function showNotification(message, type = "info", duration = 4000) {
  const banner = document.getElementById("notification-banner");
  if (!banner) return;

  banner.textContent = message;
  banner.className = `notification-banner ${type}`;
  banner.classList.remove("hidden");

  clearTimeout(banner._timeout);
  if (duration > 0) {
    banner._timeout = setTimeout(() => {
      banner.classList.add("hidden");
    }, duration);
  }
}

// Tab navigation & Routing
function switchTab(tabId) {
  document.querySelectorAll(".nav-tab").forEach((t) => t.classList.remove("active"));
  document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));

  const tabBtn = document.querySelector(`[data-tab="${tabId}"]`);
  if (tabBtn) tabBtn.classList.add("active");

  const section = document.getElementById(tabId);
  if (section) section.classList.add("active");
}

function setupTabs() {
  const tabs = document.querySelectorAll(".nav-tab");
  tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const targetId = tab.getAttribute("data-tab");
      switchTab(targetId);

      if (targetId === "orders-section") {
        window.location.hash = "#orders";
        loadOrders();
      } else if (targetId === "upload-section") {
        if (currentPO) {
          window.location.hash = `#po-${currentPO.id}`;
        } else {
          window.location.hash = "#upload";
        }
      }
    });
  });
}

async function handleHashChange() {
  const hash = window.location.hash || "";
  if (hash.startsWith("#po-")) {
    const poId = hash.replace("#po-", "").trim();
    if (poId && (!currentPO || currentPO.id !== poId)) {
      await loadPOForReview(poId, false);
      return;
    }
  } else if (hash === "#orders") {
    switchTab("orders-section");
    loadOrders();
    return;
  } else if (hash === "#upload") {
    switchTab("upload-section");
    return;
  }
}

// Upload Handling
function setupUpload() {
  const dropZone = document.getElementById("drop-zone");
  const fileInput = document.getElementById("file-input");

  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("dragover");
  });

  dropZone.addEventListener("dragleave", () => {
    dropZone.classList.remove("dragover");
  });

  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
    if (e.dataTransfer.files.length > 0) {
      handleFile(e.dataTransfer.files[0]);
    }
  });

  fileInput.addEventListener("change", (e) => {
    if (e.target.files.length > 0) {
      handleFile(e.target.files[0]);
    }
  });
}

async function handleFile(file) {
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    showNotification("Please select a valid PDF file.", "error");
    return;
  }

  const statusPanel = document.getElementById("upload-status");
  const statusText = document.getElementById("status-text");
  statusPanel.classList.remove("hidden");
  statusPanel.style.backgroundColor = "";
  statusPanel.style.color = "";
  statusText.textContent = `Uploading "${file.name}"...`;

  const formData = new FormData();
  formData.append("file", file);

  try {
    // 1. Upload PDF
    const uploadRes = await fetch("/api/uploads", {
      method: "POST",
      body: formData,
    });

    if (!uploadRes.ok) {
      const err = await uploadRes.json().catch(() => ({}));
      throw new Error(err.detail || "Upload failed.");
    }

    const uploadData = await uploadRes.json();
    currentUpload = uploadData;
    statusText.textContent = `File uploaded successfully. Extracting purchase order data...`;

    // 2. Extract and Persist PO
    const extractRes = await fetch(`/api/uploads/${uploadData.id}/extract-po`, {
      method: "POST",
    });

    if (!extractRes.ok) {
      const err = await extractRes.json().catch(() => ({}));
      throw new Error(err.detail || "Extraction failed.");
    }

    const extractData = await extractRes.json();
    statusText.textContent = `Extraction complete! Loading details...`;

    setTimeout(() => {
      statusPanel.classList.add("hidden");
      // Load PO from backend
      loadPOForReview(extractData.purchase_order_id, true);
      loadOrders();
      showNotification("Purchase order extracted and saved as draft.", "success");
    }, 600);
  } catch (error) {
    statusText.textContent = `Error: ${error.message}`;
    statusPanel.style.backgroundColor = "#fee2e2";
    statusPanel.style.color = "#991b1b";
    showNotification(error.message, "error");
    console.error(error);
  }
}

// Load PO into Review Form
async function loadPOForReview(poId, updateHash = true) {
  try {
    const res = await fetch(`/api/purchase-orders/${poId}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to load purchase order.");
    }
    const po = await res.json();
    currentPO = po;
    renderPOReview(po);

    if (updateHash) {
      window.location.hash = `#po-${po.id}`;
    }

    switchTab("upload-section");

    const reviewPanel = document.getElementById("review-panel");
    reviewPanel.classList.remove("hidden");
    reviewPanel.scrollIntoView({ behavior: "smooth" });
  } catch (err) {
    showNotification("Error loading purchase order: " + err.message, "error");
  }
}

function renderPOReview(po) {
  document.getElementById("review-title").textContent = `Review PO: ${po.po_number || "Draft Order"}`;

  // Status badges
  const statusBadge = document.getElementById("po-status-badge");
  statusBadge.textContent = po.status.toUpperCase();
  statusBadge.className = `badge ${po.status === "approved" ? "badge-approved" : "badge-draft"}`;

  const verifiedBadge = document.getElementById("verified-badge");
  if (po.verified) {
    verifiedBadge.textContent = "VERIFIED (Approved by Human)";
    verifiedBadge.className = "badge badge-verified";
  } else {
    verifiedBadge.textContent = "UNVERIFIED (Requires Human Approval)";
    verifiedBadge.className = "badge badge-unverified";
  }

  // Metadata
  document.getElementById("meta-filename").textContent = currentUpload ? currentUpload.filename : (po.filename || "Uploaded File");
  document.getElementById("meta-upload-id").textContent = po.upload_id || "N/A";
  document.getElementById("meta-po-id").textContent = po.id;

  // Header form
  document.getElementById("po-number").value = po.po_number || "";
  document.getElementById("po-buyer").value = po.customer ? po.customer.name : "";
  document.getElementById("po-vendor").value = po.vendor ? po.vendor.name : "";
  document.getElementById("po-date").value = po.po_date || "";
  document.getElementById("po-delivery-date").value = po.requested_delivery_date || "";
  document.getElementById("po-currency").value = po.currency || "USD";
  document.getElementById("po-payment-terms").value = po.payment_terms || "";

  // Totals
  document.getElementById("po-subtotal").value = Number(po.subtotal).toFixed(2);
  document.getElementById("po-tax").value = Number(po.tax_amount).toFixed(2);
  document.getElementById("po-shipping").value = Number(po.shipping_amount).toFixed(2);
  document.getElementById("po-discount").value = Number(po.discount_amount).toFixed(2);
  document.getElementById("po-grand-total").value = Number(po.grand_total).toFixed(2);

  // Validation issues
  const valContainer = document.getElementById("validation-container");
  const valList = document.getElementById("validation-issues-list");
  valList.innerHTML = "";
  valContainer.classList.remove("hidden");

  if (po.validation_issues && po.validation_issues.length > 0) {
    valContainer.className = "validation-container has-issues";
    valContainer.querySelector("h3").textContent = `Validation Issues Found (${po.validation_issues.length})`;
    po.validation_issues.forEach((issue) => {
      const li = document.createElement("li");
      li.textContent = issue;
      valList.appendChild(li);
    });
  } else {
    valContainer.className = "validation-container passed";
    valContainer.querySelector("h3").textContent = "All Deterministic Business Validations Passed";
    const li = document.createElement("li");
    li.textContent = "Calculated line sums, subtotal, tax, shipping, and grand total match without discrepancies.";
    valList.appendChild(li);
  }

  // Render Line Items
  renderLineItems(po.line_items || []);
}


function renderLineItems(lines) {
  const tbody = document.getElementById("line-items-body");
  tbody.innerHTML = "";

  lines.forEach((line, index) => {
    const row = document.createElement("tr");

    const numberCell = document.createElement("td");
    numberCell.textContent = index + 1;
    row.appendChild(numberCell);

    function createInput(className, type, value, required = false) {
      const cell = document.createElement("td");
      const input = document.createElement("input");

      input.type = type;
      input.className = className;
      input.value = value ?? "";
      input.required = required;

      if (type === "number") {
        input.step = "0.01";
      }

      cell.appendChild(input);
      row.appendChild(cell);

      return input;
    }

    createInput("line-sku", "text", line.sku);
    createInput("line-desc", "text", line.description, true);

    const qtyInput = createInput(
      "line-qty", "number", line.quantity ?? 1
    );

    const priceInput = createInput(
      "line-price", "number", line.unit_price ?? 0
    );

    createInput("line-unit", "text", line.unit ?? "each");

    const totalInput = createInput(
      "line-total", "number", line.line_total ?? 0
    );

    const actionCell = document.createElement("td");
    const removeButton = document.createElement("button");

    removeButton.type = "button";
    removeButton.className = "btn btn-sm btn-danger btn-remove-line";
    removeButton.title = "Delete Line";
    removeButton.textContent = "X";

    actionCell.appendChild(removeButton);
    row.appendChild(actionCell);

    const updateLineTotal = () => {
      const quantity = parseFloat(qtyInput.value) || 0;
      const price = parseFloat(priceInput.value) || 0;
      totalInput.value = (quantity * price).toFixed(2);
    };

    qtyInput.addEventListener("input", updateLineTotal);
    priceInput.addEventListener("input", updateLineTotal);

    removeButton.addEventListener("click", () => {
      row.remove();
      renumberLines();
    });

    tbody.appendChild(row);
  });
}


function renumberLines() {
  const rows = document.querySelectorAll("#line-items-body tr");
  rows.forEach((r, idx) => {
    r.cells[0].textContent = idx + 1;
  });
}

// Review Actions (Save, Approve, Export)
function setupReviewActions() {
  // Add item
  document.getElementById("btn-add-line").addEventListener("click", () => {
    const tbody = document.getElementById("line-items-body");
    const row = document.createElement("tr");
    const idx = tbody.children.length + 1;
    row.innerHTML = `
      <td>${idx}</td>
      <td><input type="text" class="line-sku" value=""></td>
      <td><input type="text" class="line-desc" value="New Line Item" required></td>
      <td><input type="number" step="0.01" class="line-qty" value="1"></td>
      <td><input type="text" class="line-unit" value="each"></td>
      <td><input type="number" step="0.01" class="line-price" value="0.00"></td>
      <td><input type="number" step="0.01" class="line-total" value="0.00"></td>
      <td><button type="button" class="btn btn-sm btn-danger btn-remove-line" title="Delete Line">X</button></td>
    `;

    const qtyInput = row.querySelector(".line-qty");
    const priceInput = row.querySelector(".line-price");
    const totalInput = row.querySelector(".line-total");

    qtyInput.addEventListener("input", () => {
      totalInput.value = ((parseFloat(qtyInput.value) || 0) * (parseFloat(priceInput.value) || 0)).toFixed(2);
    });
    priceInput.addEventListener("input", () => {
      totalInput.value = ((parseFloat(qtyInput.value) || 0) * (parseFloat(priceInput.value) || 0)).toFixed(2);
    });

    row.querySelector(".btn-remove-line").addEventListener("click", () => {
      row.remove();
      renumberLines();
    });

    tbody.appendChild(row);
  });

  // Recalculate button
  document.getElementById("btn-recalc").addEventListener("click", () => {
    let calculatedSubtotal = 0;
    document.querySelectorAll("#line-items-body tr").forEach((row) => {
      calculatedSubtotal += parseFloat(row.querySelector(".line-total").value) || 0;
    });

    document.getElementById("po-subtotal").value = calculatedSubtotal.toFixed(2);
    const tax = parseFloat(document.getElementById("po-tax").value) || 0;
    const shipping = parseFloat(document.getElementById("po-shipping").value) || 0;
    const discount = parseFloat(document.getElementById("po-discount").value) || 0;
    const grand = calculatedSubtotal + tax + shipping - discount;
    document.getElementById("po-grand-total").value = grand.toFixed(2);
    showNotification("Subtotal and Grand Total recalculated from line items.", "info", 2500);
  });

  // Save changes
  document.getElementById("btn-save-changes").addEventListener("click", async () => {
    if (!currentPO) return;

    const payload = collectFormData();
    try {
      const res = await fetch(`/api/purchase-orders/${currentPO.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to update purchase order.");
      }

      const updated = await res.json();
      currentPO = updated;
      renderPOReview(updated);
      showNotification("Changes saved successfully to PostgreSQL!", "success");
      loadOrders();
    } catch (err) {
      showNotification("Error saving changes: " + err.message, "error");
    }
  });

  // Approve purchase order
  document.getElementById("btn-approve-po").addEventListener("click", async () => {
    if (!currentPO) return;

    const confirmed = confirm(
      "Are you sure you want to approve this purchase order?\n\nApproval certifies human verification of all quantities, pricing, and totals."
    );
    if (!confirmed) return;

    // First auto-save any changes
    const payload = collectFormData();
    const saveRes = await fetch(`/api/purchase-orders/${currentPO.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!saveRes.ok) {
      const saveErr = await saveRes.json().catch(() => ({}));
      showNotification("Could not auto-save changes before approval: " + (saveErr.detail || "Unknown error"), "error");
      return;
    }

    try {
      const res = await fetch(`/api/purchase-orders/${currentPO.id}/approve`, {
        method: "POST",
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        const msg = typeof err.detail === "object" ? err.detail.message : err.detail;
        throw new Error(msg || "Failed to approve purchase order.");
      }

      const approved = await res.json();
      currentPO = approved;
      renderPOReview(approved);
      showNotification("Purchase order successfully approved and marked verified!", "success");
      loadOrders();
    } catch (err) {
      showNotification("Approval blocked: " + err.message, "error");
    }
  });

  // Export single CSV
  document.getElementById("btn-export-single-csv").addEventListener("click", () => {
    if (!currentPO) return;
    window.location.href = `/api/purchase-orders/${currentPO.id}/export-csv`;
  });

  // Export all approved CSV
  document.getElementById("btn-export-all-approved").addEventListener("click", () => {
    window.location.href = `/api/purchase-orders/export/csv?status=approved`;
  });
}

function collectFormData() {
  const lineRows = document.querySelectorAll("#line-items-body tr");
  const lineItems = [];

  lineRows.forEach((row, idx) => {
    lineItems.push({
      line_number: idx + 1,
      sku: row.querySelector(".line-sku").value || null,
      description: row.querySelector(".line-desc").value || `Item ${idx + 1}`,
      quantity: parseFloat(row.querySelector(".line-qty").value) || 1,
      unit: row.querySelector(".line-unit").value || "each",
      unit_price: parseFloat(row.querySelector(".line-price").value) || 0,
      line_total: parseFloat(row.querySelector(".line-total").value) || 0,
    });
  });

  return {
    po_number: document.getElementById("po-number").value,
    buyer_name: document.getElementById("po-buyer").value,
    vendor_name: document.getElementById("po-vendor").value,
    po_date: document.getElementById("po-date").value || null,
    delivery_date: document.getElementById("po-delivery-date").value || null,
    currency: document.getElementById("po-currency").value || "USD",
    payment_terms: document.getElementById("po-payment-terms").value || null,
    subtotal: parseFloat(document.getElementById("po-subtotal").value) || 0,
    tax: parseFloat(document.getElementById("po-tax").value) || 0,
    shipping: parseFloat(document.getElementById("po-shipping").value) || 0,
    discount: parseFloat(document.getElementById("po-discount").value) || 0,
    grand_total: parseFloat(document.getElementById("po-grand-total").value) || 0,
    line_items: lineItems,
  };
}

// Orders List Tab
function setupOrdersList() {
  const filterBtns = document.querySelectorAll(".filter-btn");
  filterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      filterBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeFilter = btn.getAttribute("data-filter");
      loadOrders();
    });
  });
}

async function loadOrders() {
  try {
    const url = activeFilter
      ? `/api/purchase-orders?status=${activeFilter}`
      : `/api/purchase-orders`;
    const res = await fetch(url);
    if (!res.ok) throw new Error("Failed to fetch orders.");
    const orders = await res.json();

    document.getElementById("orders-count").textContent = orders.length;
    renderOrdersTable(orders);
  } catch (err) {
    console.error("Error loading orders:", err);
  }
}


function renderOrdersTable(orders) {
  const tbody = document.getElementById("orders-table-body");
  tbody.innerHTML = "";

  if (orders.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");

    cell.colSpan = 8;
    cell.className = "text-center";
    cell.textContent = "No purchase orders found.";

    row.appendChild(cell);
    tbody.appendChild(row);
    return;
  }

  orders.forEach((po) => {
    const tr = document.createElement("tr");

    function addCell(value, bold = false) {
      const cell = document.createElement("td");
      const text = document.createElement(bold ? "strong" : "span");

      text.textContent = value;
      cell.appendChild(text);
      tr.appendChild(cell);
    }

    addCell(po.po_number ?? "-", true);
    addCell(po.customer?.name ?? "-");
    addCell(po.vendor?.name ?? "-");
    addCell(po.po_date ?? "-");

    const amount = Number(po.grand_total);
    addCell(
      `$${Number.isFinite(amount) ? amount.toFixed(2) : "0.00"}`,
      true
    );

    function addBadge(label, className) {
      const cell = document.createElement("td");
      const badge = document.createElement("span");

      badge.className = `badge ${className}`;
      badge.textContent = label;

      cell.appendChild(badge);
      tr.appendChild(cell);
    }

    const status = po.status === "approved" ? "approved" : "draft";

    addBadge(
      status.toUpperCase(),
      status === "approved" ? "badge-approved" : "badge-draft"
    );

    addBadge(
      po.verified ? "VERIFIED" : "UNVERIFIED",
      po.verified ? "badge-verified" : "badge-unverified"
    );

    const actionsCell = document.createElement("td");

    const reviewButton = document.createElement("button");
    reviewButton.type = "button";
    reviewButton.className = "btn btn-sm btn-outline btn-view-po";
    reviewButton.textContent = "Review & Edit";

    reviewButton.addEventListener("click", () => {
      loadPOForReview(po.id, true);
    });

    const exportLink = document.createElement("a");
    exportLink.className = "btn btn-sm btn-outline";
    exportLink.textContent = "CSV";
    exportLink.href =
      `/api/purchase-orders/${encodeURIComponent(po.id)}/export-csv`;

    actionsCell.appendChild(reviewButton);
    actionsCell.appendChild(exportLink);
    tr.appendChild(actionsCell);

    tbody.appendChild(tr);
  });
}

